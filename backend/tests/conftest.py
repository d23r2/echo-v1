"""Shared pytest fixtures for the backend test suite.

Test isolation: DATABASE_URL / CHROMA_DIR / ATTACHMENTS_DIR are redirected to a
fresh temp directory *before* any `app.*` module is imported below, so running
the test suite never reads or writes backend/data/ (the real running app's
persisted state). See tests/README.md for how to run these.
"""

import hashlib
import ipaddress
import math
import os
import re
import socket
import sys
import tempfile
from pathlib import Path

# Make `app` importable regardless of whether pytest is invoked from backend/
# or the repo root.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

_TEST_DATA_DIR = tempfile.mkdtemp(prefix="echo_backend_tests_")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_TEST_DATA_DIR, 'session.db').as_posix()}"
os.environ["CHROMA_DIR"] = str(Path(_TEST_DATA_DIR, "chroma"))
os.environ["ATTACHMENTS_DIR"] = str(Path(_TEST_DATA_DIR, "attachments"))
os.environ["AUTH_DB_PATH"] = str(Path(_TEST_DATA_DIR, "auth", "credentials.sqlite3"))
os.environ["AUTH_ALLOWED_HOSTS"] = "localhost,127.0.0.1,::1,tauri.localhost,testserver"
# Tests must never ask Hugging Face for model metadata or download a missing
# embedding model. Dedicated real-embedding tests use the existing cache only.
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"

import pytest  # noqa: E402  (must come after the sys.path / env var setup above)
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app import models  # noqa: E402,F401  (registers all tables on Base.metadata)
from app.db import Base, SessionLocal  # noqa: E402


@pytest.fixture(autouse=True)
def _isolate_owner_stop_store():
    """Pure provider tests still read real stop authority in the isolated app DB.

    No gate mock or production missing-table exception: initialize only the existing
    permission table, and clear this test-only latch between unrelated cases.
    Per-test db_session engines keep their independent state and recovery checks.
    """
    models.PermissionSetting.__table__.create(bind=SessionLocal.kw["bind"], checkfirst=True)
    with SessionLocal() as db:
        db.query(models.PermissionSetting).filter_by(permission_key="run_execution").delete()
        db.commit()
    yield


@pytest.fixture(scope="session")
def authenticated_api_token():
    """Real isolated credentials/session for existing application-behavior tests."""
    import secrets

    from app.auth import store

    password = secrets.token_urlsafe(32)
    store().setup(password)
    return store().login(password)


@pytest.fixture(autouse=True)
def _authenticate_existing_api_tests(request, monkeypatch):
    # Preserve assertions using a real session, never a production auth bypass.
    if request.node.get_closest_marker("auth_boundary"):
        return
    from httpx import Headers
    from starlette.testclient import TestClient

    token = request.getfixturevalue("authenticated_api_token")
    original = TestClient.request

    def authenticated_request(client, method, url, **kwargs):
        headers = Headers(kwargs.get("headers"))
        headers.setdefault("Authorization", f"Bearer {token}")
        headers.setdefault("X-Echo-Client", "1")
        kwargs["headers"] = headers
        return original(client, method, url, **kwargs)

    monkeypatch.setattr(TestClient, "request", authenticated_request)


class _DeterministicTestEmbeddingFunction:
    """Small, dependency-free lexical embeddings for non-semantic tests.

    The 384 dimensions match all-MiniLM-L6-v2, while deterministic and real
    modes use separate isolated Chroma persistence paths because Chroma stores
    the embedding-function identity in collection configuration.
    This deliberately provides lexical determinism, not simulated semantic
    meaning; tests of genuine paraphrase/ranking behavior opt in to the real
    cached model with ``@pytest.mark.real_embeddings``.
    """

    _DIMENSIONS = 384
    _TOKEN_RE = re.compile(r"[a-z0-9']+")

    def __call__(self, input: list[str]) -> list[list[float]]:
        embeddings: list[list[float]] = []
        for text in input:
            vector = [0.0] * self._DIMENSIONS
            tokens = self._TOKEN_RE.findall(text.lower()) or ["<empty>"]
            for token in tokens:
                digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
                index = int.from_bytes(digest[:4], "little") % self._DIMENSIONS
                sign = 1.0 if digest[4] & 1 else -1.0
                vector[index] += sign
            norm = math.sqrt(sum(value * value for value in vector)) or 1.0
            embeddings.append([value / norm for value in vector])
        return embeddings

    @staticmethod
    def name() -> str:
        return "echo_deterministic_test"

    def get_config(self) -> dict[str, object]:
        return {"dimensions": self._DIMENSIONS, "algorithm": "blake2b-token-v1"}

    def is_legacy(self) -> bool:
        return False

    def default_space(self) -> str:
        return "l2"

    def supported_spaces(self) -> list[str]:
        return ["cosine", "l2", "ip"]

    @staticmethod
    def build_from_config(_config: dict[str, object]) -> "_DeterministicTestEmbeddingFunction":
        return _DeterministicTestEmbeddingFunction()


@pytest.fixture()
def deterministic_test_embedding_function():
    return _DeterministicTestEmbeddingFunction()


@pytest.fixture(autouse=True)
def _block_external_network(monkeypatch):
    """Fail immediately if a backend test attempts an external connection.

    Loopback remains available for local test servers. Hostname lookups and
    connects to non-loopback addresses are blocked before any packet leaves
    the process, making the suite's offline claim executable rather than
    relying only on environment variables.
    """

    original_getaddrinfo = socket.getaddrinfo
    original_connect = socket.socket.connect

    def _is_loopback_host(host: object) -> bool:
        if host in (None, "", "localhost"):
            return True
        try:
            return ipaddress.ip_address(str(host)).is_loopback
        except ValueError:
            return False

    def guarded_getaddrinfo(host, *args, **kwargs):
        if not _is_loopback_host(host):
            raise RuntimeError(f"External network is disabled during backend tests: {host!r}")
        return original_getaddrinfo(host, *args, **kwargs)

    def guarded_connect(sock, address):
        if sock.family in (socket.AF_INET, socket.AF_INET6) and isinstance(address, tuple):
            if not _is_loopback_host(address[0]):
                raise RuntimeError(
                    f"External network is disabled during backend tests: {address[0]!r}"
                )
        return original_connect(sock, address)

    monkeypatch.setattr(socket, "getaddrinfo", guarded_getaddrinfo)
    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    yield


@pytest.fixture(autouse=True)
def _configure_test_embeddings(request, monkeypatch, _block_external_network):
    """Use cheap deterministic embeddings unless a test explicitly opts in."""
    from app import atlas as atlas_module
    from app import conversation_search as conversation_search_module

    modules = (atlas_module, conversation_search_module)
    use_real_embeddings = request.node.get_closest_marker("real_embeddings") is not None
    embedding_mode = "real" if use_real_embeddings else "deterministic"
    mode_chroma_dir = str(Path(_TEST_DATA_DIR, f"chroma_{embedding_mode}"))
    mode_settings = atlas_module.get_settings().model_copy(update={"chroma_dir": mode_chroma_dir})

    for module in modules:
        module._get_collection.cache_clear()
        monkeypatch.setattr(module, "get_settings", lambda: mode_settings)

    if not use_real_embeddings:
        monkeypatch.setattr(
            atlas_module.embedding_functions,
            "SentenceTransformerEmbeddingFunction",
            lambda *args, **kwargs: _DeterministicTestEmbeddingFunction(),
        )

    yield embedding_mode

    for module in modules:
        module._get_collection.cache_clear()


@pytest.fixture(autouse=True)
def _isolate_chroma_collections(_configure_test_embeddings):
    """Root cause of the intermittent full-suite flake: atlas.py's and
    conversation_search.py's _get_collection() are each @lru_cache'd to a
    SINGLE Chroma collection for the whole pytest process. chromadb's
    PersistentClient persists to CHROMA_DIR on disk, so re-creating the
    Python-level client wrapper doesn't clear what's already stored there —
    every test that touches Atlas/conversation search (directly, or
    indirectly via persona.build_system_prompt(), which any chat-turn test
    exercises) shares ONE ever-growing collection for the entire run. A
    previous test's entries are never removed, and as the collection grows,
    semantic-search ranking can shift enough to intermittently fail an
    unrelated test's assertion ("my specific entry should be in the top-K
    results") — even though that test passes every time in isolation or on
    retry, because a fresh run hasn't accumulated the same noise yet.

    This wipes both collections' *contents* before every test (not just the
    client cache) — cheap (a metadata-only get() + delete-by-id, no
    re-embedding), and works regardless of which DB-isolation pattern a
    given test uses (the isolated db_session fixture below, or the real
    shared app DB some route-level test files use directly), since it
    operates on the Chroma collection object itself rather than the DB
    session. See tests/README.md for the isolation rule this establishes:
    tests must not depend on what a prior test wrote to Atlas/conversation
    search, since nothing here scopes those collections per-test-file."""
    from app import atlas as atlas_module
    from app import conversation_search as conversation_search_module

    for module in (atlas_module, conversation_search_module):
        try:
            collection = module._get_collection()
            existing_ids = collection.get()["ids"]
            if existing_ids:
                collection.delete(ids=existing_ids)
        except Exception:
            # Best-effort — e.g. no collection created yet on the very first
            # test. Must never block the actual test from running.
            pass
    yield


@pytest.fixture(autouse=True)
def _clear_provider_cooldowns():
    """Router-level route tests (test_chat_stream_endpoint.py etc.) hit the
    real app.db session-wide DATABASE_URL, not the isolated db_session
    fixture below, since they exercise POST /api/chat[/stream] end-to-end.
    A cooldown set by one test (e.g. a simulated gemini rate limit) would
    otherwise leak into every later test that also uses "gemini" as a
    provider name, silently skipping it. Clearing before each test keeps
    that shared DB's cooldown state test-order-independent."""
    session = SessionLocal()
    try:
        session.query(models.ProviderCooldown).delete()
        session.commit()
    except Exception:
        session.rollback()
    finally:
        session.close()
    yield


@pytest.fixture(autouse=True)
def _isolate_runtime_identity_cache():
    """Runtime identity is process-cached in production. Tests use a fresh
    SQLite database per case, so retaining a snapshot across cases would
    couple unrelated temporary databases and conceal cache misses."""
    from app.services import identity_runtime

    identity_runtime.reset_runtime_state_for_tests()
    yield
    identity_runtime.reset_runtime_state_for_tests()


@pytest.fixture(autouse=True)
def _isolate_persona_runtime_cache():
    """Part 2C caches only normalized, immutable preference signals.

    Tests use independent SQLite files, so the process cache must not carry a
    tester profile or accepted preference from one file into the next.
    """
    from app.services import persona_service

    persona_service.reset_runtime_state_for_tests()
    yield
    persona_service.reset_runtime_state_for_tests()


@pytest.fixture()
def db_session():
    """A fresh, isolated SQLite database for a single test. Each test gets its
    own file (not just a shared connection), so nothing persists between tests
    and nothing touches the real app's data."""
    fd, path = tempfile.mkstemp(suffix=".db", dir=_TEST_DATA_DIR)
    os.close(fd)
    engine = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()
        os.remove(path)
