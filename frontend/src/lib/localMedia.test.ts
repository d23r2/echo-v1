import { beforeEach, describe, expect, it, vi } from "vitest";
import { mediaPermission, prepareLocalRecognition, selectLocalVoice, stopMediaTracks } from "./localMedia";
import { listPermissions } from "../api/client";

vi.mock("../api/client", () => ({ listPermissions: vi.fn() }));
class Recognition {
  static available = vi.fn(async () => "available");
  processLocally = false;
  lang = ""; interimResults = false; continuous = false;
  onresult = null; onerror = null; onend = null;
  start = vi.fn(); stop = vi.fn(); abort = vi.fn();
}
beforeEach(() => { vi.clearAllMocks(); Recognition.available.mockResolvedValue("available"); });

describe("on-device speech policy", () => {
  it("requires the local flag and an already installed pack without starting capture", async () => {
    const recognition = await prepareLocalRecognition(Recognition, "en-US");
    expect(Recognition.available).toHaveBeenCalledWith({ langs: ["en-US"], processLocally: true });
    expect(recognition.processLocally).toBe(true);
    expect(recognition.lang).toBe("en-US");
    expect(recognition.start).not.toHaveBeenCalled();
  });
  it.each(["downloadable", "downloading", "unavailable", "unknown"])("never installs or falls back for %s", async (status) => {
    Recognition.available.mockResolvedValue(status);
    await expect(prepareLocalRecognition(Recognition, "en-US")).rejects.toThrow("Nothing was downloaded");
  });
  it("rejects legacy cloud-capable constructors rather than adding a meaningless flag", async () => {
    class Legacy extends Recognition { constructor() { super(); delete (this as Partial<Recognition>).processLocally; } }
    await expect(prepareLocalRecognition(Legacy, "en-US")).rejects.toThrow("cannot guarantee");
    await expect(prepareLocalRecognition(undefined, "en-US")).rejects.toThrow("not supported");
  });
  it("never selects a remote or unknown synthesis voice", () => {
    const remote = { name: "Natural", lang: "en-US", default: true, localService: false } as SpeechSynthesisVoice;
    const local = { name: "Installed", lang: "en-US", default: false, localService: true } as SpeechSynthesisVoice;
    expect(selectLocalVoice([remote, local])).toBe(local);
    expect(selectLocalVoice([remote, { ...local, localService: undefined } as unknown as SpeechSynthesisVoice])).toBeNull();
  });
});

it("requires existing authenticated permission state and rejects missing/disabled policies", async () => {
  vi.mocked(listPermissions).mockResolvedValue([]);
  await expect(mediaPermission("voice_input")).rejects.toThrow("disabled");
  vi.mocked(listPermissions).mockResolvedValue([{ permission_key: "camera_input", level: "ask_first" }] as any);
  expect(await mediaPermission("camera_input")).toBe("ask_first");
  vi.mocked(listPermissions).mockRejectedValue(new Error("unauthenticated"));
  await expect(mediaPermission("voice_output")).rejects.toThrow("unauthenticated");
});

it("stops every device track without retaining a stream", () => {
  const stop = vi.fn(); stopMediaTracks({ getTracks: () => [{ stop }, { stop }] } as unknown as MediaStream);
  expect(stop).toHaveBeenCalledTimes(2);
  stopMediaTracks(null);
});
