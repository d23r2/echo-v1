"""Bounded original-paper adapter; identifiers, never arbitrary fetch URLs.

No model calls. arXiv metadata establishes citation provenance, not peer review
or scientific truth. Full texts remain Library artifacts, not prompt instructions.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import time
from datetime import UTC, datetime
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path

import httpx
from pypdf import PdfReader
from sqlalchemy.orm import Session

from app import library
from app.config import get_settings
from app.models import LibraryItem

IDENTIFIER = re.compile(r"\d{4}\.\d{4,5}v[1-9]\d{0,2}\Z")
MAX_BYTES = 12 * 1024 * 1024  # Below Echo's existing 15 MiB attachment limit.


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class CitationParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.values: dict[str, list[str]] = {}

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag == "meta" and fields.get("name", "").startswith("citation_"):
            self.values.setdefault(fields["name"], []).append(fields.get("content", ""))


def metadata(raw: bytes, identifier: str) -> dict:
    parser = CitationParser()
    html = raw.decode("utf-8")
    parser.feed(html)
    values = parser.values
    if values.get("citation_arxiv_id") != [identifier.split("v")[0]]:
        raise ValueError("Original citation identifier mismatch")
    if not re.search(r"<title>\s*\[" + re.escape(identifier) + r"\]", html):
        raise ValueError("Original pinned citation version missing")
    title = values.get("citation_title", [""])[0]
    authors = values.get("citation_author", [])
    if not title or not authors or len(title) > 1000 or len(authors) > 500:
        raise ValueError("Missing or excessive original citation metadata")
    return {"identifier": identifier, "title": title, "authors": authors,
            "date": values.get("citation_date", [""])[0],
            "url": f"https://arxiv.org/abs/{identifier}",
            "pdf_url": f"https://arxiv.org/pdf/{identifier}"}


def download(identifier: str, kind: str) -> bytes:
    if not IDENTIFIER.fullmatch(identifier) or kind not in {"abs", "pdf"}:
        raise ValueError("A pinned modern arXiv identifier is required")
    # Fixed HTTPS origin, no redirects, proxies, credentials or user URL input.
    # A redirect is an explicit failure rather than a new network destination.
    with httpx.Client(timeout=45, follow_redirects=False, trust_env=False) as client:
        started = time.monotonic()
        with client.stream("GET", f"https://arxiv.org/{kind}/{identifier}") as response:
            response.raise_for_status()
            if response.is_redirect:
                raise ValueError("Scientific source redirect refused")
            chunks, total = [], 0
            limit = MAX_BYTES if kind == "pdf" else 512 * 1024
            if int(response.headers.get("content-length", "0")) > limit:
                raise ValueError("Scientific source size limit exceeded")
            for chunk in response.iter_bytes():
                total += len(chunk)
                if time.monotonic() - started > 60:
                    raise ValueError("Scientific download time limit exceeded")
                if total > limit:
                    raise ValueError("Scientific source size limit exceeded")
                chunks.append(chunk)
    return b"".join(chunks)


def _extract_pages(raw: bytes) -> list[str]:
    if len(raw) > MAX_BYTES or not raw.startswith(b"%PDF-"):
        raise ValueError("Not a bounded original PDF")
    reader = PdfReader(BytesIO(raw))
    if reader.is_encrypted or len(reader.pages) > 120:
        raise ValueError("Encrypted or excessive paper pages")
    result, total = [], 0
    for page in reader.pages:
        text = " ".join((page.extract_text() or "").split())
        total += len(text)
        if total > 750_000:
            raise ValueError("Paper extraction limit exceeded")
        result.append(text)
    if not any(result):
        raise ValueError("Original PDF has no extractable evidence; OCR is not inferred")
    return result


def pages(raw: bytes) -> list[str]:
    if len(raw) > MAX_BYTES or not raw.startswith(b"%PDF-"):
        raise ValueError("Not a bounded original PDF")
    environment = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2])}
    try:
        result = subprocess.run([sys.executable, "-m", "app.services.scientific_sources", "--extract"],
                                input=raw, capture_output=True, timeout=30, env=environment, check=False)
    except subprocess.TimeoutExpired:
        raise ValueError("PDF extraction exceeded isolated parser time limit") from None
    if result.returncode or len(result.stdout) > 4_500_000:
        raise ValueError("Original PDF extraction failed in isolated parser")
    return json.loads(result.stdout)


def artifact_path(identifier: str, suffix: str) -> Path:
    if not IDENTIFIER.fullmatch(identifier) or suffix not in {"pdf", "html"}:
        raise ValueError("Invalid paper artifact key")
    base = Path(get_settings().attachments_dir).resolve()
    folder = base / "scientific"
    if folder.is_symlink() or folder.resolve().parent != base:
        raise ValueError("Scientific artifact directory escaped storage")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{identifier}.{suffix}"
    if path.is_symlink() or path.resolve().parent != folder.resolve():
        raise ValueError("Scientific artifact path escaped storage")
    return path


def load(item: LibraryItem) -> tuple[dict, list[str]]:
    info = item.metadata_json
    identifier = info["identifier"]
    if item.source != "scientific_research" or item.file_path != str(artifact_path(identifier, "pdf")):
        raise ValueError("Not a scientific Library artifact")
    pdf = artifact_path(identifier, "pdf").read_bytes()
    html = artifact_path(identifier, "html").read_bytes()
    if digest(pdf) != info["pdf_sha256"] or digest(html) != info["metadata_sha256"]:
        raise ValueError("Scientific artifact integrity failure")
    original = metadata(html, identifier)
    if any(info.get(key) != value for key, value in original.items()):
        raise ValueError("Scientific citation provenance changed")
    return info, pages(pdf)


def retrieve(db: Session, identifier: str) -> tuple[LibraryItem, bool]:
    if not IDENTIFIER.fullmatch(identifier):
        raise ValueError("A pinned modern arXiv identifier is required")
    path = artifact_path(identifier, "pdf")
    existing = db.query(LibraryItem).filter_by(source="scientific_research", file_path=str(path)).first()
    if existing:
        load(existing)  # Never silently redownload or bless a modified cache.
        return existing, True
    # Staging bytes are not trusted until original metadata + extraction passes.
    # Preserve interrupted retrieval for explicit retry without network repetition.
    staging = artifact_path(identifier, "pdf").with_suffix(".pending.json")
    if staging.is_symlink() or staging.resolve().parent != path.parent.resolve():
        raise ValueError("Interrupted retrieval path escaped storage")
    if staging.exists():
        if staging.stat().st_size > 22 * 1024 * 1024:
            raise ValueError("Interrupted retrieval size limit exceeded")
        staged = json.loads(staging.read_text(encoding="utf-8"))
        import base64
        html, pdf = base64.b64decode(staged["html"], validate=True), base64.b64decode(staged["pdf"], validate=True)
        if digest(html) != staged["metadata_sha256"] or digest(pdf) != staged["pdf_sha256"]:
            raise ValueError("Interrupted retrieval bytes changed")
    else:
        import base64
        html, pdf = download(identifier, "abs"), download(identifier, "pdf")
        with staging.open("x", encoding="utf-8") as stream:
            json.dump({"html": base64.b64encode(html).decode(), "pdf": base64.b64encode(pdf).decode(),
                       "metadata_sha256": digest(html), "pdf_sha256": digest(pdf)}, stream)
    info = metadata(html, identifier)
    if len(html) > 512 * 1024 or len(pdf) > MAX_BYTES:
        raise ValueError("Interrupted retrieval bytes exceed source limits")
    extracted = pages(pdf)
    info.update(pdf_sha256=digest(pdf), metadata_sha256=digest(html),
                retrieved_at=datetime.now(UTC).isoformat(), bytes=len(pdf) + len(html),
                page_count=len(extracted), verification="original citation and content hashes only",
                licence="Consult original source licence; no redistribution grant inferred")
    # Fixed artifact names; exclusive create. An interrupted, unregistered write
    # is reported for explicit recovery, never overwritten or treated as verified.
    for suffix, raw in (("html", html), ("pdf", pdf)):
        with artifact_path(identifier, suffix).open("xb") as stream:
            stream.write(raw)
    item = library.register_item(db, title=info["title"], file_path=str(path),
                                 file_type="document", source="scientific_research",
                                 tags=["scientific", identifier], metadata=info)
    return item, False


if __name__ == "__main__":
    # Separate parser process: no tools, model calls or execution of PDF actions.
    if sys.argv[1:] != ["--extract"]:
        raise SystemExit(2)
    sys.stdout.write(json.dumps(_extract_pages(sys.stdin.buffer.read(MAX_BYTES + 1)), ensure_ascii=True))
