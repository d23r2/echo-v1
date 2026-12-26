"""Synthetic native PDF extraction, real child cleanup, no model or OCR."""
import io
import json
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
from sqlalchemy.orm import Session, sessionmaker

from app import attachments
from app.providers.base import DispatchBlocked, execution_scope
from app.services import local_media, permission_center
from app.services.local_media_worker import extract_pdf


def pdf(text="ECHO PDF FIXTURE 314. Local synthetic text only.", pages=1, encrypted=False, rocket=False):
    writer = PdfWriter()
    for _ in range(pages):
        page = writer.add_blank_page(width=612, height=792)
        font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                 NameObject("/Subtype"): NameObject("/Type1"),
                                 NameObject("/BaseFont"): NameObject("/Helvetica")})
        if rocket:
            mapping = DecodedStreamObject()
            mapping.set_data(b"/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n"
                             b"/CMapName /Synthetic def /CMapType 2 def\n"
                             b"1 begincodespacerange <00> <FF> endcodespacerange\n"
                             b"1 beginbfchar <41> <D83DDE80> endbfchar\n"
                             b"endcmap CMapName currentdict /CMap defineresource pop end end")
            font[NameObject("/ToUnicode")] = writer._add_object(mapping)
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("ascii"))
        page[NameObject("/Contents")] = writer._add_object(stream)
    if encrypted:
        writer.encrypt("synthetic")
    data = io.BytesIO()
    writer.write(data)
    return data.getvalue()


@pytest.fixture(autouse=True)
def policy(monkeypatch, db_session):
    from app import db

    monkeypatch.setattr(db, "engine", db_session.get_bind())
    monkeypatch.setattr(local_media, "memory_sample", lambda: {"available_mib": 8192})
    permission_center.ensure_defaults(db_session)
    yield db_session


def read(content, **kwargs):
    return attachments.extract_text_for_prompt("synthetic.pdf", "application/pdf", content, **kwargs)


def test_exact_text_real_limited_worker_and_zero_model_budget(policy):
    with execution_scope(db=policy, max_calls=1) as state:
        before = state.deadline, state.max_calls
        assert read(pdf()) == "ECHO PDF FIXTURE 314. Local synthetic text only."
        assert not state.attempts
        assert (state.deadline, state.max_calls) == before


def test_worker_does_not_inherit_credentials_or_pythonpath(monkeypatch, tmp_path):
    real = subprocess.Popen
    seen = []
    (tmp_path / "pypdf.py").write_text("raise RuntimeError('untrusted import')")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic")

    def spawn(args, **kwargs):
        assert "-I" in args
        assert "OPENAI_API_KEY" not in kwargs["env"] and "PYTHONPATH" not in kwargs["env"]
        seen.append(True)
        return real(args, **kwargs)

    monkeypatch.setattr(local_media.subprocess, "Popen", spawn)
    assert read(pdf("safe text")) == "safe text"
    assert seen == [True]


@pytest.mark.parametrize("payload", [b"not a PDF", b"", pdf(pages=21), pdf(encrypted=True)],
                         ids=["malformed", "empty", "page-limit", "encrypted"])
def test_unreadable_documents_return_no_fabricated_text(payload):
    assert read(payload) is None


def test_scanned_or_blank_pdf_is_not_ocr():
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    data = io.BytesIO()
    writer.write(data)
    assert read(data.getvalue()) is None


def test_output_prefix_preserves_contract():
    assert read(pdf("x" * 6000)) == "x" * 4000
    assert read(pdf("abcdef"), max_chars=3) == "abc"


def test_non_bmp_text_preserves_character_cap_and_pipe_bound():
    assert read(pdf("A" * 4000, rocket=True)) == "\U0001f680" * 4000


def test_output_cap_prevents_extracting_following_pages(monkeypatch):
    class First:
        def extract_text(self):
            return "x" * 6000

    class Never:
        def extract_text(self):
            pytest.fail("Pages past the output cap must not be extracted")

    monkeypatch.setattr("pypdf.PdfReader", lambda _: type("Reader", (), {"is_encrypted": False, "pages": [First(), Never()]})())
    result = extract_pdf(b"synthetic")
    assert result == {"text": "x" * 4000, "pages_processed": 1, "ocr": False}


@pytest.mark.parametrize("maximum", [0, -1, 4001, True, "4000"])
def test_invalid_output_limit_never_spawns(maximum, monkeypatch):
    monkeypatch.setattr(local_media.subprocess, "Popen", lambda *a, **k: pytest.fail("No child"))
    assert read(b"synthetic", max_chars=maximum) is None


def test_oversized_bytes_never_spawn(monkeypatch):
    monkeypatch.setattr(local_media.subprocess, "Popen", lambda *a, **k: pytest.fail("No child"))
    assert read(b"x" * (15 * 1024**2 + 1)) is None


def test_low_memory_denies_before_dispatch(monkeypatch):
    monkeypatch.setattr(local_media, "memory_sample", lambda: {"available_mib": 4095})
    monkeypatch.setattr(local_media.subprocess, "Popen", lambda *a, **k: pytest.fail("No child"))
    with pytest.raises(local_media.MediaUnavailable, match="4096"):
        read(b"synthetic")


def test_local_deadline_expired_before_spawn_is_not_dispatched(monkeypatch):
    monkeypatch.setattr(local_media, "_PDF_TIMEOUT_SECONDS", 0)
    monkeypatch.setattr(local_media.subprocess, "Popen", lambda *a, **k: pytest.fail("No expired dispatch"))
    with pytest.raises(local_media.MediaUnavailable):
        read(b"synthetic")


def test_permission_denial_before_dispatch(policy, monkeypatch):
    permission_center.set_permission_level(policy, "file_read", "disabled")
    monkeypatch.setattr(local_media.subprocess, "Popen", lambda *a, **k: pytest.fail("No child"))
    with pytest.raises(PermissionError):
        read(b"synthetic")


def test_recovery_denial_does_not_redispatch_or_mutate_budget(policy, monkeypatch):
    monkeypatch.setattr(local_media.subprocess, "Popen", lambda *a, **k: pytest.fail("No replay"))
    with execution_scope(db=policy, max_calls=2) as state:
        before = state.deadline, state.max_calls
        state.recovery = object()
        for _ in range(2):
            with pytest.raises(DispatchBlocked, match="recovery"):
                read(b"synthetic")
        assert not state.attempts and (state.deadline, state.max_calls) == before


@pytest.fixture
def child(monkeypatch):
    real = subprocess.Popen
    children = []

    def spawn(*args, **kwargs):
        proc = real([sys.executable, "-B", "-c", "import sys,time; sys.stdin.buffer.read(); time.sleep(30)"], **kwargs)
        children.append(proc)
        return proc

    monkeypatch.setattr(local_media.subprocess, "Popen", spawn)
    yield children
    for proc in children:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=2)


def test_timeout_reaps_owned_child_and_releases_slot(child, monkeypatch):
    monkeypatch.setattr(local_media, "_PDF_TIMEOUT_SECONDS", 0.2)
    with pytest.raises(local_media.MediaUnavailable):
        read(b"synthetic")
    assert len(child) == 1 and child[0].poll() is not None
    assert local_media._SLOT.acquire(blocking=False)
    local_media._SLOT.release()


def test_midrun_ram_drop_kills_child(child, monkeypatch):
    calls = []

    def sample():
        calls.append(1)
        return {"available_mib": 4095 if child else 8192}

    monkeypatch.setattr(local_media, "memory_sample", sample)
    with pytest.raises(local_media.MediaUnavailable):
        read(b"synthetic")
    assert child[0].poll() is not None


def test_stop_then_reset_fences_active_worker(policy, monkeypatch):
    real = subprocess.Popen
    children = []

    def spawn(*args, **kwargs):
        proc = real([sys.executable, "-B", "-c", "import time; time.sleep(30)"], **kwargs)
        children.append(proc)
        try:
            permission_center.stop_supported_runs(policy)
            permission_center.set_permission_level(policy, "run_execution", "allowed", _owner_stop=True)
        except Exception:
            proc.kill()
            proc.wait(timeout=2)
            raise
        return proc

    monkeypatch.setattr(local_media.subprocess, "Popen", spawn)
    with execution_scope(db=policy) as state, pytest.raises(DispatchBlocked):
        read(b"synthetic")
    assert children[0].poll() is not None and not state.attempts


@pytest.mark.parametrize("body", ["x" * 33000, json.dumps({"text": "forged", "pages_processed": 1, "ocr": True})],
                         ids=["oversized-output", "forged-ocr"])
def test_worker_output_is_bounded_and_validated(body, monkeypatch):
    real = subprocess.Popen
    children = []

    def spawn(*args, **kwargs):
        value = "'x' * 33000" if len(body) > 32768 else repr(body)
        proc = real([sys.executable, "-B", "-c", f"import sys; sys.stdin.buffer.read(); sys.stdout.write({value})"], **kwargs)
        children.append(proc)
        return proc

    monkeypatch.setattr(local_media.subprocess, "Popen", spawn)
    try:
        result = read(b"synthetic")
        assert result is None
    except local_media.MediaUnavailable:
        assert len(body) > 32768
    assert children[0].poll() is not None


def test_http_owner_stop_can_commit_while_pdf_waits(policy, monkeypatch):
    from fastapi.testclient import TestClient

    from app import db as database_module
    from app.db import get_db
    from app.main import app

    monkeypatch.setattr(database_module, "SessionLocal", sessionmaker(bind=policy.get_bind()))

    real = subprocess.Popen
    started = threading.Event()
    children = []

    def database():
        with Session(policy.get_bind()) as db:
            yield db

    def spawn(*args, **kwargs):
        proc = real([sys.executable, "-B", "-c", "import time; time.sleep(30)"], **kwargs)
        children.append(proc)
        started.set()
        return proc

    previous = dict(app.dependency_overrides)
    app.dependency_overrides[get_db] = database
    monkeypatch.setattr(local_media.subprocess, "Popen", spawn)
    try:
        with TestClient(app) as client, ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(client.post, "/api/chat/send-with-files", data={"message": "synthetic"},
                                  files={"files": ("synthetic.pdf", b"synthetic", "application/pdf")})
            assert started.wait(4), "PDF worker did not start"
            assert client.post("/api/intelligence/emergency-stop").status_code == 200
            assert pending.result(timeout=4).status_code == 409
        assert len(children) == 1 and children[0].poll() is not None
        from app.models import Attachment, Conversation

        assert policy.query(Conversation).count() == 0 and policy.query(Attachment).count() == 0
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


@pytest.mark.parametrize("denied", [False, True], ids=["exact-api-text", "low-memory-api"])
def test_pdf_http_result_and_low_memory_do_not_bypass_storage_controls(policy, monkeypatch, denied):
    from fastapi.testclient import TestClient

    from app.db import get_db
    from app.main import app
    from app.models import Attachment, Conversation
    from app.router import ModelRouter
    from tests.fake_providers import FakeProvider

    fake = FakeProvider("ollama", response_text="synthetic reply")
    monkeypatch.setattr("app.routers.chat.model_router", ModelRouter(providers=[fake]))

    def database():
        with Session(policy.get_bind()) as db:
            yield db

    previous = dict(app.dependency_overrides)
    app.dependency_overrides[get_db] = database
    if denied:
        monkeypatch.setattr(local_media, "memory_sample", lambda: {"available_mib": 4095})
    try:
        response = TestClient(app).post("/api/chat/send-with-files", data={"message": "synthetic"},
                                        files={"files": ("synthetic.pdf", pdf(), "application/pdf")})
        if denied:
            assert response.status_code == 422 and fake.chat_call_count == 0
            assert policy.query(Conversation).count() == 0 and policy.query(Attachment).count() == 0
        else:
            assert response.status_code == 200 and fake.chat_call_count == 1
            assert response.json()["message"]["attachments"][0]["analysis_status"] == "text_extracted"
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)
