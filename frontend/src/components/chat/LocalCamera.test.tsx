import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import LocalCamera from "./LocalCamera";
import { listPermissions } from "../../api/client";

vi.mock("../../api/client", () => ({ listPermissions: vi.fn() }));
const stop = vi.fn();
const applyConstraints = vi.fn(async (_constraints: MediaTrackConstraints) => {});
const getSettings = vi.fn<() => MediaTrackSettings>(() => ({}));
const track = { stop, onended: null, applyConstraints, getSettings };
const stream = { getTracks: () => [track], getVideoTracks: () => [track], getAudioTracks: () => [] } as unknown as MediaStream;
const getUserMedia = vi.fn(async (_constraints: MediaStreamConstraints) => stream);
beforeEach(() => {
  vi.clearAllMocks(); getUserMedia.mockResolvedValue(stream); getSettings.mockReturnValue({});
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

it.each(["background", "auth", "pagehide"])("%s stops an active camera", async (reason) => {
  render(<LocalCamera onAttach={vi.fn()} onClose={vi.fn()} />);
  fireEvent.click(screen.getByText("Start local camera"));
  await screen.findByText("Capture frame");
  if (reason === "background") {
    Object.defineProperty(document, "visibilityState", { configurable: true, value: "hidden" });
    act(() => document.dispatchEvent(new Event("visibilitychange")));
  } else act(() => window.dispatchEvent(new Event(reason === "auth" ? "echo-auth-expired" : "pagehide")));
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


function dimensions(video: HTMLVideoElement, width: number, height: number) {
  Object.defineProperties(video, {
    videoWidth: { configurable: true, value: width },
    videoHeight: { configurable: true, value: height },
  });
}

async function startCamera() {
  const view = render(<LocalCamera onAttach={vi.fn()} onClose={vi.fn()} />);
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Start local camera" })));
  return { view, video: document.querySelector("video")! };
}

it("negotiates a Safari-like oversized portrait frame once on the same track", async () => {
  const { video } = await startCamera();
  dimensions(video, 1080, 1920);
  await act(async () => fireEvent.loadedMetadata(video));
  expect(applyConstraints).toHaveBeenCalledExactlyOnceWith({
    facingMode: { ideal: "environment" }, width: { ideal: 640, max: 960 }, height: { ideal: 480, max: 720 },
    frameRate: { ideal: 15, max: 15 }, resizeMode: { ideal: "crop-and-scale" },
  });
  expect(screen.getByRole("button", { name: "Capture frame" })).toBeDisabled();
  expect(getUserMedia).toHaveBeenCalledOnce();
  expect(stop).not.toHaveBeenCalled();

  dimensions(video, 480, 640);
  fireEvent(video, new Event("resize"));
  expect(screen.getByRole("button", { name: "Capture frame" })).toBeEnabled();

  dimensions(video, 1080, 1920);
  fireEvent(video, new Event("resize"));
  expect(applyConstraints).toHaveBeenCalledOnce();
  expect(stop).toHaveBeenCalledOnce();
  expect(video.srcObject).toBeNull();
});

it("requests a narrower video-only preset once when the first request is overconstrained", async () => {
  getUserMedia.mockRejectedValueOnce(new DOMException("Synthetic dimension rejection", "OverconstrainedError"));
  const { video } = await startCamera();
  expect(getUserMedia).toHaveBeenCalledTimes(2);
  expect(getUserMedia.mock.calls[1][0]).toMatchObject({
    audio: false, video: { width: { max: 960 }, height: { max: 720 }, frameRate: { max: 15 } },
  });
  dimensions(video, 640, 480);
  fireEvent.loadedMetadata(video);
  expect(screen.getByRole("button", { name: "Capture frame" })).toBeEnabled();
  expect(applyConstraints).not.toHaveBeenCalled();
});

it("does not retry a Safari camera permission denial", async () => {
  getUserMedia.mockRejectedValueOnce(new DOMException("Synthetic permission denial", "NotAllowedError"));
  await startCamera();
  expect(getUserMedia).toHaveBeenCalledOnce();
  expect(applyConstraints).not.toHaveBeenCalled();
  expect(screen.getByRole("alert")).toBeVisible();
});

it("releases the camera if the tighter request never produces bounded metadata", async () => {
  vi.useFakeTimers();
  try {
    const { video } = await startCamera();
    dimensions(video, 1080, 1920);
    await act(async () => fireEvent.loadedMetadata(video));
    expect(getUserMedia).toHaveBeenCalledOnce();
    expect(applyConstraints).toHaveBeenCalledOnce();
    await act(async () => vi.advanceTimersByTimeAsync(5000));
    expect(stop).toHaveBeenCalledOnce();
    expect(video.srcObject).toBeNull();
    expect(screen.getByRole("alert")).toHaveTextContent(/resolution exceeds local preview limits/);
    expect(screen.queryByRole("button", { name: "Capture frame" })).not.toBeInTheDocument();
  } finally {
    vi.useRealTimers();
  }
});

it("does not show or re-open a camera after cancelling pending negotiation", async () => {
  let settle!: () => void;
  applyConstraints.mockImplementationOnce(() => new Promise((resolve) => { settle = resolve; }));
  const { video } = await startCamera();
  dimensions(video, 1080, 1920);
  await act(async () => fireEvent.loadedMetadata(video));
  fireEvent.click(screen.getByRole("button", { name: "Stop and discard" }));
  expect(stop).toHaveBeenCalledOnce();
  expect(video.srcObject).toBeNull();
  dimensions(video, 640, 480);
  await act(async () => { settle(); fireEvent(video, new Event("resize")); });
  expect(getUserMedia).toHaveBeenCalledOnce();
  expect(screen.queryByRole("button", { name: "Capture frame" })).not.toBeInTheDocument();
});

it("never captures from a track reporting a frame rate above the existing cap", async () => {
  getSettings.mockReturnValue({ frameRate: 30 });
  applyConstraints.mockRejectedValueOnce(new DOMException("Synthetic cadence rejection", "OverconstrainedError"));
  const { video } = await startCamera();
  dimensions(video, 640, 480);
  await act(async () => fireEvent.loadedMetadata(video));
  expect(applyConstraints).toHaveBeenCalledOnce();
  expect(stop).toHaveBeenCalledOnce();
  expect(screen.queryByRole("button", { name: "Capture frame" })).not.toBeInTheDocument();
});

it("releases tracks after drawing and before JPEG encoding completes", async () => {
  const drawImage = vi.fn();
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({ drawImage } as any);
  let encode!: BlobCallback;
  vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementationOnce((callback) => { encode = callback; });
  const { video } = await startCamera();
  dimensions(video, 1920, 1080);
  fireEvent.loadedMetadata(video);
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Capture frame" })));
  expect(drawImage).toHaveBeenCalledWith(video, 0, 0, 1280, 720);
  expect(stop).toHaveBeenCalledOnce();
  expect(video.srcObject).toBeNull();
  expect(URL.createObjectURL).not.toHaveBeenCalled();

  fireEvent.click(screen.getByRole("button", { name: "Stop and discard" }));
  await act(async () => encode(new Blob(["synthetic late JPEG"], { type: "image/jpeg" })));
  expect(URL.createObjectURL).not.toHaveBeenCalled();
});


it("ignores a late attachment denial after a new explicit Start", async () => {
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({ drawImage: vi.fn() } as any);
  vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementationOnce(
    (callback) => callback(new Blob(["synthetic JPEG"], { type: "image/jpeg" })),
  );
  const { video } = await startCamera();
  dimensions(video, 640, 480);
  fireEvent.loadedMetadata(video);
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Capture frame" })));
  let deny!: (reason: Error) => void;
  vi.mocked(listPermissions).mockImplementationOnce(() => new Promise((_resolve, reject) => { deny = reject; }));

  fireEvent.click(screen.getByRole("button", { name: "Attach this frame" }));
  fireEvent.click(screen.getByRole("button", { name: "Stop and discard" }));
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Start local camera" })));
  fireEvent.loadedMetadata(video);
  expect(screen.getByRole("button", { name: "Capture frame" })).toBeEnabled();

  await act(async () => deny(new Error("Cancelled attachment permission request")));
  expect(stop).toHaveBeenCalledOnce();
  expect(screen.getByRole("button", { name: "Capture frame" })).toBeEnabled();
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
});
