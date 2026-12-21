"""Single-user authentication. No network enrollment, JWT, or extra dependencies."""

import argparse
import csv
import ctypes
import getpass
import hashlib
import hmac
import os
import secrets
import sqlite3
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field, SecretStr
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from app.config import get_settings

COOKIE = "echo_session"
SESSION_SECONDS = 12 * 60 * 60
CSRF_HEADER = "x-echo-client"
router = APIRouter(prefix="/api/auth", tags=["authentication"])


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _password_hash(password: str, salt: bytes) -> bytes:
    # OWASP's 32 MiB / three-pass scrypt configuration; no production test bypass.
    return hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=3, maxmem=64 * 1024**2)


def _secure_path(path: Path, *, directory: bool = False) -> None:
    if os.name == "nt":
        from ctypes import wintypes

        identity = subprocess.check_output(
            ["whoami", "/user", "/fo", "csv", "/nh"], text=True, creationflags=subprocess.CREATE_NO_WINDOW
        )
        sid = next(csv.reader(identity.strip().splitlines()))[1]
        # Replace the DACL atomically, including explicit old grants. icacls
        # /inheritance:r /grant:r alone leaves unrelated explicit ACEs intact.
        api = ctypes.WinDLL("advapi32", use_last_error=True)
        api.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [
            wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p]
        api.ConvertStringSecurityDescriptorToSecurityDescriptorW.restype = wintypes.BOOL
        api.GetSecurityDescriptorDacl.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.BOOL),
                                                ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.BOOL)]
        api.GetSecurityDescriptorDacl.restype = wintypes.BOOL
        api.SetNamedSecurityInfoW.argtypes = [wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD,
                                             ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
        api.SetNamedSecurityInfoW.restype = wintypes.DWORD
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.LocalFree.argtypes = [ctypes.c_void_p]
        kernel.LocalFree.restype = ctypes.c_void_p
        descriptor = ctypes.c_void_p()
        inheritance = "OICI" if directory else ""
        sddl = f"D:P(A;{inheritance};FA;;;{sid})"
        if not api.ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl, 1, ctypes.byref(descriptor), None):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            present, defaulted, dacl = wintypes.BOOL(), wintypes.BOOL(), ctypes.c_void_p()
            if not api.GetSecurityDescriptorDacl(descriptor, ctypes.byref(present),
                                                ctypes.byref(dacl), ctypes.byref(defaulted)):
                raise ctypes.WinError(ctypes.get_last_error())
            result = api.SetNamedSecurityInfoW(str(path), 1, 0x80000004, None, None, dacl, None)
            if result:
                raise ctypes.WinError(result)
        finally:
            kernel.LocalFree(descriptor)
    else:
        path.chmod(0o700 if directory else 0o600)


class AuthStore:
    def __init__(self, path: str):
        self.path = Path(path)

    @contextmanager
    def connect(self):
        # Read/write mode must never create an empty DB or silently enroll a user.
        db = sqlite3.connect(self.path.resolve().as_uri() + "?mode=rw", uri=True, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def configured(self) -> bool:
        if not self.path.exists():
            return False
        with self.connect() as db:
            return db.execute("SELECT 1 FROM credential WHERE id=1").fetchone() is not None

    def setup(self, password: str, *, reset: bool = False) -> None:
        if not 15 <= len(password) <= 256:
            raise ValueError("Use a password of 15 to 256 characters.")
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        _secure_path(self.path.parent, directory=True)
        if not self.path.exists():
            descriptor = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(descriptor)
        _secure_path(self.path)
        salt = secrets.token_bytes(16)
        hashed = _password_hash(password, salt)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS credential "
                       "(id INTEGER PRIMARY KEY CHECK(id=1), salt BLOB, hash BLOB, failures INTEGER, window REAL)")
            db.execute("CREATE TABLE IF NOT EXISTS session (hash TEXT PRIMARY KEY, expires REAL, created REAL)")
            if db.execute("SELECT 1 FROM credential").fetchone() and not reset:
                raise ValueError("Already configured; use reset to revoke sessions and replace the password.")
            db.execute("INSERT OR REPLACE INTO credential VALUES (1,?,?,0,0)", (salt, hashed))
            db.execute("DELETE FROM session")

    def login(self, password: str) -> str:
        if not self.configured():
            raise HTTPException(503, "Offline authentication setup is required.")
        now = time.time()
        with self.connect() as db:
            # Account-wide persistent throttle: cannot be bypassed by forging forwarded IP headers.
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM credential WHERE id=1").fetchone()
            failures = row["failures"] if now - row["window"] < 60 else 0
            window = row["window"] if failures else now
            if failures >= 5:
                raise HTTPException(429, "Too many attempts. Try again later.", headers={"Retry-After": "60"})
            valid = hmac.compare_digest(_password_hash(password, row["salt"]), row["hash"])
            db.execute("UPDATE credential SET failures=?, window=? WHERE id=1",
                       (0 if valid else failures + 1, window))
            if valid:
                token = secrets.token_urlsafe(32)
                db.execute("DELETE FROM session WHERE expires <= ?", (now,))
                # Bound storage and simultaneous sessions without changing application permissions.
                db.execute("DELETE FROM session WHERE hash IN "
                           "(SELECT hash FROM session ORDER BY created DESC LIMIT -1 OFFSET 9)")
                db.execute("INSERT INTO session VALUES (?,?,?)", (_digest(token), now + SESSION_SECONDS, now))
        if not valid:
            raise HTTPException(401, "Invalid credentials.")
        return token

    def valid(self, token: str | None) -> bool:
        if not token or len(token) > 128 or not self.path.exists():
            return False
        with self.connect() as db:
            return db.execute("SELECT 1 FROM session WHERE hash=? AND expires>?",
                              (_digest(token), time.time())).fetchone() is not None

    def revoke(self, token: str) -> None:
        with self.connect() as db:
            db.execute("DELETE FROM session WHERE hash=?", (_digest(token),))


def store() -> AuthStore:
    return AuthStore(get_settings().auth_db_path)


def _token(request: Request) -> str | None:
    authorization = request.headers.get("authorization")
    if authorization is not None:
        scheme, _, token = authorization.partition(" ")
        return token if scheme.lower() == "bearer" else None
    return request.cookies.get(COOKIE)


def request_session_valid(request: Request) -> bool:
    return store().valid(_token(request))


class AuthenticationMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        settings = get_settings()
        hosts = set(settings.auth_allowed_hosts.split(","))
        origins = set(settings.auth_allowed_origins.split(","))
        if request.url.hostname not in hosts:
            return JSONResponse({"detail": "Untrusted host."}, 400)
        origin = request.headers.get("origin")
        if origin is not None and origin not in origins:
            return JSONResponse({"detail": "Untrusted origin."}, 403)
        if request.method == "OPTIONS":
            return await call_next(request)  # CORS preflight carries no credentials or application data.
        public = request.url.path in {"/api/health", "/api/auth/status", "/api/auth/login"}
        if request.method not in {"GET", "HEAD"}:
            # A custom header cannot be sent by a cross-origin HTML form; hostile origins
            # are rejected above even if an operator accidentally broadens CORS later.
            if request.headers.get(CSRF_HEADER) != "1":
                return JSONResponse({"detail": "Echo client header required."}, 403)
        if request.url.path == "/api/auth/login":
            # Bound JSON parsing even for chunked uploads; Starlette's request
            # cache replays this bounded body to the downstream login endpoint.
            body = bytearray()
            async for chunk in request.stream():
                if len(body) + len(chunk) > 4096:
                    return JSONResponse({"detail": "Login request too large."}, 413)
                body.extend(chunk)
            request._body = bytes(body)
        try:
            if not public and not request_session_valid(request):
                return JSONResponse({"detail": "Authentication required."}, 401,
                                    headers={"WWW-Authenticate": "Bearer", "Cache-Control": "no-store"})
            response = await call_next(request)
        except sqlite3.Error:
            return JSONResponse({"detail": "Authentication storage unavailable."}, 503)
        response.headers["Cache-Control"] = "no-store"
        return response


class LoginInput(BaseModel):
    password: SecretStr = Field(max_length=256)


@router.get("/status")
def status(request: Request):
    return {"configured": store().configured(), "authenticated": store().valid(_token(request))}


@router.post("/login")
def login(body: LoginInput, response: Response):
    token = store().login(body.password.get_secret_value())
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True,
                        secure=get_settings().auth_cookie_secure, samesite="strict", path="/api")
    # Native clients can keep a bearer in memory/OS keychain; browser persistence
    # uses only the HttpOnly cookie. Never put this token in URLs or Web Storage.
    return {"authenticated": True, "token": token}


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response):
    store().revoke(_token(request) or "")
    response.delete_cookie(COOKIE, path="/api", secure=get_settings().auth_cookie_secure,
                           httponly=True, samesite="strict")


def main():
    parser = argparse.ArgumentParser(description="Offline Echo single-user credential setup/reset")
    parser.add_argument("operation", choices=["setup", "reset"])
    args = parser.parse_args()
    password = getpass.getpass("New Echo password (15–256 characters): ")
    if password != getpass.getpass("Confirm password: "):
        parser.error("Passwords do not match.")
    try:
        store().setup(password, reset=args.operation == "reset")
    except (ValueError, OSError, sqlite3.Error, subprocess.SubprocessError):
        parser.exit(1, "Credential setup failed; check password length, existing setup and storage permissions.\n")
    print("Echo credentials saved privately. Previous sessions revoked.")


if __name__ == "__main__":
    main()
