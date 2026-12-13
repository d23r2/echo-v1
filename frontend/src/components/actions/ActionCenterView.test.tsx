import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import ActionCenterView from "./ActionCenterView";

// Real API client and request headers/path/body, with a synthetic HTTP boundary.
let stopped = false;
let unavailable = false;
let calls: Array<{ path: string; init?: RequestInit }> = [];

beforeEach(() => {
  stopped = false; unavailable = false; calls = [];
  vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
    calls.push({ path: String(path), init });
    if (String(path).endsWith("/emergency-stop") && init?.method === "POST") stopped = true;
    if (String(path).endsWith("/emergency-stop/reset") && init?.method === "POST") {
      expect(JSON.parse(String(init.body))).toEqual({ confirm: true });
      stopped = false;
    }
    if (unavailable && String(path).includes("emergency-stop")) throw new Error("synthetic offline");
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

  it("keeps the safety control accessible when status or stop delivery fails", async () => {
    unavailable = true;
    render(<ActionCenterView />);
    await screen.findByRole("alert");
    const button = screen.getByRole("button", { name: "Stop tools and orchestration" });
    expect(button).toBeEnabled();
    fireEvent.click(button);
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("do not assume work stopped"));
    expect(screen.queryByText("Stop active: new tool and model dispatch is blocked.")).not.toBeInTheDocument();
  });
});
