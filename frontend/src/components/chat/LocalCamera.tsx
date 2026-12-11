import { useCallback, useEffect, useRef, useState } from "react";
import { mediaPermission, stopMediaTracks } from "../../lib/localMedia";

const pageHidden = () => document.visibilityState === "hidden";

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
  const preview = useRef<string | null>(null);
  const frame = useRef<File | null>(null);
  const [active, setActive] = useState(false);
  const [busy, setBusy] = useState(false);
  const [ready, setReady] = useState(false);
  const [image, setImage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  function stopStream() {
    operation.current++;
    stopMediaTracks(stream.current);
    stream.current = null;
    if (video.current) video.current.srcObject = null;
    setActive(false); setBusy(false); setReady(false);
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
    return () => {
      alive.current = false; stop();
      document.removeEventListener("visibilitychange", hide);
      window.removeEventListener("echo-auth-expired", stop);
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

  async function start() {
    stopAll(); setError(null);
    const epoch = operation.current;
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
      setError("Local camera preview requires a supported secure browser context."); return;
    }
    setBusy(true);
    try {
      await mediaPermission("camera_input"); // explicit Start confirms ask_first
      if (!alive.current || epoch !== operation.current || pageHidden()) return;
      const opened = await navigator.mediaDevices.getUserMedia({ audio: false, video: {
        facingMode: { ideal: "environment" }, width: { ideal: 1280, max: 1920 },
        height: { ideal: 720, max: 1080 }, frameRate: { ideal: 15, max: 15 },
      } });
      if (!alive.current || epoch !== operation.current || pageHidden()) { stopMediaTracks(opened); return; }
      stream.current = opened;
      opened.getTracks().forEach((track) => { track.onended = () => { if (stream.current === opened) stopStream(); }; });
      if (!video.current) { stopStream(); return; }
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
      const width = video.current?.videoWidth ?? 0, height = video.current?.videoHeight ?? 0;
      if (!width || !height || width > 1920 || height > 1080) throw new Error("unsupported frame");
      const scale = Math.min(1, 1280 / width, 720 / height);
      const canvas = document.createElement("canvas");
      canvas.width = Math.max(1, Math.round(width * scale)); canvas.height = Math.max(1, Math.round(height * scale));
      const ctx = canvas.getContext("2d");
      if (!ctx || !video.current) throw new Error("canvas unavailable");
      ctx.drawImage(video.current, 0, 0, canvas.width, canvas.height);
      const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.85));
      canvas.width = canvas.height = 0;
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
      if (!alive.current || epoch !== operation.current || !frame.current) return;
      onAttach(frame.current); stopAll(); onClose();
    } catch { if (alive.current) { stopAll(); setError("Camera attachment access could not be verified."); } }
  }

  return <section aria-label="Local camera" className="mb-2 rounded-xl border border-zinc-700 bg-zinc-900 p-3 text-sm text-zinc-200">
    <p>Preview stays on this device. Capture a frame, then choose Attach and Send to upload it.</p>
    <p className="mt-1 text-xs text-zinc-400">{visionAvailable ? "Choose local media analysis on Send for an unverified visual interpretation." : "Image understanding is unavailable until a supported local vision model is enabled."} No microphone or background recording.</p>
    <video ref={setVideo} muted playsInline onLoadedMetadata={() => {
      if (!alive.current || !stream.current || !video.current) return;
      if (video.current.videoWidth > 1920 || video.current.videoHeight > 1080) { stopAll(); setError("Camera resolution exceeds local preview limits."); }
      else setReady(video.current.videoWidth > 0 && video.current.videoHeight > 0);
    }} className={active ? "my-2 max-h-56 max-w-full" : "hidden"} />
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
