# Task 08 — Single-user authentication

Implemented and independently verified locally; owner approved draft PR publication.
No dependencies added. No live deployment, credentials or network settings changed.

## Components and request flow

`backend/app/auth.py` provides offline enrollment/reset, the private credential
store, bounded login, expiring sessions and an application-wide HTTP middleware.
`main.py` installs it before all routers, inside CORS/request-ID middleware so
authentication errors retain CORS and request-ID headers. Authentication is
always enforced: there is no production disable flag or localhost bypass.
Only `/api/health`, `/api/auth/status` and `/api/auth/login` are public (plus
non-data CORS preflight). Docs/schema, chat streams, uploads/downloads, existing
and newly added HTTP routes are guarded. There are currently no WebSocket routes;
any future WebSocket implementation must explicitly authenticate its handshake.

`AuthGate` wraps the existing providers, preventing private fetches before login.
The browser checks status, submits its password, then sends the session with all
JSON, multipart, streaming and Library download requests. Logout revokes the
session and unmounts private state; a 401 returns the UI to sign-in. Role/tester
selection remains the existing simulation, and all existing backend permission,
confirmation, governance and provider controls still run after authentication.
Login identifies the single operator; it does not introduce multi-user RBAC.

## Passwords, sessions and browser protections

Offline setup uses `getpass`, not a command-line password or web enrollment.
Passwords must be 15–256 characters and are stored only as a salted scrypt hash
(N=32768, r=8, p=3, random 16-byte salt). Passwords and tokens are never logged.
The implementation uses Python's stdlib, including constant-time comparison.

The separate ignored `backend/data/auth/credentials.sqlite3` contains the password
hash, persistent account-wide attempt counter and SHA-256 hashes of random
256-bit session tokens. It does not alter Atlas, Echo's database schema or memory.
The auth directory/file use owner-only Unix permissions or an atomically replaced
protected Windows DACL, removing inherited and explicit non-owner grants (set
without elevation by the creating user). Setup fails if permission hardening
fails. Run setup as the same OS identity as the backend; host ownership and Docker
container identity must be considered separately. Do not put AUTH_DB_PATH in
tracked or shared directories. Local administrators/the backend OS identity are
trusted: filesystem access is outside this login boundary.

Sessions have a fixed 12-hour lifetime, at most ten concurrent sessions, server
revocation on logout and complete revocation on password reset. Login permits
five failed attempts per account-wide 60-second window, persisted across restart
and independent of forwarded IP headers. This deliberately trades temporary
account lockout availability for resistance to local guessing. Login bodies are
limited to 4096 bytes, including chunked requests.

Browser persistence uses a host-only, HttpOnly, SameSite=Strict cookie scoped to
`/api`. The login response also returns a bearer for native compatibility; the
frontend holds it only in memory, never localStorage/sessionStorage or URLs.
No persistent native keychain integration is introduced. After a native reload,
sign-in may be required when its webview cannot use cross-site cookies.
State-changing requests require `X-Echo-Client: 1`; all supplied Origin values
must match a separate exact allowlist. Host validation blocks DNS rebinding.
These checks supplement session authentication; CORS alone is not authentication.
Responses carry no-store caching instructions. XSS in the trusted frontend still
permits acting as the logged-in operator, so these controls do not replace XSS
prevention or OS security.

References: [OWASP password storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html),
[sessions](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html),
and [CSRF prevention](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html).

## Local setup and recovery (owner actions after deployment approval)

No real password was provisioned by this task. In the backend directory, using
the backend's existing interpreter/environment, run:

```powershell
.\.venv\Scripts\python.exe -m app.auth setup
# Forgotten password, or revoke every session:
.\.venv\Scripts\python.exe -m app.auth reset
```

Use an interactive terminal; never pass the password in shell arguments, files
or chat. For Docker, run `python -m app.auth setup` interactively inside the
backend container as its runtime identity; its existing `/app/data` bind mount
persists the auth store. Do not run setup against a different host/container
path and assume it configured the running instance. Backup the auth subdirectory
along with essential data, preserving restricted access; treat its hashes as
private. Prefer reset after disaster recovery to invalidate restored sessions.
The verified Task 01 backup remains untouched and predates this auth store.

Start/restart the updated backend and frontend only after deployment approval,
then use the existing loopback desktop URL. Browser defaults use the existing
Vite/nginx same-origin `/api` proxy. Tauri retains its loopback API default and
memory bearer; explicit VITE_API_BASE_URL remains supported. If an existing .env
overrides CORS_ORIGINS, retain its approved local entries and explicitly include
the applicable packaged origin (`http://tauri.localhost` or `tauri://localhost`).
Do not use wildcard origins. Clear the old service-worker app-shell cache once
when deploying, otherwise an old cached UI may lack the sign-in screen; the
server remains protected even with an old client. No native rebuild was run.

AUTH_COOKIE_SECURE defaults false solely for contained loopback HTTP. Future
remote access requires separate approval, HTTPS, AUTH_COOKIE_SECURE=true, exact
trusted host/origin configuration, verified tailnet identity/device policy and
real browser/mobile verification. Do not enable Serve/Funnel or LAN ports as
part of this task. Native/mobile transport contracts are covered by tests;
physical-device compatibility is not yet verified.

## Verification and rollback

Existing tests receive an actual isolated test session through TestClient headers,
not an authentication bypass. Dedicated `auth_boundary` tests omit those headers
and exercise real unauthenticated, cookie, bearer, CSRF, expiry and storage paths.
All test auth stores are temporary; ordinary tests retain the offline fixture.
No real embedding/model behavior changes or full backend run are required here.

Rollback is limited to this isolated Task 08 diff: restore only its listed source
and test files from base `e1cef0bfac8b0e585e8dbbb9eb9110660cf623a9`, after preserving
any later changes. Do not reset the primary checkout or touch private notes,
Task 01 backups, memory data or network settings. Keep remote access disabled:
rolling back removes API authentication. Keep the private auth store until the
owner decides retention; reset credentials before reusing restored sessions.

Local verification passed 77 distinct targeted backend cases (20 authentication
and 57 existing API/configuration cases), plus unchanged error/smoke checks;
22 frontend tests, typecheck/build, changed-Python lint and the secret scanner
passed. Independent review confirmed the Windows ACL correction and preservation
of server-provided download filenames. No existing assertions were weakened or
skipped. Hosted CI results are reported separately in the pull request; local
verification alone does not establish a green hosted run.
