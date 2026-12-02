import { describe, expect, it } from "vitest";

import { resolveBaseUrlForEnvironment } from "./client";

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
  });

  it("forces remote web and PWA pages through the same-origin proxy", () => {
    expect(resolveBaseUrlForEnvironment("http://localhost:8000", "echo.example.ts.net")).toBe("");
    expect(resolveBaseUrlForEnvironment("http://100.64.0.1:8000", "echo.example.ts.net")).toBe("");
    expect(resolveBaseUrlForEnvironment(undefined, "192.168.1.10")).toBe("");
  });
});
