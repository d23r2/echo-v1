import { listPermissions, type PermissionLevel } from "../api/client";

export async function mediaPermission(key: "voice_input" | "voice_output" | "camera_input"): Promise<PermissionLevel> {
  const permissions = await listPermissions(); // existing authenticated boundary
  const level = permissions.find((p) => p.permission_key === key)?.level;
  if (level !== "allowed" && level !== "ask_first") throw new Error("Media access is disabled in Echo permissions.");
  return level;
}

// SpeechRecognition is not in TypeScript's DOM declarations on every browser.
export interface LocalRecognizer {
  processLocally: boolean;
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  onresult: ((event: any) => void) | null;
  onerror: ((event: any) => void) | null;
  onend: (() => void) | null;
  onaudiostart?: (() => void) | null;
  onaudioend?: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
}
export interface LocalRecognizerConstructor {
  new(): LocalRecognizer;
  available?: (options: { langs: string[]; processLocally: boolean }) => Promise<string>;
}

export function recognitionConstructor(): LocalRecognizerConstructor | undefined {
  const scope = window as unknown as { SpeechRecognition?: LocalRecognizerConstructor; webkitSpeechRecognition?: LocalRecognizerConstructor };
  return scope.SpeechRecognition ?? scope.webkitSpeechRecognition;
}

export async function prepareLocalRecognition(ctor: LocalRecognizerConstructor | undefined, lang: string): Promise<LocalRecognizer> {
  if (!ctor?.available) throw new Error("On-device voice input is not supported here. You can type instead.");
  const recognition = new ctor();
  // Assigning an unknown JS property would NOT constrain an older cloud engine.
  if (!("processLocally" in recognition)) throw new Error("This browser cannot guarantee on-device recognition.");
  recognition.processLocally = true;
  if (recognition.processLocally !== true) throw new Error("On-device recognition could not be required.");
  const status = await ctor.available({ langs: [lang], processLocally: true });
  if (status !== "available") throw new Error("An on-device speech language pack is not available. Nothing was downloaded; you can type instead.");
  recognition.processLocally = true;
  if (recognition.processLocally !== true) throw new Error("On-device recognition could not be required.");
  recognition.lang = lang;
  return recognition; // explicit UI action owns start(); never install()/remote fallback
}

export function selectLocalVoice(voices: SpeechSynthesisVoice[]): SpeechSynthesisVoice | null {
  const local = voices.filter((v) => v.localService === true);
  return local.find((v) => v.lang.startsWith("en") && v.default)
    ?? local.find((v) => v.lang.startsWith("en")) ?? local[0] ?? null;
}

export function stopMediaTracks(stream: MediaStream | null): void {
  stream?.getTracks().forEach((track) => track.stop());
}
