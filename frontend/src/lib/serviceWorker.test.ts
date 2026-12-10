import { expect, it, vi } from "vitest";
import source from "../../public/sw.js?raw";

function worker() {
  const events: Record<string, (event: any) => void> = {};
  const entries = new Map<string, Response>();
  const cache = { match: vi.fn(async (r: Request) => entries.get(r.url)),
    put: vi.fn(async (r: Request, v: Response) => { entries.set(r.url, v); }),
    keys: vi.fn(async () => [...entries.keys()].map((url) => new Request(url))),
    delete: vi.fn(async (r: Request) => entries.delete(r.url)) };
  const caches = { keys: vi.fn(async () => ["echo-shell-v1", "another-app"]), delete: vi.fn(), open: vi.fn(async () => cache) };
  const fetch = vi.fn(async () => new Response("public shell", { headers: { "Content-Type": "text/html" } }));
  const self = { addEventListener: (name: string, callback: any) => { events[name] = callback; },
    location: { origin: "https://echo.test" }, skipWaiting: vi.fn(), clients: { claim: vi.fn() } };
  new Function("self", "caches", "fetch", "URL", "Response", source)(self, caches, fetch, URL, Response);
  function send(path: string, init?: RequestInit) {
    let response: Promise<Response> | undefined;
    events.fetch({ request: new Request(new URL(path, self.location.origin), init), respondWith: (v: Promise<Response>) => { response = v; } });
    return response;
  }
  return { events, entries, cache, caches, fetch, send };
}

it.each(["/api", "/api/messages", "/attachments/private.png", "/unknown", "/?token=synthetic", "https://elsewhere.test/"])("does not intercept private/unknown URLs: %s", (url) => {
  const w = worker(); expect(w.send(url)).toBeUndefined(); expect(w.caches.open).not.toHaveBeenCalled();
});
it("does not intercept authenticated client requests, even for shell URLs", () => {
  const w = worker(); expect(w.send("/", { headers: { Authorization: "synthetic" } })).toBeUndefined();
  expect(w.send("/", { headers: { "X-Echo-Client": "1" } })).toBeUndefined();
});
it("updates HTML from network before using stale cached shell", async () => {
  const w = worker(); w.entries.set("https://echo.test/", new Response("old"));
  expect(await (await w.send("/")!).text()).toBe("public shell"); expect(w.cache.put).toHaveBeenCalledOnce();
});
it("never caches no-store/private/redirected or wrong-type responses", async () => {
  const w = worker();
  w.fetch.mockResolvedValue(new Response("private", { headers: { "Content-Type": "text/html", "Cache-Control": "private, no-store" } }));
  await w.send("/"); expect(w.cache.put).not.toHaveBeenCalled();
  w.fetch.mockResolvedValue(new Response("private JSON", { headers: { "Content-Type": "application/json" } }));
  await w.send("/"); expect(w.cache.put).not.toHaveBeenCalled();
  const redirected = new Response("redirected", { headers: { "Content-Type": "text/html" } });
  Object.defineProperty(redirected, "redirected", { value: true });
  w.fetch.mockResolvedValue(redirected);
  await w.send("/"); expect(w.cache.put).not.toHaveBeenCalled();
});
it("deletes only Echo shell caches on activation", async () => {
  const w = worker(); let pending!: Promise<unknown>;
  w.events.activate({ waitUntil: (v: Promise<unknown>) => { pending = v; } }); await pending;
  expect(w.caches.delete).toHaveBeenCalledExactlyOnceWith("echo-shell-v1");
});
it.each(["open", "put", "prune"])("cache %s failure cannot discard successful network HTML", async (failure) => {
  const w = worker();
  if (failure === "open") w.caches.open.mockRejectedValueOnce(new Error("Storage denied"));
  if (failure === "put") w.cache.put.mockRejectedValueOnce(new Error("Quota exceeded"));
  if (failure === "prune") w.cache.keys.mockRejectedValueOnce(new Error("Cannot prune"));
  const response = await w.send("/")!;
  expect(response.status).toBe(200); expect(await response.text()).toBe("public shell");
});

it("offline fallback is a cached public shell or an explicit 503", async () => {
  const w = worker(); w.fetch.mockRejectedValue(new Error("Synthetic offline"));
  expect((await w.send("/")!).status).toBe(503);
  w.entries.set("https://echo.test/", new Response("cached public shell", { headers: { "Content-Type": "text/html" } }));
  expect(await (await w.send("/")!).text()).toBe("cached public shell");
});
