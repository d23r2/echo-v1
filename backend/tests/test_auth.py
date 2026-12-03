"""Real authentication boundaries; all stores are disposable, no auth bypasses."""
import os
import secrets
import sqlite3
import subprocess

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.auth import COOKIE, SESSION_SECONDS, AuthStore
from app.config import get_settings
from app.main import app

pytestmark = pytest.mark.auth_boundary


@pytest.fixture()
def auth(tmp_path, monkeypatch):
    path = tmp_path / "auth" / "credentials.sqlite3"
    monkeypatch.setattr(get_settings(), "auth_db_path", str(path))
    monkeypatch.setattr(get_settings(), "auth_cookie_secure", False)
    return AuthStore(str(path))


@pytest.fixture()
def signed_in(auth):
    password = secrets.token_urlsafe(24)
    auth.setup(password)
    with TestClient(app, base_url="http://localhost", headers={"X-Echo-Client": "1"}) as client:
        response = client.post("/api/auth/login", json={"password": password})
        assert response.status_code == 200
        yield client, response.json()["token"], password


def test_unconfigured_fails_closed_without_creating_storage(auth):
    client = TestClient(app, base_url="http://localhost", headers={"X-Echo-Client": "1"})
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/auth/status").json() == {"configured": False, "authenticated": False}
    assert client.get("/api/models").status_code == 401
    assert client.post("/api/auth/login", json={"password": secrets.token_urlsafe(20)}).status_code == 503
    assert not auth.path.exists()


@pytest.mark.parametrize("path", ["/api/atlas", "/api/chat/stream", "/api/library", "/docs", "/openapi.json",
                                       "/api/permissions", "/api/future-route", "/api/health/"])
def test_all_application_paths_protected(auth, path):
    client = TestClient(app, base_url="http://localhost", headers={"X-Echo-Client": "1"})
    assert client.get(path).status_code == 401
    assert client.post(path).status_code == 401


def test_password_and_sessions_are_not_stored_in_plaintext(auth, signed_in):
    client, token, password = signed_in
    assert client.get("/api/auth/status").json()["authenticated"] is True
    with auth.connect() as db:
        row = db.execute("SELECT * FROM credential").fetchone()
        assert len(row["salt"]) == 16
        assert row["hash"] != password.encode()
        assert db.execute("SELECT hash FROM session").fetchone()[0] != token
    data = auth.path.read_bytes()
    assert password.encode() not in data
    assert token.encode() not in data
    assert len(token) >= 40


def test_cookie_attributes_and_secure_mode(auth, signed_in, monkeypatch):
    client, _, password = signed_in
    monkeypatch.setattr(get_settings(), "auth_cookie_secure", True)
    response = client.post("/api/auth/login", json={"password": password})
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "secure" in cookie
    assert "path=/api" in cookie and "domain=" not in cookie
    assert response.headers["cache-control"] == "no-store"


def test_host_origin_and_csrf_rejected(auth, signed_in):
    client, token, _ = signed_in
    for origin in ["https://attacker.invalid", "null", "http://localhost:9999"]:
        assert client.get("/api/auth/status", headers={"Origin": origin}).status_code == 403
        assert client.post("/api/auth/logout", headers={"Origin": origin}).status_code == 403
    assert client.get("/api/health", headers={"Host": "rebind.invalid"}).status_code == 400
    anonymous = TestClient(app, base_url="http://localhost")
    assert anonymous.post("/api/auth/logout", headers={"Authorization": f"Bearer {token}"}).status_code == 403
    assert client.get("/api/auth/status", headers={"Origin": "http://localhost:5174"}).status_code == 200


def test_logout_expiry_and_reset_revoke(auth, signed_in, monkeypatch):
    client, token, password = signed_in
    assert client.post("/api/auth/logout").status_code == 204
    assert not auth.valid(token)
    assert client.get("/api/models").status_code == 401
    token = auth.login(password)
    import app.auth as module
    now = module.time.time()
    with monkeypatch.context() as patch:
        patch.setattr(module.time, "time", lambda: now + SESSION_SECONDS + 1)
        assert not auth.valid(token)
    auth.setup(secrets.token_urlsafe(24), reset=True)
    assert not auth.valid(token)
    with pytest.raises(HTTPException) as error:
        auth.login(password)
    assert error.value.status_code == 401


def test_bearer_and_cookie_access_preserve_real_router_response(auth, signed_in):
    client, token, _ = signed_in
    assert client.delete("/api/atlas/nonexistent-id-xyz").status_code == 404
    anonymous = TestClient(app, base_url="http://localhost")
    assert anonymous.delete("/api/atlas/nonexistent-id-xyz", headers={
        "Authorization": f"Bearer {token}", "X-Echo-Client": "1"}).status_code == 404
    assert anonymous.get("/api/models", params={"token": token}).status_code == 401
    assert client.get("/api/models", headers={"Authorization": "Bearer invalid"}).status_code == 401


def test_persistent_throttle_and_session_bound(auth, signed_in):
    client, _, password = signed_in
    for _ in range(5):
        assert client.post("/api/auth/login", json={"password": secrets.token_urlsafe(24)}).status_code == 401
    assert AuthStore(str(auth.path)).configured()
    response = client.post("/api/auth/login", json={"password": password})
    assert response.status_code == 429 and response.headers["retry-after"] == "60"
    with auth.connect() as db:
        db.execute("UPDATE credential SET window=0")
    for _ in range(12):
        auth.login(password)
    with auth.connect() as db:
        assert db.execute("SELECT count(*) FROM session").fetchone()[0] == 10


def test_setup_never_overwrites_without_reset_and_bad_storage_denied(auth):
    auth.setup(secrets.token_urlsafe(24))
    with pytest.raises(ValueError):
        auth.setup(secrets.token_urlsafe(24))
    with pytest.raises(ValueError):
        auth.setup("short", reset=True)
    auth.path.write_bytes(b"not a database")
    client = TestClient(app, base_url="http://localhost")
    assert client.get("/api/atlas", headers={"Authorization": f"Bearer {secrets.token_urlsafe(24)}"}).status_code == 503
    with pytest.raises(sqlite3.Error):
        auth.configured()


def test_cookie_is_httponly_and_logout_clears_it(auth, signed_in):
    client, _, password = signed_in
    response = client.post("/api/auth/login", json={"password": password})
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert "secure" not in cookie  # Explicit local HTTP compatibility default.
    assert COOKIE in client.cookies
    assert "max-age=0" in client.post("/api/auth/logout").headers["set-cookie"].lower()


def test_login_body_bounded_and_errors_do_not_echo_credentials(auth, signed_in):
    client, _, _ = signed_in
    password = secrets.token_urlsafe(24)
    response = client.post("/api/auth/login", json={"password": password * 200})
    assert response.status_code == 413
    response = client.post("/api/auth/login", json={"password": password * 10})
    assert response.status_code == 422
    assert password not in response.text


def test_cors_includes_auth_rejections_and_native_preflight(auth):
    client = TestClient(app, base_url="http://localhost")
    for origin in ["http://localhost:5174", "http://tauri.localhost", "tauri://localhost"]:
        response = client.get("/api/atlas", headers={"Origin": origin})
        assert response.status_code == 401
        assert response.headers["access-control-allow-origin"] == origin
        assert "Content-Disposition" in response.headers["access-control-expose-headers"]
        preflight = client.options("/api/auth/login", headers={"Origin": origin,
            "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "X-Echo-Client"})
        assert preflight.status_code == 200


def test_private_storage_removes_existing_extra_permissions(auth):
    auth.setup(secrets.token_urlsafe(24))
    if os.name == "nt":
        for path in (auth.path.parent, auth.path):
            subprocess.run(["icacls", str(path), "/grant", "*S-1-1-0:R"],
                           check=True, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    else:
        auth.path.parent.chmod(0o777)
        auth.path.chmod(0o666)
    auth.setup(secrets.token_urlsafe(24), reset=True)
    if os.name == "nt":
        # Query actual DACLs, including explicit grants; never inspect live paths.
        for path in (auth.path.parent, auth.path):
            literal = str(path).replace("'", "''")
            kind = "Directory" if path.is_dir() else "File"
            command = (
                f"$a=[System.IO.{kind}]::GetAccessControl('{literal}'); "
                "$sid=[System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value; "
                "$bad=@($a.Access | Where-Object { "
                "($_.IdentityReference.Translate([System.Security.Principal.SecurityIdentifier]).Value -ne $sid) "
                "-or $_.IsInherited }); if ($bad.Count -ne 0 -or -not $a.AreAccessRulesProtected) {exit 1}"
            )
            result = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
                                    capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
            assert result.returncode == 0, result.stderr
    else:
        assert auth.path.parent.stat().st_mode & 0o777 == 0o700
        assert auth.path.stat().st_mode & 0o777 == 0o600
