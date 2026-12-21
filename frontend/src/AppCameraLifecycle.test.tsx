import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import App from "./App";
import * as api from "./api/client";

const context = vi.hoisted(() => ({ conversationId: "synthetic-conversation", selectConversation: vi.fn(), refreshConversations: vi.fn(), startNewConversation: vi.fn() }));
vi.mock("./state/conversationsContext", () => ({ useConversations: () => context }));
vi.mock("./state/roleContext", () => ({ useRole: () => ({ provider: "ollama" }) }));
vi.mock("./components/chat/ConversationList", () => ({ default: () => null }));
vi.mock("./components/chat/UsageStatus", () => ({ default: () => null }));
vi.mock("./components/chat/ModelPicker", () => ({ default: () => null }));
vi.mock("./components/chat/MessageBubble", () => ({ default: () => null }));
vi.mock("./api/client", () => ({
  getConversation: vi.fn(async () => ({ messages: [] })),
  getFeatureAvailability: vi.fn(async () => ({ vision: { available: false }, image_generation: false, image_generation_detail: { reason: "disabled" } })),
  getInterfaceSettings: vi.fn(async () => ({ show_usage_in_topbar: false, show_model_selector: false })),
  getLocalIntelligenceSettings: vi.fn(async () => ({ local_intelligence_engine_enabled: true })),
  getPersonaSettings: vi.fn(async () => ({ voice_mode: "push_to_talk", tts_enabled: true })),
  getWelcomeGreeting: vi.fn(async () => null), listGoals: vi.fn(async () => []),
  listActions: vi.fn(async () => []), listActionRuns: vi.fn(async () => []),
  getOwnerStop: vi.fn(async () => ({ stopped: false })), stopOwnerRuns: vi.fn(),
  listPermissions: vi.fn(async () => ["voice_input", "voice_output", "camera_input"].map((permission_key) => ({ permission_key, level: "allowed" }))),
  sendChatMessage: vi.fn(async () => ({ content: "Synthetic reply", conversation_id: "synthetic-conversation", provider_used: "ollama" })),
  sendChatMessageWithFiles: vi.fn(), streamChatMessage: vi.fn(), generateImage: vi.fn(), summarizeConversation: vi.fn(),
}));


// Keep real App, Sidebar, ChatView and LocalCamera; stub unrelated destinations/data only.
vi.mock("./components/AmendmentsView", () => ({ default: () => null }));
vi.mock("./components/atlas/AtlasView", () => ({ default: () => null }));
vi.mock("./components/cognitive/CognitiveCoreView", () => ({ default: () => null }));
vi.mock("./components/constitution/ConstitutionView", () => ({ default: () => null }));
vi.mock("./components/evaluations/EvaluationLabView", () => ({ default: () => null }));
vi.mock("./components/intelligence/IntelligenceCenterView", () => ({ default: () => null }));
vi.mock("./components/knowledge/KnowledgeVaultView", () => ({ default: () => null }));
vi.mock("./components/library/LibraryView", () => ({ default: () => null }));
vi.mock("./components/memory-center/MemoryCenterView", () => ({ default: () => null }));
vi.mock("./components/permissions/PermissionCenterView", () => ({ default: () => null }));
vi.mock("./components/personality/PersonalityView", () => ({ default: () => null }));
vi.mock("./components/projects/ProjectsView", () => ({ default: () => null }));
vi.mock("./components/releases/ReleaseManagerView", () => ({ default: () => null }));
vi.mock("./components/schedule/ScheduleView", () => ({ default: () => null }));
vi.mock("./components/SelfImprovementView", () => ({ default: () => null }));
vi.mock("./components/self-modification/SelfModificationView", () => ({ default: () => null }));
vi.mock("./components/settings/SettingsView", () => ({ default: () => null }));
vi.mock("./components/supervised-maintenance/SupervisedMaintenanceView", () => ({ default: () => null }));
vi.mock("./components/tasks/TasksView", () => ({ default: () => null }));
vi.mock("./components/tools/ToolCenterView", () => ({ default: () => null }));
vi.mock("./components/MobileDrawer", () => ({ default: () => null }));
vi.mock("./components/RoleSwitcher", () => ({ default: () => null }));
vi.mock("./components/mission-control/MissionControlView", () => ({ default: () => <h1>Mission Control fixture</h1> }));

type Receipt = { event: string; at: number };
let receipts: Receipt[];
let track: { kind: string; readyState: string; onended: null; stop: ReturnType<typeof vi.fn> };
let stream: MediaStream;
const getUserMedia = vi.fn<(_constraints: MediaStreamConstraints) => Promise<MediaStream>>();
const record = (event: string) => receipts.push({ event, at: performance.now() });

beforeEach(() => {
  vi.useFakeTimers(); vi.setSystemTime(new Date("2026-12-11T00:00:00Z"));
  vi.clearAllMocks(); receipts = [];
  track = { kind: "video", readyState: "live", onended: null, stop: vi.fn(() => { track.readyState = "ended"; record("track-stop"); }) };
  stream = { getTracks: () => [track], getVideoTracks: () => [track], getAudioTracks: () => [] } as unknown as MediaStream;
  getUserMedia.mockImplementation(async () => { record("synthetic-grant"); return stream; });
  Object.defineProperty(window, "isSecureContext", { configurable: true, value: true });
  Object.defineProperty(document, "visibilityState", { configurable: true, value: "visible" });
  Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: { getUserMedia } });
  Object.defineProperty(window, "speechSynthesis", { configurable: true, value: { cancel: vi.fn(), getVoices: () => [], onvoiceschanged: null } });
  vi.stubGlobal("fetch", vi.fn(() => { throw new Error("Unexpected network in synthetic camera test"); }));
  HTMLMediaElement.prototype.play = vi.fn(async () => {});
  Element.prototype.scrollIntoView = vi.fn();
  URL.createObjectURL = vi.fn(() => { record("url-create"); return "blob:synthetic-camera-navigation"; });
  URL.revokeObjectURL = vi.fn(() => record("url-revoke"));
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({ drawImage: vi.fn() } as any);
  vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation((callback) => callback(new Blob(["synthetic JPEG"], { type: "image/jpeg" })));
});
afterEach(() => { vi.useRealTimers(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

async function openCamera() {
  render(<App />);
  await act(async () => fireEvent.click(screen.getByRole("button", { name: /New chat/ })));
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "More actions" })));
  await act(async () => fireEvent.click(screen.getByRole("menuitem", { name: /Local camera/ })));
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Start local camera" })));
}
async function navigate() {
  record("navigation-intent");
  await act(async () => fireEvent.click(screen.getByRole("button", { name: /Mission Control/ })));
  expect(screen.getByRole("heading", { name: "Mission Control fixture" })).toBeInTheDocument();
  expect(screen.queryByRole("region", { name: "Local camera" })).not.toBeInTheDocument();
  record("destination-rendered");
  expect(vi.getTimerCount()).toBe(0);
}
function assertNoTransmission() {
  expect(api.sendChatMessageWithFiles).not.toHaveBeenCalled();
  expect(api.sendChatMessage).not.toHaveBeenCalled();
  expect(api.streamChatMessage).not.toHaveBeenCalled();
  expect(fetch).not.toHaveBeenCalled();
}
function trace(name: string) { console.info(JSON.stringify({ scenario: name, sourceClockMs: performance.now(), receipts })); }

it("saves only by explicit click and reuses the request ID after a failed response", async () => {
  const save = vi.mocked(api.sendChatMessageWithFiles);
  save.mockRejectedValueOnce(new Error("Synthetic response interruption"));
  render(<App />);
  await act(async () => fireEvent.click(screen.getByRole("button", { name: /New chat/ })));
  const file = new File(["synthetic JPEG"], "synthetic.jpg", { type: "image/jpeg" });
  await act(async () => fireEvent.change(document.querySelector('input[type="file"]')!, { target: { files: [file] } }));
  const button = screen.getByRole("button", { name: "Save only" });
  const analysis = screen.getByRole("checkbox", { name: /Analyse media locally/ });
  fireEvent.click(analysis);
  expect(button).toBeDisabled();
  fireEvent.click(analysis);
  expect(save).not.toHaveBeenCalled();
  await act(async () => fireEvent.click(button));
  const first = save.mock.calls[0];
  expect(first.slice(0, 5)).toEqual(["", "ollama", [file], "synthetic-conversation", false]);
  expect(first[5]).toMatch(/^[\da-f-]{36}$/);
  expect(save).toHaveBeenCalledOnce();
  save.mockRejectedValueOnce(new Error("Synthetic retry interruption"));
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Save only" })));
  expect(save.mock.calls).toEqual([first, first]);
  expect(api.sendChatMessage).not.toHaveBeenCalled();
  expect(api.streamChatMessage).not.toHaveBeenCalled();
  expect(getUserMedia).not.toHaveBeenCalled();
});

async function capture() {
  const video = document.querySelector("video")!;
  Object.defineProperty(video, "videoWidth", { configurable: true, value: 1280 });
  Object.defineProperty(video, "videoHeight", { configurable: true, value: 720 });
  fireEvent.loadedMetadata(video);
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Capture frame" })));
}

it("opens the existing owner controls and releases camera without issuing a stop request", async () => {
  await openCamera();
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Emergency controls" })));
  expect(screen.getByRole("region", { name: "Owner emergency stop" })).toBeVisible();
  expect(screen.getByRole("button", { name: "Stop tools and orchestration" })).toBeEnabled();
  expect(api.stopOwnerRuns).not.toHaveBeenCalled();
  expect(track.stop).toHaveBeenCalledOnce();
  expect(track.readyState).toBe("ended");
  assertNoTransmission();
});

it("disconnect releases active camera immediately and reconnect does not reopen it", async () => {
  await openCamera();
  const video = document.querySelector("video")!;
  await act(async () => { window.dispatchEvent(new Event("offline")); });
  expect(track.stop).toHaveBeenCalledOnce();
  expect(video.srcObject).toBeNull();
  expect(screen.queryByRole("region", { name: "Local camera" })).not.toBeInTheDocument();
  await act(async () => { window.dispatchEvent(new Event("online")); });
  expect(getUserMedia).toHaveBeenCalledOnce();
  expect(track.stop).toHaveBeenCalledOnce();
  expect(api.stopOwnerRuns).not.toHaveBeenCalled();
  assertNoTransmission();
});

it("actual sidebar navigation releases a live synthetic track at navigation time, before any timeout", async () => {
  await openCamera(); expect(track.readyState).toBe("live"); expect(track.stop).not.toHaveBeenCalled();
  const video = document.querySelector("video")!;
  expect(video.srcObject).toBe(stream);
  expect(getUserMedia).toHaveBeenCalledWith(expect.objectContaining({ audio: false }));
  await act(async () => vi.advanceTimersByTime(1000));
  await navigate();
  expect(track.stop).toHaveBeenCalledOnce(); expect(track.readyState).toBe("ended");
  expect(video.srcObject).toBeNull(); expect(vi.getTimerCount()).toBe(0);
  expect(receipts.find(r => r.event === "track-stop")?.at).toBe(receipts.find(r => r.event === "navigation-intent")?.at);
  expect(performance.now()).toBe(1000);
  await act(async () => vi.advanceTimersByTime(60000));
  expect(track.stop).toHaveBeenCalledOnce(); assertNoTransmission(); trace("active-navigation");
});

it("stops a late synthetic grant after actual navigation without attaching it", async () => {
  let grant!: (value: MediaStream) => void;
  getUserMedia.mockImplementationOnce(() => new Promise(resolve => { grant = resolve; }));
  await openCamera(); expect(getUserMedia).toHaveBeenCalledOnce();
  await act(async () => vi.advanceTimersByTime(1000)); await navigate();
  expect(track.stop).not.toHaveBeenCalled();
  await act(async () => { vi.advanceTimersByTime(1000); record("late-grant"); grant(stream); });
  expect(track.stop).toHaveBeenCalledOnce(); expect(track.readyState).toBe("ended");
  expect(receipts.find(r => r.event === "track-stop")?.at).toBe(2000);
  expect(URL.createObjectURL).not.toHaveBeenCalled(); assertNoTransmission(); trace("late-grant-navigation");
});

it("ignores a frame completed after navigation and releases its stream", async () => {
  let finish!: BlobCallback;
  vi.mocked(HTMLCanvasElement.prototype.toBlob).mockImplementationOnce(callback => { finish = callback; });
  await openCamera(); await capture(); expect(finish).toBeTypeOf("function");
  await act(async () => vi.advanceTimersByTime(1000)); await navigate();
  await act(async () => { vi.advanceTimersByTime(1000); finish(new Blob(["synthetic"], { type: "image/jpeg" })); });
  expect(track.stop).toHaveBeenCalledOnce(); expect(URL.createObjectURL).not.toHaveBeenCalled();
  assertNoTransmission(); trace("late-frame-navigation");
});

it("revokes a captured preview during navigation without upload", async () => {
  await openCamera(); await capture(); expect(track.readyState).toBe("ended");
  expect(screen.getByAltText("Local captured frame, not uploaded")).toBeInTheDocument();
  await act(async () => vi.advanceTimersByTime(1000)); await navigate();
  expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:synthetic-camera-navigation");
  expect(screen.queryByAltText("Local captured frame, not uploaded")).not.toBeInTheDocument();
  expect(receipts.find(r => r.event === "url-revoke")?.at).toBe(1000);
  assertNoTransmission(); trace("preview-navigation");
});

it("discards an attached synthetic camera draft when leaving ChatView", async () => {
  await openCamera(); await capture();
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Attach this frame" })));
  expect(screen.getByText("camera-frame.jpg")).toBeInTheDocument();
  await act(async () => vi.advanceTimersByTime(1000)); await navigate();
  expect(screen.queryByText("camera-frame.jpg")).not.toBeInTheDocument();
  expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:synthetic-camera-navigation");
  assertNoTransmission(); trace("attached-draft-navigation");
});
