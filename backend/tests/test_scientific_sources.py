"""Offline original-source boundary tests; all paper bytes are synthetic."""

from io import BytesIO

import httpx
import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.config import get_settings
from app.services import scientific_sources as sources

IDENT = "2401.12345v1"
QUOTE = "Synthetic evidence supports bounded reasoning tasks."


def paper_bytes():
    writer = PdfWriter()
    page = writer.add_blank_page(width=500, height=700)
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                             NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica")})
    page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
    stream = DecodedStreamObject()
    stream.set_data(f"BT /F1 12 Tf 50 600 Td ({QUOTE}) Tj ET".encode())
    page[NameObject("/Contents")] = writer._add_object(stream)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def citation_bytes():
    return b'<title>[2401.12345v1] Synthetic study</title><a href="/abs/2401.12345v1">Version history</a><a href="/abs/2401.12345v2">Another version</a><meta name="citation_arxiv_id" content="2401.12345"><meta name="citation_title" content="Synthetic study"><meta name="citation_author" content="Fixture Author">'


@pytest.fixture
def artifacts(monkeypatch, tmp_path):
    monkeypatch.setattr(get_settings(), "attachments_dir", str(tmp_path))
    calls = []

    def download(identifier, kind):
        calls.append((identifier, kind))
        return citation_bytes() if kind == "abs" else paper_bytes()

    monkeypatch.setattr(sources, "download", download)
    return calls


def test_cache_is_verified_and_reused(db_session, artifacts):
    item, cached = sources.retrieve(db_session, IDENT)
    assert not cached
    again, cached = sources.retrieve(db_session, IDENT)
    assert cached and again.id == item.id and len(artifacts) == 2
    assert sources.load(item)[1] == [QUOTE]
    sources.artifact_path(IDENT, "pdf").write_bytes(b"modified")
    with pytest.raises(ValueError, match="integrity"):
        sources.retrieve(db_session, IDENT)
    assert len(artifacts) == 2


@pytest.mark.parametrize("identifier", ["2401.12345", "../private", "https://127.0.0.1", "2401.12345v1?x=1", "2401.12345v0"])
def test_only_pinned_identifiers(identifier):
    with pytest.raises(ValueError):
        sources.download(identifier, "pdf")


def test_network_boundary_rejects_redirect_and_size(monkeypatch):
    original_client = httpx.Client

    def redirected(request):
        assert str(request.url) == f"https://arxiv.org/pdf/{IDENT}"
        return httpx.Response(302, headers={"Location": "http://127.0.0.1/private"})

    def client(**kwargs):
        assert kwargs["trust_env"] is False and kwargs["follow_redirects"] is False
        return original_client(transport=httpx.MockTransport(redirected), **kwargs)

    monkeypatch.setattr(httpx, "Client", client)
    with pytest.raises(httpx.HTTPStatusError):
        sources.download(IDENT, "pdf")
    monkeypatch.setattr(sources, "MAX_BYTES", 2)
    monkeypatch.setattr(httpx, "Client", lambda **kw: original_client(
        transport=httpx.MockTransport(lambda _: httpx.Response(200, content=b"123")), **kw))
    with pytest.raises(ValueError, match="size limit"):
        sources.download(IDENT, "pdf")


def test_citation_mismatch_and_unextractable_original():
    with pytest.raises(ValueError, match="identifier mismatch"):
        sources.metadata(citation_bytes(), "2401.99999v1")
    with pytest.raises(ValueError):
        sources.pages(b"not a PDF")
    assert sources.pages(paper_bytes()) == [QUOTE]


def test_interrupted_unregistered_artifact_is_not_overwritten(db_session, artifacts):
    path = sources.artifact_path(IDENT, "html")
    path.write_bytes(b"partial")
    with pytest.raises(FileExistsError):
        sources.retrieve(db_session, IDENT)
    assert path.read_bytes() == b"partial"


def test_parser_timeout_is_a_failure(monkeypatch):
    import subprocess

    def blocked(*args, **kwargs):
        assert kwargs["timeout"] == 30
        raise subprocess.TimeoutExpired(args[0], 30)

    monkeypatch.setattr(subprocess, "run", blocked)
    with pytest.raises(ValueError, match="time limit"):
        sources.pages(paper_bytes())


def test_pinned_version_must_match_original_metadata():
    with pytest.raises(ValueError, match="version missing"):
        sources.metadata(citation_bytes(), "2401.12345v2")
