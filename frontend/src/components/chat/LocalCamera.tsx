import { useCallback, useEffect, useRef, useState } from "react";
import { mediaPermission, stopMediaTracks } from "../../lib/localMedia";

const pageHidden = () => document.visibilityState === "hidden";
const MAX_PREVIEW = { width: 1920, height: 1080, frameRate: 15 };
const PREFERRED_VIDEO: MediaTrackConstraints = {
  facingMode: { ideal: "environment" },
  width: { ideal: 1280, max: MAX_PREVIEW.width },
  height: { ideal: 720, max: MAX_PREVIEW.height },
  frameRate: { ideal: 15, max: MAX_PREVIEW.frameRate },
};
const SMALL_VIDEO: MediaTrackConstraints & { resizeMode: ConstrainDOMString } = {
  facingMode: PREFERRED_VIDEO.facingMode,
  width: { ideal: 640, max: 960 },
  height: { ideal: 480, max: 720 },
  frameRate: { ideal: 15, max: MAX_PREVIEW.frameRate },
  resizeMode: { ideal: "crop-and-scale" },
};
const NEGOTIATION_MS = 5000;
const RESOLUTION_ERROR = "Camera resolution exceeds local preview limits.";

function previewExceedsLimits(node: HTMLVideoElement, track: MediaStreamTrack) {
  const settings = track.getSettings?.();
  return node.videoWidth > MAX_PREVIEW.width || node.videoHeight > MAX_PREVIEW.height
    || (settings?.width ?? 0) > MAX_PREVIEW.width || (settings?.height ?? 0) > MAX_PREVIEW.height
    || (settings?.frameRate ?? 0) > MAX_PREVIEW.frameRate;
}

/** Local pixel preview/frame capture only. Upload is the existing explicit Send. */
export default function LocalCamera({ onAttach, onClose, visionAvailable = false }: { onAttach: (file: File) => void; onClose: () => void; visionAvailable?: boolean }) {
  const video = useRef<HTMLVideoElement | null>(null);
  const setVideo = useCallback((node: HTMLVideoElement | null) => {
    // React detaches refs before passive unmount cleanup can read the old node.
    if (video.current && video.current !== node) video.current.srcObject = null;
    video.current = node;
  }, []);
  const stream = useRef<MediaStream | null>(null);
  const operation = useRef(0);
  const alive = useRef(true);
  const negotiation = useRef<"available" | "applying" | "awaiting-size" | "used">("available");
  const negotiationTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const preview = useRef<string | null>(null);
  const frame = useRef<File | null>(null);
  const [active, setActive] = useState(false);
  const [busy, setBusy] = useState(false);
  const [ready, setReady] = useState(false);
  const [image, setImage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  function releaseCamera() {
    clearTimeout(negotiationTimer.current);
    const opened = stream.current;
    stream.current = null;
    stopMediaTracks(opened);
    if (video.current) video.current.srcObject = null;
    setActive(false); setReady(false);
  }
  function stopStream() {
    operation.current++;
    releaseCamera();
    setBusy(false);
  }
  function clearFrame() {
    if (preview.current) URL.revokeObjectURL(preview.current);
    preview.current = null; frame.current = null; setImage(null);
  }
  function stopAll() { stopStream(); clearFrame(); }

  useEffect(() => {
    alive.current = true;
    const stop = () => { stopAll(); };
    const hide = () => { if (pageHidden()) stop(); };
    document.addEventListener("visibilitychange", hide);
    window.addEventListener("echo-auth-expired", stop);
    window.addEventListener("pagehide", stop);
    return () => {
      alive.current = false; stop();
      document.removeEventListener("visibilitychange", hide);
      window.removeEventListener("echo-auth-expired", stop);
      window.removeEventListener("pagehide", stop);
    };
  }, []);

  useEffect(() => {
    if (!active) return;
    const epoch = operation.current;
    const monitor = setInterval(() => {
      void mediaPermission("camera_input").catch(() => {
        if (epoch !== operation.current || !alive.current) return;
        stopAll(); setError("Camera access was revoked or could not be verified.");
      });
    }, 5000);
    const limit = setTimeout(() => { stopStream(); setError("Camera paused after one minute. Start it again when needed."); }, 60000);
    return () => { clearInterval(monitor); clearTimeout(limit); };
  }, [active]);

  function isCurrent(epoch: number) {
    return alive.current && epoch === operation.current && !pageHidden();
  }

  function rejectResolution() {
    stopAll(); setError(RESOLUTION_ERROR);
  }

  async function negotiateResolution(track: MediaStreamTrack, epoch: number) {
    negotiation.current = "applying";
    setReady(false);
    negotiationTimer.current = setTimeout(() => {
      if (isCurrent(epoch)) rejectResolution();
    }, NEGOTIATION_MS);
    try {
      await mediaPermission("camera_input");
      if (!isCurrent(epoch)) return;
      await track.applyConstraints(SMALL_VIDEO);
      if (!isCurrent(epoch)) return;
      // The element may still report the previous frame until its next resize event.
      negotiation.current = "awaiting-size";
      inspectPreview();
    } catch {
      if (isCurrent(epoch)) rejectResolution();
    }
  }

  function inspectPreview() {
    const node = video.current;
    const track = stream.current?.getVideoTracks()[0];
    if (!node || !track || pageHidden() || negotiation.current === "applying") return;

    if (previewExceedsLimits(node, track)) {
      if (negotiation.current === "awaiting-size") return; // Bounded by the negotiation timer.
      if (negotiation.current === "available" && typeof track.applyConstraints === "function") {
        void negotiateResolution(track, operation.current);
      } else rejectResolution();
      return;
    }
    const hasFrame = node.videoWidth > 0 && node.videoHeight > 0;
    if (hasFrame && negotiation.current === "awaiting-size") {
      negotiation.current = "used";
      clearTimeout(negotiationTimer.current);
    }
    setReady(hasFrame);
  }

  async function start() {
    stopAll(); setError(null);
    negotiation.current = "available";
    const epoch = operation.current;
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
      setError("Local camera preview requires a supported secure browser context."); return;
    }
    setBusy(true);
    try {
      await mediaPermission("camera_input"); // explicit Start confirms ask_first
      if (!isCurrent(epoch)) return;
      let opened: MediaStream;
      try {
        opened = await navigator.mediaDevices.getUserMedia({ audio: false, video: PREFERRED_VIDEO });
      } catch (error) {
        if (!(error instanceof DOMException) || error.name !== "OverconstrainedError") throw error;
        if (!isCurrent(epoch)) return;
        await mediaPermission("camera_input");
        if (!isCurrent(epoch)) return;
        negotiation.current = "used";
        opened = await navigator.mediaDevices.getUserMedia({ audio: false, video: SMALL_VIDEO });
      }
      if (!isCurrent(epoch)) { stopMediaTracks(opened); return; }
      stream.current = opened;
      const [track, extra] = opened.getVideoTracks();
      if (!track || extra || opened.getAudioTracks().length || !video.current) {
        throw new Error("Video-only camera unavailable");
      }
      track.onended = () => { if (stream.current === opened) stopStream(); };
      video.current.srcObject = opened;
      setActive(true); setBusy(false);
      await video.current.play();
    } catch {
      if (!alive.current || epoch !== operation.current) return;
      stopStream(); setError("Camera unavailable or permission denied. You can attach an existing file instead.");
    }
  }

  async function capture() {
    const epoch = operation.current;
    setBusy(true); setError(null);
    try {
      await mediaPermission("camera_input");
      if (!alive.current || epoch !== operation.current || !stream.current) return;
      const node = video.current;
      const track = stream.current.getVideoTracks()[0];
      if (!node || !track || !node.videoWidth || !node.videoHeight || previewExceedsLimits(node, track)
        || negotiation.current === "applying" || negotiation.current === "awaiting-size") {
        throw new Error("unsupported frame");
      }
      const { videoWidth: width, videoHeight: height } = node;
      const scale = Math.min(1, 1280 / width, 720 / height);
      const canvas = document.createElement("canvas");
      canvas.width = Math.max(1, Math.round(width * scale)); canvas.height = Math.max(1, Math.round(height * scale));
      const ctx = canvas.getContext("2d");
      if (!ctx) throw new Error("canvas unavailable");
      ctx.drawImage(node, 0, 0, canvas.width, canvas.height);
      releaseCamera(); // The drawn frame no longer needs an active camera.
      let blob: Blob | null;
      try {
        blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.85));
      } finally {
        canvas.width = canvas.height = 0;
      }
      if (!alive.current || epoch !== operation.current) return;
      if (!blob || blob.type !== "image/jpeg" || blob.size > 2 * 1024 * 1024) throw new Error("unsupported frame");
      stopStream(); clearFrame();
      frame.current = new File([blob], "camera-frame.jpg", { type: "image/jpeg" });
      preview.current = URL.createObjectURL(blob); setImage(preview.current);
    } catch {
      if (alive.current && epoch === operation.current) { stopAll(); setError("Frame could not be captured within local limits or permissions."); }
    }
  }

  async function attach() {
    const epoch = operation.current;
    try {
      await mediaPermission("camera_input");
      if (!isCurrent(epoch) || !frame.current) return;
      onAttach(frame.current); stopAll(); onClose();
    } catch { if (isCurrent(epoch)) { stopAll(); setError("Camera attachment access could not be verified."); } }
  }

  return <section aria-label="Local camera" className="mb-2 rounded-xl border border-zinc-700 bg-zinc-900 p-3 text-sm text-zinc-200">
    <p>Preview stays on this device. Capture a frame, then choose Attach and Send to upload it.</p>
    <p className="mt-1 text-xs text-zinc-400">{visionAvailable ? "Choose local media analysis on Send for an unverified visual interpretation." : "Image understanding is unavailable until a supported local vision model is enabled."} No microphone or background recording.</p>
    <video ref={setVideo} muted playsInline onLoadedMetadata={inspectPreview} onResize={inspectPreview}
      className={active && ready ? "my-2 max-h-56 max-w-full" : "invisible absolute h-px w-px"} />
    {image && <img src={image} alt="Local captured frame, not uploaded" className="my-2 max-h-56 max-w-full" />}
    <div className="mt-2 flex flex-wrap gap-3">
      {!active && !image && <button onClick={() => void start()} disabled={busy}>Start local camera</button>}
      {active && <button onClick={() => void capture()} disabled={busy || !ready}>Capture frame</button>}
      {image && <button onClick={() => void attach()}>Attach this frame</button>}
      {(active || busy || image) && <button onClick={stopAll}>Stop and discard</button>}
      <button onClick={() => { stopAll(); onClose(); }}>Close camera</button>
    </div>
    {error && <p role="alert" className="mt-2 text-red-300">{error}</p>}
  </section>;
}
