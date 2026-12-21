import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import ChatView, { type DisplayMessage } from "./ChatView";
import * as api from "../../api/client";

const context = vi.hoisted(() => ({ conversationId: "synthetic-conversation", selectConversation: vi.fn(), refreshConversations: vi.fn() }));
vi.mock("../../state/conversationsContext", () => ({ useConversations: () => context }));
vi.mock("../../state/roleContext", () => ({ useRole: () => ({ provider: "ollama" }) }));
vi.mock("./ConversationList", () => ({ default: () => null }));
vi.mock("./UsageStatus", () => ({ default: () => null }));
vi.mock("./ModelPicker", () => ({ default: () => null }));
vi.mock("./MessageBubble", () => ({
  default: ({ message }: { message: DisplayMessage }) => message.streamIncomplete
    ? <span data-testid="incomplete-fixture">{message.content}</span> : null,
}));
vi.mock("../../api/client", () => ({
  getConversation: vi.fn(async () => ({ messages: [] })),
  getFeatureAvailability: vi.fn(async () => ({ vision: { available: false }, image_generation: false, image_generation_detail: { reason: "disabled" } })),
  getInterfaceSettings: vi.fn(async () => ({ show_usage_in_topbar: false, show_model_selector: false })),
  getLocalIntelligenceSettings: vi.fn(async () => ({ local_intelligence_engine_enabled: true })),
  getPersonaSettings: vi.fn(async () => ({ voice_mode: "push_to_talk", tts_enabled: true })),
  getWelcomeGreeting: vi.fn(async () => null), listGoals: vi.fn(async () => []),
  listPermissions: vi.fn(async () => ["voice_input", "voice_output", "camera_input"].map((permission_key) => ({ permission_key, level: "allowed" }))),
  sendChatMessage: vi.fn(async () => ({ content: "Synthetic reply", conversation_id: "synthetic-conversation", provider_used: "ollama" })),
  transcribeVoiceDraft: vi.fn(),
  sendChatMessageWithFiles: vi.fn(), streamChatMessage: vi.fn(), generateImage: vi.fn(), summarizeConversation: vi.fn(),
}));

const recognizers: Recognition[] = [];
class Recognition {
  static available = vi.fn(async () => "available");
  processLocally = false; lang = ""; interimResults = false; continuous = false;
  onresult: any = null; onerror: any = null; onend: any = null;
  onaudiostart: (() => void) | null = null;
  onaudioend: (() => void) | null = null;
  start = vi.fn(); stop = vi.fn(); abort = vi.fn();
  constructor() { recognizers.push(this); }
}
const localVoice = { localService: true, lang: "en-US", default: true };
const synthesis = { cancel: vi.fn(), speak: vi.fn((_utterance: any) => {}), getVoices: vi.fn(() => [localVoice]), onvoiceschanged: null };

beforeEach(() => {
  vi.clearAllMocks(); recognizers.length = 0; context.conversationId = "synthetic-conversation";
  Recognition.available.mockResolvedValue("available"); synthesis.getVoices.mockReturnValue([localVoice]);
  vi.mocked(api.listPermissions).mockResolvedValue(["voice_input", "voice_output", "camera_input"].map((permission_key) => ({ permission_key, level: "allowed" })) as any);
  Object.defineProperty(window, "isSecureContext", { configurable: true, value: true });
  Object.defineProperty(document, "visibilityState", { configurable: true, value: "visible" });
  Object.defineProperty(window, "SpeechRecognition", { configurable: true, value: Recognition });
  Object.defineProperty(window, "speechSynthesis", { configurable: true, value: synthesis });
  vi.stubGlobal("SpeechSynthesisUtterance", class { constructor(public text: string) {} });
  Element.prototype.scrollIntoView = vi.fn();
});
const mediaDevicesDescriptor = Object.getOwnPropertyDescriptor(navigator, "mediaDevices");
afterEach(() => {
  vi.unstubAllGlobals();
  if (mediaDevicesDescriptor) Object.defineProperty(navigator, "mediaDevices", mediaDevicesDescriptor);
  else Reflect.deleteProperty(navigator, "mediaDevices");
});

async function microphone() {
  fireEvent.click(screen.getByRole("button", { name: "More actions" }));
  fireEvent.click(screen.getByRole("menuitem", { name: /voice input/i }));
}

it("only starts forced-local recognition after permissions; transcript stays an editable draft", async () => {
  render(<ChatView />); await microphone();
  await waitFor(() => expect(recognizers[0]?.start).toHaveBeenCalledOnce());
  expect(recognizers[0].processLocally).toBe(true);
  act(() => recognizers[0].onresult({ resultIndex: 0, results: [Object.assign([{ transcript: "Synthetic private draft" }], { isFinal: true })] }));
  expect(screen.getByPlaceholderText("Message Echo…")).toHaveValue("Synthetic private draft");
  expect(api.sendChatMessage).not.toHaveBeenCalled(); expect(api.streamChatMessage).not.toHaveBeenCalled();
});

it("reports microphone setup, observed capture, and failure without reviving a stopped session", async () => {
  render(<ChatView />);
  await microphone();
  await waitFor(() => expect(recognizers[0]?.start).toHaveBeenCalledOnce());
  const recognition = recognizers[0];
  expect(screen.getByRole("status")).toHaveTextContent("Echo is preparing voice input…");
  act(() => recognition.onaudiostart?.());
  expect(screen.getByRole("status")).toHaveTextContent("Echo is listening…");
  act(() => recognition.onaudioend?.());
  expect(screen.getByRole("status")).toHaveTextContent("Echo is finishing voice input…");
  act(() => recognition.onerror());
  expect(screen.getByRole("status")).toHaveTextContent("Echo needs attention");
  expect(screen.getByText(/Check microphone access or use typing/)).toBeVisible();
  act(() => recognition.onaudiostart?.());
  expect(screen.getByRole("status")).toHaveTextContent("Echo needs attention");
  expect(screen.getByRole("textbox", { name: "Message Echo" })).toBeEnabled();
});

it("cancels pending recognition when chat unmounts and ignores late result callbacks", async () => {
  let resolve!: (v: string) => void;
  Recognition.available.mockImplementationOnce(() => new Promise((r) => { resolve = r; }));
  const view = render(<ChatView />); await microphone();
  await waitFor(() => expect(Recognition.available).toHaveBeenCalled());
  view.unmount(); await act(async () => resolve("available"));
  expect(recognizers[0].start).not.toHaveBeenCalled(); expect(recognizers[0].abort).toHaveBeenCalled();
});

it("stops active input on auth loss/background and cannot insert a stale transcript", async () => {
  render(<ChatView />); await microphone();
  await waitFor(() => expect(recognizers[0]?.start).toHaveBeenCalled());
  act(() => window.dispatchEvent(new Event("echo-auth-expired")));
  expect(recognizers[0].abort).toHaveBeenCalled();
  act(() => recognizers[0].onresult({ resultIndex: 0, results: [Object.assign([{ transcript: "stale" }], { isFinal: true })] }));
  expect(screen.getByPlaceholderText("Message Echo…")).toHaveValue("");
});

it("ends the local stream on disconnect and ignores late success after reconnect", async () => {
  vi.mocked(api.getLocalIntelligenceSettings).mockResolvedValueOnce({ local_intelligence_engine_enabled: false } as Awaited<ReturnType<typeof api.getLocalIntelligenceSettings>>);
  let callbacks!: Parameters<typeof api.streamChatMessage>[3];
  let signal: AbortSignal | undefined;
  vi.mocked(api.streamChatMessage).mockImplementationOnce(async (_text, _provider, _id, events, controllerSignal) => {
    callbacks = events;
    signal = controllerSignal;
    events.onToken?.("Partial reply");
  });
  await act(async () => { render(<ChatView />); });
  fireEvent.change(screen.getByRole("textbox", { name: "Message Echo" }), { target: { value: "Synthetic request" } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  await screen.findByRole("button", { name: /^Stop$/ });
  act(() => window.dispatchEvent(new Event("offline")));
  expect(signal?.aborted).toBe(true);
  expect(screen.getByTestId("incomplete-fixture")).toHaveTextContent("Partial reply");
  expect(screen.getByRole("alert")).toHaveTextContent("Network interrupted");
  fireEvent.change(screen.getByRole("textbox", { name: "Message Echo" }), { target: { value: "Unsent draft" } });
  act(() => {
    window.dispatchEvent(new Event("online"));
    callbacks.onToken?.(" late");
    callbacks.onDone?.({ conversation_id: "late-reply", content: "Late completion" } as api.StreamDoneEvent);
  });
  expect(screen.getByTestId("incomplete-fixture")).toHaveTextContent(/^Partial reply$/);
  expect(screen.getByRole("textbox", { name: "Message Echo" })).toHaveValue("Unsent draft");
  expect(context.selectConversation).not.toHaveBeenCalled();
  expect(synthesis.speak).not.toHaveBeenCalled();
  expect(api.streamChatMessage).toHaveBeenCalledOnce();
  expect(api.sendChatMessage).not.toHaveBeenCalled();
});

it("disabled permission never starts capture", async () => {
  vi.mocked(api.listPermissions).mockResolvedValue([]);
  render(<ChatView />); await microphone();
  await screen.findByText(/Media access is disabled/);
  expect(recognizers).toHaveLength(0);
});

it("uses an explicit local synthesis voice; no remote default is allowed", async () => {
  render(<ChatView />); await waitFor(() => expect(api.getPersonaSettings).toHaveBeenCalled());
  fireEvent.change(screen.getByPlaceholderText("Message Echo…"), { target: { value: "Synthetic input" } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  await waitFor(() => expect(synthesis.speak).toHaveBeenCalledOnce());
  const utterance = synthesis.speak.mock.calls[0][0];
  expect(utterance.voice).toBe(localVoice);
  expect(screen.queryByText("Echo is speaking…")).not.toBeInTheDocument();
  act(() => utterance.onstart());
  expect(screen.getByRole("status")).toHaveTextContent("Echo is speaking…");
  act(() => utterance.onend());
  expect(screen.getByRole("status")).toHaveTextContent(/^Echo$/);
});

it("does not speak when only remote voices are present", async () => {
  synthesis.getVoices.mockReturnValue([{ ...localVoice, localService: false }]);
  render(<ChatView />); await waitFor(() => expect(api.getPersonaSettings).toHaveBeenCalled());
  fireEvent.change(screen.getByPlaceholderText("Message Echo…"), { target: { value: "Synthetic input" } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  await screen.findByText(/No on-device voice is available/);
  expect(synthesis.speak).not.toHaveBeenCalled();
});

it("explicit off cancels queued playback even before a delayed onstart", async () => {
  render(<ChatView />); await waitFor(() => expect(api.getPersonaSettings).toHaveBeenCalled());
  fireEvent.change(screen.getByPlaceholderText("Message Echo…"), { target: { value: "Synthetic input" } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  await waitFor(() => expect(synthesis.speak).toHaveBeenCalledOnce());
  const queued = synthesis.speak.mock.calls[0][0];
  const before = synthesis.cancel.mock.calls.length;
  fireEvent.click(screen.getByTitle("Voice replies: on (click to turn off)"));
  expect(synthesis.cancel).toHaveBeenCalledTimes(before + 1);
  act(() => queued.onstart());
  expect(screen.getByTitle("Voice replies: off (click to turn on)")).toBeInTheDocument();
  expect(synthesis.speak).toHaveBeenCalledTimes(1);
});

it("navigation discards unsent private attachments instead of carrying them to another chat", async () => {
  const view = render(<ChatView />);
  const file = new File(["synthetic private media"], "private-frame.jpg", { type: "image/jpeg" });
  fireEvent.change(document.querySelector('input[type="file"]')!, { target: { files: [file] } });
  expect(screen.getByText("private-frame.jpg")).toBeInTheDocument();
  context.conversationId = "another-synthetic-conversation";
  view.rerender(<ChatView />);
  expect(screen.queryByText("private-frame.jpg")).not.toBeInTheDocument();
  expect(api.sendChatMessageWithFiles).not.toHaveBeenCalled();
});

it("local file transcription requires explicit per-send confirmation", async () => {
  render(<ChatView />);
  fireEvent.change(document.querySelector('input[type="file"]')!, { target: { files: [new File(["synthetic"], "sample.wav", { type: "audio/wav" })] } });
  const choice = screen.getByLabelText(/Analyse media locally on Send/);
  expect(choice).not.toBeChecked();
  fireEvent.click(choice);
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  await waitFor(() => expect(api.sendChatMessageWithFiles).toHaveBeenCalled());
  expect(vi.mocked(api.sendChatMessageWithFiles).mock.calls[0][4]).toBe(true);
});

it("unavailable selected vision explains the explicit storage-only fallback", async () => {
  render(<ChatView />);
  await waitFor(() => expect(api.getFeatureAvailability).toHaveBeenCalled());
  fireEvent.change(document.querySelector('input[type="file"]')!, { target: { files: [new File(["synthetic"], "sample.png", { type: "image/png" })] } });
  const choice = screen.getByLabelText(/Analyse media locally on Send/);
  fireEvent.click(choice);
  expect(screen.getByText(/Local vision is unavailable. Uncheck local media analysis/)).toBeInTheDocument();
  expect(api.sendChatMessageWithFiles).not.toHaveBeenCalled();
  fireEvent.click(choice);
  expect(screen.getByText(/Image will be stored without analysis unless/)).toBeInTheDocument();
  expect(screen.queryByText(/Local vision is unavailable. Uncheck/)).not.toBeInTheDocument();
});


function laptopRecorder() {
  vi.mocked(api.getFeatureAvailability).mockResolvedValueOnce({
    local_voice_draft: true, vision: { available: false },
    image_generation: false, image_generation_detail: { reason: "disabled" },
  } as api.FeatureAvailability);
  const track = { stop: vi.fn(), onended: null };
  const stream = { getTracks: () => [track], getAudioTracks: () => [track] };
  const getUserMedia = vi.fn(async () => stream);
  Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: { getUserMedia } });
  const instances: Recorder[] = [];
  class Recorder {
    static isTypeSupported = (type: string) => type === "audio/mp4";
    state = "inactive";
    mimeType = "audio/mp4;codecs=mp4a.40.2";
    ondataavailable: ((event: { data: Blob }) => void) | null = null;
    onstop: (() => void) | null = null;
    onerror: (() => void) | null = null;
    constructor() { instances.push(this); }
    start() { this.state = "recording"; }
    stop() {
      this.state = "inactive";
      this.ondataavailable?.({ data: new Blob(["synthetic AAC fixture"], { type: this.mimeType }) });
      this.onstop?.();
    }
  }
  vi.stubGlobal("MediaRecorder", Recorder);
  return { getUserMedia, stream, track, instances };
}

async function startLaptopDraft() {
  fireEvent.click(screen.getByRole("button", { name: "More actions" }));
  fireEvent.click(await screen.findByRole("menuitem", { name: "Record voice draft" }));
}

it("uploads a laptop voice draft only after confirmation and adds editable text without sending", async () => {
  const { track } = laptopRecorder();
  vi.mocked(api.transcribeVoiceDraft).mockResolvedValueOnce({ text: "synthetic transcript" });
  render(<ChatView />);
  const composer = screen.getByRole("textbox", { name: "Message Echo" });
  fireEvent.change(composer, { target: { value: "Existing draft" } });
  await startLaptopDraft();
  fireEvent.click(await screen.findByRole("button", { name: "Stop recording" }));
  expect(track.stop).toHaveBeenCalled();
  expect(api.transcribeVoiceDraft).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Transcribe on my laptop" }));
  await waitFor(() => expect(composer).toHaveValue("Existing draft synthetic transcript"));
  const [audio] = vi.mocked(api.transcribeVoiceDraft).mock.calls[0];
  expect(audio.type).toMatch(/^audio\/mp4/);
  expect(audio.size).toBeGreaterThan(0);
  fireEvent.change(composer, { target: { value: "Edited draft" } });
  expect(composer).toHaveValue("Edited draft");
  expect(api.sendChatMessageWithFiles).not.toHaveBeenCalled();
  expect(api.sendChatMessage).not.toHaveBeenCalled();
  expect(api.streamChatMessage).not.toHaveBeenCalled();
});

it("denies the OS microphone request when Echo voice permission is disabled", async () => {
  const { getUserMedia } = laptopRecorder();
  vi.mocked(api.listPermissions).mockResolvedValueOnce([]);
  render(<ChatView />);
  await startLaptopDraft();
  expect(await screen.findByText(/Could not start recording/)).toBeVisible();
  expect(getUserMedia).not.toHaveBeenCalled();
  expect(api.transcribeVoiceDraft).not.toHaveBeenCalled();
});

it("stops a late microphone grant after cancelling Setup", async () => {
  const { track, stream, getUserMedia, instances } = laptopRecorder();
  let resolvePermission!: (value: typeof stream) => void;
  getUserMedia.mockImplementationOnce(() => new Promise((resolve) => { resolvePermission = resolve; }));
  render(<ChatView />);
  await startLaptopDraft();
  await waitFor(() => expect(getUserMedia).toHaveBeenCalledOnce());
  fireEvent.click(screen.getByRole("button", { name: "Cancel voice draft" }));
  await act(async () => resolvePermission(stream));
  expect(track.stop).toHaveBeenCalledOnce();
  expect(instances).toHaveLength(0);
  expect(api.transcribeVoiceDraft).not.toHaveBeenCalled();
});

it("aborts an in-flight draft on disconnect and never replays it on reconnect", async () => {
  laptopRecorder();
  let finish!: (result: { text: string }) => void;
  vi.mocked(api.transcribeVoiceDraft).mockImplementationOnce(() => new Promise((resolve) => { finish = resolve; }));
  render(<ChatView />);
  await startLaptopDraft();
  fireEvent.click(await screen.findByRole("button", { name: "Stop recording" }));
  fireEvent.click(screen.getByRole("button", { name: "Transcribe on my laptop" }));
  await waitFor(() => expect(api.transcribeVoiceDraft).toHaveBeenCalledOnce());
  act(() => window.dispatchEvent(new Event("offline")));
  expect(vi.mocked(api.transcribeVoiceDraft).mock.calls[0][1].aborted).toBe(true);
  act(() => window.dispatchEvent(new Event("online")));
  await act(async () => finish({ text: "discarded late transcript" }));
  expect(screen.getByRole("textbox", { name: "Message Echo" })).toHaveValue("");
  expect(api.transcribeVoiceDraft).toHaveBeenCalledOnce();
  expect(api.sendChatMessage).not.toHaveBeenCalled();
});
