import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import LocalCamera from "./LocalCamera";
import { listPermissions } from "../../api/client";

vi.mock("../../api/client", () => ({ listPermissions: vi.fn() }));
const stop = vi.fn();
const stream = { getTracks: () => [{ stop, onended: null }] } as unknown as MediaStream;
const getUserMedia = vi.fn(async (_constraints: MediaStreamConstraints) => stream);
beforeEach(() => {
  vi.clearAllMocks(); getUserMedia.mockResolvedValue(stream);
  vi.mocked(listPermissions).mockResolvedValue([{ permission_key: "camera_input", level: "ask_first" }] as any);
  Object.defineProperty(window, "isSecureContext", { configurable: true, value: true });
  Object.defineProperty(document, "visibilityState", { configurable: true, value: "visible" });
  Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: { getUserMedia } });
  HTMLMediaElement.prototype.play = vi.fn(async () => {});
  URL.createObjectURL = vi.fn(() => "blob:synthetic-frame"); URL.revokeObjectURL = vi.fn();
});

it("does not request any device until explicit start; never requests audio", async () => {
  const view = render(<LocalCamera onAttach={vi.fn()} onClose={vi.fn()} />);
  expect(getUserMedia).not.toHaveBeenCalled();
  fireEvent.click(screen.getByText("Start local camera"));
  await waitFor(() => expect(getUserMedia).toHaveBeenCalledOnce());
  expect(getUserMedia.mock.calls[0][0]).toMatchObject({ audio: false, video: { frameRate: { max: 15 } } });
  view.unmount(); expect(stop).toHaveBeenCalled();
});

it("an unmounted pending camera request immediately stops all returned tracks", async () => {
  let resolve!: (stream: MediaStream) => void;
  getUserMedia.mockImplementationOnce(() => new Promise((r) => { resolve = r; }));
  const view = render(<LocalCamera onAttach={vi.fn()} onClose={vi.fn()} />);
  fireEvent.click(screen.getByText("Start local camera"));
  await waitFor(() => expect(getUserMedia).toHaveBeenCalled());
  view.unmount(); await act(async () => resolve(stream));
  expect(stop).toHaveBeenCalled();
});

it("disabled or unauthenticated policy never requests a camera", async () => {
  vi.mocked(listPermissions).mockResolvedValue([]);
  render(<LocalCamera onAttach={vi.fn()} onClose={vi.fn()} />);
  fireEvent.click(screen.getByText("Start local camera"));
  await screen.findByRole("alert"); expect(getUserMedia).not.toHaveBeenCalled();
});

it.each(["background", "auth"])("%s stops an active camera", async (reason) => {
  render(<LocalCamera onAttach={vi.fn()} onClose={vi.fn()} />);
  fireEvent.click(screen.getByText("Start local camera"));
  await screen.findByText("Capture frame");
  if (reason === "background") {
    Object.defineProperty(document, "visibilityState", { configurable: true, value: "hidden" });
    act(() => document.dispatchEvent(new Event("visibilitychange")));
  } else act(() => window.dispatchEvent(new Event("echo-auth-expired")));
  expect(stop).toHaveBeenCalled(); expect(screen.queryByText("Capture frame")).not.toBeInTheDocument();
});

it("captures a bounded local JPEG; attach remains separate and clears the object URL", async () => {
  const attach = vi.fn(), close = vi.fn();
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({ drawImage: vi.fn() } as any);
  vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation((callback) => callback(new Blob(["synthetic JPEG"], { type: "image/jpeg" })));
  render(<LocalCamera onAttach={attach} onClose={close} />);
  fireEvent.click(screen.getByText("Start local camera")); await screen.findByText("Capture frame");
  const video = document.querySelector("video")!;
  Object.defineProperty(video, "videoWidth", { configurable: true, value: 1280 });
  Object.defineProperty(video, "videoHeight", { configurable: true, value: 720 });
  fireEvent.loadedMetadata(video);
  fireEvent.click(screen.getByText("Capture frame"));
  await screen.findByAltText("Local captured frame, not uploaded");
  expect(attach).not.toHaveBeenCalled(); expect(stop).toHaveBeenCalled();
  fireEvent.click(screen.getByText("Attach this frame"));
  await waitFor(() => expect(attach).toHaveBeenCalledOnce());
  expect(attach.mock.calls[0][0]).toMatchObject({ name: "camera-frame.jpg", type: "image/jpeg" });
  expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:synthetic-frame"); expect(close).toHaveBeenCalledOnce();
});

it("permission loss before capture stops tracks without producing a frame", async () => {
  render(<LocalCamera onAttach={vi.fn()} onClose={vi.fn()} />);
  fireEvent.click(screen.getByText("Start local camera")); await screen.findByText("Capture frame");
  const video = document.querySelector("video")!;
  Object.defineProperty(video, "videoWidth", { configurable: true, value: 1280 });
  Object.defineProperty(video, "videoHeight", { configurable: true, value: 720 });
  fireEvent.loadedMetadata(video);
  vi.mocked(listPermissions).mockRejectedValueOnce(new Error("Synthetic permission loss"));
  fireEvent.click(screen.getByText("Capture frame")); await screen.findByRole("alert");
  expect(stop).toHaveBeenCalled(); expect(URL.createObjectURL).not.toHaveBeenCalled();
});
