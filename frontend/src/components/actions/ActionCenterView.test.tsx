import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import ActionCenterView from "./ActionCenterView";

// Real API client and request headers/path/body, with a synthetic HTTP boundary.
let stopped = false;
let unavailable = false;
let listsUnavailable = false;
let calls: Array<{ path: string; init?: RequestInit }> = [];

beforeEach(() => {
  stopped = false; unavailable = false; listsUnavailable = false; calls = [];
  vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
    calls.push({ path: String(path), init });
    if (String(path).endsWith("/emergency-stop") && init?.method === "POST") stopped = true;
    if (String(path).endsWith("/emergency-stop/reset") && init?.method === "POST") {
      expect(JSON.parse(String(init.body))).toEqual({ confirm: true });
      stopped = false;
    }
    if (unavailable && String(path).includes("emergency-stop")) throw new Error("synthetic offline");
    if (listsUnavailable && String(path).includes("/api/actions")) throw new Error("synthetic list failure");
    return new Response(JSON.stringify(String(path).includes("emergency-stop") ? { stopped } : []), {
      status: 200, headers: { "Content-Type": "application/json" },
    });
  }));
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

describe("accessible owner stop", () => {
  it("clicks a visible button through the real API client and requires reset confirmation", async () => {
    render(<ActionCenterView />);
    await screen.findByText("New work is allowed.");
    const button = screen.getByRole("button", { name: "Stop tools and orchestration" });
    expect(button).toHaveAttribute("type", "button");
    fireEvent.click(button);
    await screen.findByText("Stop active: new tool and model dispatch is blocked.");
    const post = calls.find(c => c.path.endsWith("/api/intelligence/emergency-stop") && c.init?.method === "POST");
    expect(post).toBeDefined();
    expect(new Headers(post?.init?.headers).get("X-Echo-Client")).toBe("1");
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    fireEvent.click(screen.getByRole("button", { name: "Allow new work" }));
    expect(calls.some(c => c.path.endsWith("/emergency-stop/reset"))).toBe(false);
    confirm.mockReturnValue(true);
    fireEvent.click(screen.getByRole("button", { name: "Allow new work" }));
    await screen.findByText("New work is allowed.");
    expect(confirm).toHaveBeenCalledWith(expect.stringContaining("Cancelled runs remain cancelled"));
  });

  it("ignores a stale status read that returns after an acknowledged stop", async () => {
    let finishRead!: (response: Response) => void;
    const fetchMock = vi.mocked(fetch);
    const fixture = fetchMock.getMockImplementation()!;
    fetchMock.mockImplementation((path, init) => {
      if (String(path).endsWith("/emergency-stop") && init?.method !== "POST") {
        return new Promise(resolve => { finishRead = resolve; });
      }
      return fixture(path, init);
    });
    render(<ActionCenterView />);
    await waitFor(() => expect(finishRead).toBeTypeOf("function"));
    fireEvent.click(screen.getByRole("button", { name: "Stop tools and orchestration" }));
    await screen.findByText("Stop active: new tool and model dispatch is blocked.");
    await act(async () => { finishRead(new Response(JSON.stringify({ stopped: false }))); });
    expect(screen.getByRole("status")).toHaveTextContent("Stop active");
  });

  it("keeps the safety control accessible when status or stop delivery fails", async () => {
    render(<ActionCenterView />);
    await screen.findByText("New work is allowed.");
    unavailable = true;
    const button = screen.getByRole("button", { name: "Stop tools and orchestration" });
    expect(button).toBeEnabled();
    fireEvent.click(button);
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("do not assume work stopped"));
    expect(screen.getByRole("status")).toHaveTextContent("Stop status not yet confirmed.");
    expect(screen.queryByText("New work is allowed.")).not.toBeInTheDocument();
    unavailable = false;
    listsUnavailable = true;
    const before = calls.length;
    fireEvent.click(screen.getByRole("button", { name: "Check stop status" }));
    await screen.findByText("Stop active: new tool and model dispatch is blocked.");
    expect(calls.slice(before).map(c => c.path)).toEqual(["/api/intelligence/emergency-stop"]);
    expect(calls.filter(c => c.init?.method === "POST").length).toBe(1);
  });
});
