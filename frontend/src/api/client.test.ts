import { afterEach, describe, expect, it, vi } from "vitest";

import { authHeaders, clearSessionToken, getAuthStatus, login, logout, resolveBaseUrlForEnvironment,
  sendChatMessageWithFiles, streamChatMessage, downloadLibraryItem } from "./client";

afterEach(() => { clearSessionToken(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

it("sends the Save only receipt key through the authenticated multipart upload", async () => {
  const request = vi.fn().mockResolvedValue(new Response("{}"));
  vi.stubGlobal("fetch", request);
  const file = new File(["synthetic JPEG"], "synthetic.jpg", { type: "image/jpeg" });
  const key = "581f6177-47aa-4ec4-9d15-98ae55cff2bd";
  await sendChatMessageWithFiles("", "ollama", [file], undefined, false, key);
  expect(request).toHaveBeenCalledOnce();
  const [url, init] = request.mock.calls[0];
  expect(url).toContain("/api/chat/send-with-files");
  expect(init.body.get("save_only_id")).toBe(key);
  expect(init.body.get("analyze_media")).toBe("false");
  expect(init.body.get("files").name).toBe("synthetic.jpg");
});

describe("stream termination", () => {
  it("reports a premature close once and does not confirm partial text", async () => {
    const request = vi.fn().mockResolvedValue(new Response('event: token\ndata: {"text":"partial"}\n\n'));
    const onToken = vi.fn(), onDone = vi.fn(), onError = vi.fn();
    vi.stubGlobal("fetch", request);
    await streamChatMessage("test", "ollama", undefined, { onToken, onDone, onError });
    expect(onToken).toHaveBeenCalledExactlyOnceWith("partial");
    expect(onDone).not.toHaveBeenCalled();
    expect(onError).toHaveBeenCalledExactlyOnceWith("Connection ended before Echo confirmed a reply.");
    expect(request).toHaveBeenCalledOnce();
  });

  it("accepts the first terminal event and ignores following events", async () => {
    const wire = 'event: done\ndata: {"content":"complete"}\n\nevent: token\ndata: {"text":"late"}\n\n';
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(wire)));
    const onToken = vi.fn(), onDone = vi.fn(), onError = vi.fn();
    await streamChatMessage("test", "ollama", undefined, { onToken, onDone, onError });
    expect(onDone).toHaveBeenCalledExactlyOnceWith({ content: "complete" });
    expect(onError).not.toHaveBeenCalled();
    expect(onToken).not.toHaveBeenCalled();
  });
});

describe("authentication transport", () => {
  it("uses the same-origin proxy by default for local browser sessions", () => {
    expect(resolveBaseUrlForEnvironment(undefined, "localhost")).toBe("");
  });

  it("keeps the token in memory and authenticates JSON, multipart and streaming requests", async () => {
    const token = crypto.randomUUID();
    const stored = vi.spyOn(Storage.prototype, "setItem");
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(new Response(JSON.stringify({ token })))
      .mockResolvedValueOnce(new Response(JSON.stringify({ configured: true, authenticated: true })))
      .mockResolvedValueOnce(new Response(JSON.stringify({})))
      .mockResolvedValueOnce(new Response(null, { status: 401 }));
    vi.stubGlobal("fetch", fetchMock);
    vi.spyOn(console, "error").mockImplementation(() => {});
    await login(crypto.randomUUID());
    await getAuthStatus();
    await sendChatMessageWithFiles("hello", "ollama", []);
    const expired = vi.fn();
    window.addEventListener("echo-auth-expired", expired, { once: true });
    await streamChatMessage("hello", "ollama", undefined, {});
    for (const [, init] of fetchMock.mock.calls) {
      expect(init.credentials).toBe("include");
      expect(init.headers["X-Echo-Client"]).toBe("1");
    }
    for (const [, init] of fetchMock.mock.calls.slice(1)) {
      expect(init.headers.Authorization).toBe(`Bearer ${token}`);
    }
    expect(fetchMock.mock.calls[2][1].headers["Content-Type"]).toBeUndefined();
    expect(expired).toHaveBeenCalledOnce();
    expect(authHeaders().Authorization).toBeUndefined();
    expect(stored).not.toHaveBeenCalled();
  });

  it("revokes the session before clearing its in-memory token", async () => {
    vi.stubGlobal("fetch", vi.fn()
      .mockResolvedValueOnce(new Response(JSON.stringify({ token: crypto.randomUUID() })))
      .mockResolvedValueOnce(new Response(null, { status: 204 })));
    await login(crypto.randomUUID());
    expect(authHeaders().Authorization).toBeDefined();
    await logout();
    expect(authHeaders().Authorization).toBeUndefined();
  });

  it.each([
    ['attachment; filename="original.csv"', "original.csv"],
    ["attachment; filename*=utf-8''r%C3%A9sum%C3%A9.pdf", "résumé.pdf"],
  ])("downloads through headers preserving filename: %s", async (disposition, expectedName) => {
    const token = crypto.randomUUID();
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(new Response(JSON.stringify({ token })))
      .mockResolvedValueOnce(new Response("file data", { headers: { "Content-Disposition": disposition } }));
    vi.stubGlobal("fetch", fetchMock);
    const names: string[] = [];
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function(this: HTMLAnchorElement) {
      names.push(this.download);
    });
    Object.defineProperty(URL, "createObjectURL", { configurable: true, value: vi.fn(() => "blob:download") });
    await login(crypto.randomUUID());
    await downloadLibraryItem("synthetic-item", "report.txt");
    const [url, init] = fetchMock.mock.calls[1];
    expect(url).not.toContain(token);
    expect(init.headers.Authorization).toBe(`Bearer ${token}`);
    expect(click).toHaveBeenCalledOnce();
    expect(names).toEqual([expectedName]);
  });
});

describe("resolveBaseUrlForEnvironment", () => {
  it("uses the configured backend for a local browser", () => {
    expect(resolveBaseUrlForEnvironment("http://localhost:8000", "localhost")).toBe(
      "http://localhost:8000",
    );
  });

  it("preserves loopback backend access for the Tauri desktop host", () => {
    expect(resolveBaseUrlForEnvironment("http://localhost:8000", "tauri.localhost")).toBe(
      "http://localhost:8000",
    );
    expect(resolveBaseUrlForEnvironment(undefined, "tauri.localhost")).toBe("http://localhost:8000");
    expect(resolveBaseUrlForEnvironment(undefined, "localhost", "tauri:")).toBe("http://localhost:8000");
  });

  it("forces remote web and PWA pages through the same-origin proxy", () => {
    expect(resolveBaseUrlForEnvironment("http://localhost:8000", "echo.example.ts.net")).toBe("");
    expect(resolveBaseUrlForEnvironment("http://100.64.0.1:8000", "echo.example.ts.net")).toBe("");
    expect(resolveBaseUrlForEnvironment(undefined, "192.168.1.10")).toBe("");
  });
});
