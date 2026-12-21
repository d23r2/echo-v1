import { useRef, useState } from "react";
import { getPersonaSettings, transcribeVoiceDraft } from "../api/client";
import { mediaPermission, stopMediaTracks } from "./localMedia";

const MAX_BYTES = 1024 * 1024;
const RECORDING_MS = 20_000;
const TRANSCRIPTION_MS = 20_000;

type Phase = "requesting" | "recording" | "ready" | "transcribing";
type Recording = {
  abort: AbortController;
  stream?: MediaStream;
  recorder?: MediaRecorder;
  timer?: ReturnType<typeof setTimeout>;
  chunks: Blob[];
  bytes: number;
  ready: boolean;
};

export function useVoiceDraft(onDraft: (text: string) => void, onError: (message: string) => void) {
  const current = useRef<Recording | null>(null);
  const [phase, setPhase] = useState<Phase | null>(null);

  const mime = typeof MediaRecorder === "undefined" || !MediaRecorder.isTypeSupported || !navigator.mediaDevices?.getUserMedia
    ? undefined : ["audio/mp4", "audio/webm"].find((type) => MediaRecorder.isTypeSupported(type));

  function cancel() {
    const record = current.current;
    if (!record) return;
    current.current = null;
    record.abort.abort();
    clearTimeout(record.timer);
    record.chunks.length = 0;
    const recorder = record.recorder;
    if (recorder) {
      recorder.ondataavailable = null;
      recorder.onerror = null;
      recorder.onstop = null;
      if (recorder.state !== "inactive") {
        try { recorder.stop(); } catch { /* Tracks still need to be released. */ }
      }
    }
    stopMediaTracks(record.stream ?? null);
    setPhase(null);
  }

  function fail(record: Recording, message: string) {
    if (current.current !== record) return;
    cancel();
    onError(message);
  }

  function stop() {
    const record = current.current;
    if (!record?.recorder || record.recorder.state !== "recording") return;
    clearTimeout(record.timer);
    record.recorder.stop();
    stopMediaTracks(record.stream ?? null);
    record.stream = undefined;
  }

  async function verifyPermission() {
    const [settings] = await Promise.all([getPersonaSettings(), mediaPermission("voice_input")]);
    if (settings.voice_mode === "off") throw new Error("Voice input is turned off.");
  }

  async function start() {
    if (!mime || current.current) return;
    const record: Recording = { abort: new AbortController(), chunks: [], bytes: 0, ready: false };
    current.current = record;
    setPhase("requesting");
    try {
      await verifyPermission();
      if (current.current !== record) return;
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (current.current !== record) {
        stopMediaTracks(stream);
        return;
      }
      record.stream = stream;
      const recorder = new MediaRecorder(stream, { mimeType: mime, audioBitsPerSecond: 64_000 });
      record.recorder = recorder;
      for (const track of stream.getAudioTracks()) {
        track.onended = () => fail(record, "Microphone access ended. Recording discarded.");
      }
      recorder.ondataavailable = ({ data }) => {
        if (current.current !== record || !data.size) return;
        if (data.size > MAX_BYTES - record.bytes) {
          fail(record, "Voice recording exceeded 1 MiB.");
          return;
        }
        record.bytes += data.size;
        record.chunks.push(data);
      };
      recorder.onerror = () => fail(record, "Recording failed. You can type instead.");
      recorder.onstop = () => {
        if (current.current !== record) return;
        clearTimeout(record.timer);
        stopMediaTracks(record.stream ?? null);
        record.stream = undefined;
        if (!record.bytes) {
          fail(record, "No audio was recorded.");
          return;
        }
        record.ready = true;
        setPhase("ready");
      };
      recorder.start(250);
      record.timer = setTimeout(stop, RECORDING_MS);
      setPhase("recording");
    } catch {
      fail(record, "Could not start recording. Check microphone access or use typing.");
    }
  }

  async function transcribe() {
    const record = current.current;
    if (!record?.ready || !mime) return;
    record.ready = false;
    record.timer = setTimeout(() => fail(record, "Transcription timed out. Record again or use typing."), TRANSCRIPTION_MS);
    setPhase("transcribing");
    try {
      await verifyPermission();
      if (current.current !== record) return;
      const audio = new Blob(record.chunks, { type: record.recorder?.mimeType || mime });
      record.chunks.length = 0;
      const { text } = await transcribeVoiceDraft(audio, record.abort.signal);
      if (current.current !== record) return;
      cancel();
      if (text.trim()) onDraft(text);
      else onError("No speech was recognised. You can type instead.");
    } catch {
      fail(record, "Transcription stopped. Record again or use typing.");
    }
  }

  return { supported: !!mime, phase, start, stop, cancel, transcribe };
}
