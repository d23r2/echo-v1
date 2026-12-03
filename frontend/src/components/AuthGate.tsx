import { FormEvent, ReactNode, useEffect, useState } from "react";
import { clearSessionToken, getAuthStatus, login, logout } from "../api/client";

export default function AuthGate({ children }: { children: ReactNode }) {
  const [ready, setReady] = useState(false);
  const [configured, setConfigured] = useState<boolean | null>(null);
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    getAuthStatus().then((status) => {
      if (active) { setConfigured(status.configured); setReady(status.authenticated); }
    }).catch(() => { if (active) setError("Cannot reach Echo. Check the local backend and reload."); });
    const expired = () => { clearSessionToken(); setReady(false); setPassword(""); };
    window.addEventListener("echo-auth-expired", expired);
    return () => { active = false; window.removeEventListener("echo-auth-expired", expired); };
  }, []);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(""); setBusy(true);
    try { await login(password); setPassword(""); setReady(true); }
    catch { setError("Sign-in failed. Check your password, or wait a minute after repeated attempts."); }
    finally { setPassword(""); setBusy(false); }
  }

  async function signOut() {
    setBusy(true); setError("");
    try { await logout(); setReady(false); }
    catch { setError("Sign-out could not be confirmed. Check the backend and try again."); }
    finally { setBusy(false); }
  }

  if (ready) return <>
    <div className="flex items-center justify-end gap-3 bg-zinc-950 px-4 text-zinc-200">
      {error && <span role="alert">{error}</span>}
      <button className="min-h-11 px-3" onClick={signOut} disabled={busy}>Sign out</button>
    </div>
    {children}
  </>;

  return <main className="flex min-h-screen items-center justify-center bg-zinc-950 p-6 text-zinc-100">
    <form onSubmit={submit} className="w-full max-w-sm space-y-4">
      <h1 className="text-xl">Sign in to Echo</h1>
      {configured === false && <p>Set up your password using Echo’s offline setup command. Then reload this page.</p>}
      {configured && <>
        <label className="block">Password
          <input className="mt-2 w-full rounded bg-zinc-800 p-3" type="password"
            autoComplete="current-password" value={password} maxLength={256}
            onChange={(event) => setPassword(event.target.value)} required />
        </label>
        <button className="min-h-11 rounded bg-indigo-600 px-4" disabled={busy} type="submit">
          {busy ? "Signing in…" : "Sign in"}
        </button>
      </>}
      {configured === null && !error && <p>Connecting to Echo…</p>}
      {error && <p role="alert">{error}</p>}
    </form>
  </main>;
}
