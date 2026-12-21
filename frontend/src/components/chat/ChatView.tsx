import { useEffect, useRef, useState } from "react";
import {
  AttachmentAnalysisStatus,
  FeatureAvailability,
  GoalOut,
  MemoryUpdate,
  MessageOut,
  StreamDoneEvent,
  WelcomeResponse,
  generateImage,
  getConversation,
  getFeatureAvailability,
  ConversationSummaryOut,
  getInterfaceSettings,
  getLocalIntelligenceSettings,
  listGoals,
  getPersonaSettings,
  getWelcomeGreeting,
  summarizeConversation,
  sendChatMessage,
  sendChatMessageWithFiles,
  streamChatMessage,
} from "../../api/client";
import { mediaPermission, prepareLocalRecognition, recognitionConstructor, selectLocalVoice } from "../../lib/localMedia";
import { useVoiceDraft } from "../../lib/useVoiceDraft";
import { useApi } from "../../api/useApi";
import { useConversations } from "../../state/conversationsContext";
import { useRole } from "../../state/roleContext";
import ChatActionMenu from "./ChatActionMenu";
import LocalCamera from "./LocalCamera";
import ConversationList from "./ConversationList";
import EchoPresence, { PresenceState } from "./EchoPresence";
import MessageBubble from "./MessageBubble";
import ModelPicker from "./ModelPicker";
import UsageStatus from "./UsageStatus";

export interface DisplayMessage extends MessageOut {
  memory_update?: MemoryUpdate | null;
  // True only while this specific reply is still receiving tokens from
  // POST /api/chat/stream — lets MessageBubble show a live typing indicator
  // and lets a cancel wipe just this one message's in-progress state.
  streaming?: boolean;
  streamIncomplete?: boolean;
}

// Module-level (not component state): persists across ChatView remounts caused by
// switching nav sections and back, but naturally resets on an actual page reload —
// which is exactly the "once per app load" semantics this needs.
let welcomeFetchedThisLoad = false;

const MAX_ATTACHMENT_BYTES = 15 * 1024 * 1024;

// Mirrors backend/app/attachments.py's classify() — purely cosmetic for the
// optimistic chip shown before the server round-trip confirms the real value.
function guessUnderstood(file: File): boolean {
  const mime = file.type;
  if (
    mime.startsWith("image/") ||
    mime.startsWith("audio/") ||
    mime.startsWith("video/") ||
    mime.startsWith("text/") ||
    mime === "application/pdf"
  ) {
    return true;
  }
  const codeExts = [
    ".py", ".js", ".ts", ".tsx", ".jsx", ".json", ".md", ".txt", ".csv", ".yaml", ".yml",
    ".html", ".css", ".sh", ".java", ".c", ".cpp", ".h", ".go", ".rs", ".rb", ".php", ".sql",
  ];
  const name = file.name.toLowerCase();
  return codeExts.some((ext) => name.endsWith(ext));
}

// Best-effort cosmetic guess for the optimistic chip only — the server's real
// analysis_status (set once it knows which provider actually handled the turn)
// is what gets shown for every message that came back from the backend.
function guessAnalysisStatus(file: File, understood: boolean): AttachmentAnalysisStatus {
  if (!understood) return "unsupported";
  const mime = file.type;
  if (mime.startsWith("text/") || mime === "application/pdf") return "text_extracted";
  return "stored";
}

function fileTypeIcon(mime: string): string {
  if (mime.startsWith("image/")) return "🖼️";
  if (mime.startsWith("audio/")) return "🎵";
  if (mime.startsWith("video/")) return "🎬";
  if (mime === "application/pdf") return "📄";
  if (mime.startsWith("text/")) return "📝";
  return "📎";
}


// Most mobile browsers refuse microphone access outside a secure context
// (HTTPS or localhost) even when the SpeechRecognition constructor itself
// is present — without this check the mic control looks "supported" right
// up until the user taps it and gets a silent failure.


const VOICE_LANG = "en-US";
const SILENCE_STOP_MS = 1800;
// If speechSynthesis.speak() doesn't fire onstart within this window, mobile
// Safari-style autoplay blocking is the most likely explanation (utterance
// onerror doesn't reliably fire "not-allowed" in every browser) — show a
// manual replay control instead of silently doing nothing.
const SPEECH_START_WATCHDOG_MS = 1200;

// Strip markdown so SpeechSynthesis doesn't read out literal asterisks/backticks/
// header hashes/link syntax — only the reply's actual words should be spoken.
function stripMarkdownForSpeech(text: string): string {
  return text
    .replace(/```[\s\S]*?```/g, " code block omitted ")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/^#{1,6}\s+/gm, "")
    .replace(/\*\*([^*]+)\*\*/g, "$1")
    .replace(/\*([^*]+)\*/g, "$1")
    .replace(/__([^_]+)__/g, "$1")
    .replace(/_([^_]+)_/g, "$1")
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
    .replace(/^>\s+/gm, "")
    .replace(/^[-*+]\s+/gm, "")
    .replace(/\n{2,}/g, ". ")
    .replace(/\s+/g, " ")
    .trim();
}

export default function ChatView() {
  const SpeechRecognitionCtor = recognitionConstructor();
  const speechSynthesisSupported = "speechSynthesis" in window;
  const isSecureContext = window.isSecureContext === true;
  const { provider } = useRole();
  const { conversationId, selectConversation, refreshConversations } = useConversations();
  const [messages, setMessages] = useState<DisplayMessage[]>([]);
  const [input, setInput] = useState("");
  const [welcome, setWelcome] = useState<WelcomeResponse | null>(null);
  const [attachedFiles, setAttachedFiles] = useState<File[]>([]);
  const [analyzeMedia, setAnalyzeMedia] = useState(false);
  const [attachmentError, setAttachmentError] = useState<string | null>(null);
  const [features, setFeatures] = useState<FeatureAvailability | null>(null);
  const [localIntelligenceEnabled, setLocalIntelligenceEnabled] = useState(false);
  const [goals, setGoals] = useState<GoalOut[]>([]);
  const [goalId, setGoalId] = useState("");
  const [showUsage, setShowUsage] = useState(true);
  const [showModelSelector, setShowModelSelector] = useState(true);
  const [voiceMode, setVoiceMode] = useState<"off" | "push_to_talk" | "hands_free_placeholder">("push_to_talk");
  const [voiceCapture, setVoiceCapture] = useState<"starting" | "capturing" | "finishing" | null>(null);
  const laptopVoice = useVoiceDraft(
    (text) => setInput((draft) => [draft, text].filter(Boolean).join(" ")),
    (message) => setVoiceError(message),
  );
  const listening = voiceCapture !== null;
  const [showCamera, setShowCamera] = useState(false);
  const [voiceError, setVoiceError] = useState<string | null>(null);
  const [speakEnabled, setSpeakEnabled] = useState(false);
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [blockedSpeechText, setBlockedSpeechText] = useState<string | null>(null);
  const [isStreaming, setIsStreaming] = useState(false);
  const [streamError, setStreamError] = useState<string | null>(null);
  const [networkInterrupted, setNetworkInterrupted] = useState(() => navigator.onLine === false);
  const [summary, setSummary] = useState<ConversationSummaryOut | null>(null);
  const [summarizing, setSummarizing] = useState(false);
  const [summaryError, setSummaryError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const recognitionRef = useRef<any>(null);
  const silenceTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const speechWatchdogRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const preferredVoiceRef = useRef<SpeechSynthesisVoice | null>(null);
  const mediaEpochRef = useRef(0);
  const activeUtteranceRef = useRef<SpeechSynthesisUtterance | null>(null);
  const expectedReplyConversationRef = useRef<string | null>(null);
  const lastMediaConversationRef = useRef(conversationId);
  const mediaAliveRef = useRef(true);
  const voiceDeadlineRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const outputPermissionRef = useRef<{ level: string; checked: number } | null>(null);
  const streamAbortRef = useRef<AbortController | null>(null);
  const saveOnlyBusyRef = useRef(false);
  const saveOnlyDraftRef = useRef<{ id: string; text: string; files: File[]; conversationId: typeof conversationId } | null>(null);

  const { run: runSend, loading: sendingText, error: sendError } = useApi(sendChatMessage);
  const { run: runSendWithFiles, loading: sendingFiles, error: filesError } = useApi(sendChatMessageWithFiles);
  const { run: runLoadConversation } = useApi(getConversation);
  // Errors intentionally not surfaced anywhere — a failed welcome fetch should be
  // invisible and just leave the plain empty-state placeholder in place.
  const { run: runWelcome, loading: welcomeLoading } = useApi(getWelcomeGreeting);
  // Deliberately separate from runSend/runSendWithFiles — this hits a PAID model, so
  // its own loading/error state must never get silently merged into normal chat's.
  const { run: runGenerateImage, loading: generatingImage, error: generateImageError } =
    useApi(generateImage);

  const sending = sendingText || sendingFiles || isStreaming;
  const error = sendError || filesError || streamError;
  let presenceState: PresenceState = "idle";
  if (voiceCapture === "capturing") presenceState = "listening";
  else if (voiceCapture === "starting") presenceState = "starting-mic";
  else if (voiceCapture === "finishing") presenceState = "finishing-mic";
  else if (isSpeaking) presenceState = "speaking";
  else if (sending || welcomeLoading || generatingImage) presenceState = "thinking";
  else if (error || voiceError || attachmentError || generateImageError || blockedSpeechText || networkInterrupted) presenceState = "error";

  useEffect(() => {
    setSummary(null);
    setSummaryError(null);
  }, [conversationId]);

  useEffect(() => {
    if (!localIntelligenceEnabled) return;
    listGoals()
      .then((items) => setGoals(items.filter((g) => !["achieved", "abandoned", "superseded"].includes(g.status))))
      .catch(() => setGoals([]));
  }, [localIntelligenceEnabled]);

  useEffect(() => {
    if (!conversationId) {
      setMessages([]);
      return;
    }
    // Once the user has opened/started any conversation, the one-time welcome
    // greeting is "used up" — don't resurrect it on a later empty state (e.g.
    // after clicking "+ New conversation" mid-session).
    setWelcome(null);
    runLoadConversation(conversationId).then((detail) => {
      if (detail) setMessages(detail.messages);
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [conversationId]);

  useEffect(() => {
    if (conversationId || welcomeFetchedThisLoad) return;
    welcomeFetchedThisLoad = true;
    runWelcome().then((res) => {
      if (res) setWelcome(res);
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [conversationId]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  useEffect(() => {
    getFeatureAvailability()
      .then(setFeatures)
      .catch(() => setFeatures(null));
  }, []);

  // Interface Simplification v1 — top-bar clutter controls. Default to
  // visible (current behavior) until the settings fetch resolves.
  useEffect(() => {
    getInterfaceSettings()
      .then((s) => {
        setShowUsage(s.show_usage_in_topbar);
        setShowModelSelector(s.show_model_selector);
      })
      .catch(() => {});
  }, []);

  // Local Intelligence Engine only hooks into the non-streaming POST /api/chat —
  // when it's on, route eligible sends there instead of /api/chat/stream so the
  // engine (intent -> context -> local model -> critic -> style) is actually reachable.
  useEffect(() => {
    getLocalIntelligenceSettings()
      .then((s) => setLocalIntelligenceEnabled(s.local_intelligence_engine_enabled))
      .catch(() => setLocalIntelligenceEnabled(false));
  }, []);

  // ECHO Action + Reliability Core v1 — Voice-first Mode foundation. STT/TTS
  // require on-device browser services (see localMedia policy); this applies
  // the persisted voice_mode/tts_enabled
  // preference from the Personality/Permissions page instead of always
  // defaulting to push-to-talk-on, speak-off.
  useEffect(() => {
    getPersonaSettings()
      .then((s) => {
        setVoiceMode(s.voice_mode);
        setSpeakEnabled(s.tts_enabled);
      })
      .catch(() => {});
  }, []);

  // Distinguishes *why* voice input isn't available instead of just hiding
  // the control — mirrors imageGenerationUnavailableReason's pattern below.
  // Order matters: an explicit off-preference is checked first since it's
  // the user's own choice, not a capability problem.
  const voiceUnavailableReason: string | null =
    voiceMode === "off"
      ? "turned off in Settings"
      : !SpeechRecognitionCtor?.available
        ? "on-device recognition is not supported in this browser"
        : !isSecureContext
          ? "requires a secure connection (HTTPS) on mobile"
          : null;

  const visionAvailable = features ? features.vision.available : null;
  const hasImageAttached = attachedFiles.some((f) => f.type.startsWith("image/"));
  const visionWarning =
    hasImageAttached && !analyzeMedia
      ? "Image will be stored without analysis unless you select local media analysis."
      : hasImageAttached && visionAvailable === false
        ? "Local vision is unavailable. Uncheck local media analysis to store this image without analysis."
      : hasImageAttached && visionAvailable === true && provider !== "auto" && provider !== "ollama"
        ? "Image content understanding is unavailable for this provider."
        : null;

  const canGenerateImage = features?.image_generation ?? false; // fail closed until capability verification resolves
  // image_generation_detail.reason is the image-generation-specific reason
  // (e.g. "COMFYUI_BASE_URL not set", "Ollama does not support image
  // generation in this build") — vision.reason is a different concern
  // (image *understanding*, used above for visionWarning) and would show a
  // misleading reason here (e.g. blaming Gemini vision config for an
  // unrelated image-gen provider being unavailable).
  const imageGenerationUnavailableReason = features && !features.image_generation
    ? features.image_generation_detail.reason || "not configured"
    : null;

  // Media never outlives chat/session/visibility. Epoch also cancels pending
  // permission/availability requests and late recognition events.
  useEffect(() => {
    mediaAliveRef.current = true;
    const endSession = () => {
      stopLocalMedia();
      setShowCamera(false);
      handleStopStreaming();
    };
    const hide = () => { if (document.visibilityState === "hidden") stopLocalMedia(); };
    const offline = () => {
      setNetworkInterrupted(true);
      endSession();
    };
    const online = () => setNetworkInterrupted(false);
    document.addEventListener("visibilitychange", hide);
    window.addEventListener("echo-auth-expired", endSession);
    window.addEventListener("offline", offline);
    window.addEventListener("pagehide", endSession);
    window.addEventListener("online", online);
    stopLocalMedia();
    return () => {
      endSession();
      mediaAliveRef.current = false;
      document.removeEventListener("visibilitychange", hide);
      window.removeEventListener("echo-auth-expired", endSession);
      window.removeEventListener("offline", offline);
      window.removeEventListener("pagehide", endSession);
      window.removeEventListener("online", online);
    };
  }, []);

  useEffect(() => {
    if (lastMediaConversationRef.current !== conversationId) {
      if (expectedReplyConversationRef.current !== conversationId) {
        handleStopStreaming();
        setStreamError(null);
        stopLocalMedia(); setAttachedFiles([]); setAnalyzeMedia(false); setAttachmentError(null); setShowCamera(false);
      }
      expectedReplyConversationRef.current = null;
      lastMediaConversationRef.current = conversationId;
    }
  }, [conversationId]);

  useEffect(() => {
    if (!listening && !laptopVoice.phase && !isSpeaking) return;
    const check = () => {
      const epoch = mediaEpochRef.current;
      const checks = [
        ...((listening || laptopVoice.phase) ? [mediaPermission("voice_input"), getPersonaSettings().then((p) => { if (p.voice_mode === "off") throw new Error("disabled"); })] : []),
        ...(isSpeaking ? [mediaPermission("voice_output")] : []),
      ];
      void Promise.all(checks).catch(() => {
        if (epoch !== mediaEpochRef.current || !mediaAliveRef.current) return;
        stopLocalMedia(); setVoiceError("Media access was revoked or could not be verified.");
      });
    };
    const timer = setInterval(check, 5000);
    return () => clearInterval(timer);
  }, [listening, laptopVoice.phase, isSpeaking]);

  // getVoices() is notoriously async in some browsers — the list is empty until
  // the voiceschanged event fires, so this needs both an immediate attempt and a
  // listener for when the real list shows up.
  useEffect(() => {
    if (!speechSynthesisSupported) return;
    function pickVoice() {
      preferredVoiceRef.current = selectLocalVoice(window.speechSynthesis.getVoices());
    }
    pickVoice();
    window.speechSynthesis.onvoiceschanged = pickVoice;
    return () => {
      window.speechSynthesis.onvoiceschanged = null;
    };
  }, []);

  function clearSpeechWatchdog() {
    if (speechWatchdogRef.current) {
      clearTimeout(speechWatchdogRef.current);
      speechWatchdogRef.current = null;
    }
  }

  async function speak(text: string) {
    if (!speakEnabled || !speechSynthesisSupported || !mediaAliveRef.current || document.visibilityState === "hidden") return;
    const cleaned = stripMarkdownForSpeech(text);
    if (!cleaned) return;
    if (cleaned.length > 5000) { setVoiceError("This reply is too long for local playback. Read the text instead."); return; }
    const epoch = mediaEpochRef.current;
    try {
      const level = await mediaPermission("voice_output");
      if (epoch !== mediaEpochRef.current || !mediaAliveRef.current) return;
      outputPermissionRef.current = { level, checked: Date.now() };
      if (level === "ask_first") { setBlockedSpeechText(cleaned); return; }
    } catch { if (epoch === mediaEpochRef.current) setVoiceError("Voice output is unavailable or disabled."); return; }
    preferredVoiceRef.current = selectLocalVoice(window.speechSynthesis.getVoices());
    if (!preferredVoiceRef.current) { setVoiceError("No on-device voice is available. Text replies remain available."); return; }
    setBlockedSpeechText(null);
    activeUtteranceRef.current = null;
    window.speechSynthesis.cancel();
    // Local to this call (not React state) so the watchdog below always
    // checks the true outcome of *this* utterance, not a stale render's
    // isSpeaking value from before onstart had a chance to fire.
    let started = false;
    const utterance = new SpeechSynthesisUtterance(cleaned);
    utterance.voice = preferredVoiceRef.current;
    activeUtteranceRef.current = utterance;
    utterance.rate = 0.97;
    utterance.onstart = () => {
      if (activeUtteranceRef.current !== utterance || epoch !== mediaEpochRef.current) return;
      started = true;
      clearSpeechWatchdog();
      setIsSpeaking(true);
    };
    utterance.onend = () => {
      if (activeUtteranceRef.current !== utterance) return;
      activeUtteranceRef.current = null;
      clearSpeechWatchdog();
      setIsSpeaking(false);
    };
    utterance.onerror = (event) => {
      if (activeUtteranceRef.current !== utterance) return;
      clearSpeechWatchdog();
      setIsSpeaking(false);
      // "not-allowed" is the spec value for autoplay/gesture-policy
      // rejection; some browsers instead just never fire onstart at all
      // (caught by the watchdog below), so both paths lead to the same
      // manual-replay fallback rather than silently doing nothing.
      if (event.error === "not-allowed") setBlockedSpeechText(cleaned);
    };
    window.speechSynthesis.speak(utterance);
    // Text-to-speech playback can be silently blocked on mobile (most
    // commonly iOS Safari) with neither onstart nor onerror ever firing —
    // this watchdog is the only way to detect that and offer a manual
    // "tap to hear" control instead of leaving the user with no reply audio
    // and no explanation.
    clearSpeechWatchdog();
    speechWatchdogRef.current = setTimeout(() => {
      if (!started && activeUtteranceRef.current === utterance && epoch === mediaEpochRef.current && mediaAliveRef.current) setBlockedSpeechText(cleaned);
    }, SPEECH_START_WATCHDOG_MS);
  }

  function retryBlockedSpeech() {
    if (!blockedSpeechText || !mediaAliveRef.current || document.visibilityState === "hidden") return;
    const permission = outputPermissionRef.current;
    if (!permission || Date.now() - permission.checked > 5000) {
      const epoch = mediaEpochRef.current;
      void mediaPermission("voice_output").then((level) => {
        if (epoch !== mediaEpochRef.current || !mediaAliveRef.current) return;
        outputPermissionRef.current = { level, checked: Date.now() };
        setVoiceError("Voice permission refreshed. Tap to play again.");
      }).catch(() => { setBlockedSpeechText(null); setVoiceError("Voice output is unavailable or disabled."); });
      return;
    }
    preferredVoiceRef.current = selectLocalVoice(window.speechSynthesis.getVoices());
    if (!preferredVoiceRef.current) { setBlockedSpeechText(null); setVoiceError("No on-device voice is available."); return; }
    const cleaned = blockedSpeechText;
    setBlockedSpeechText(null);
    // Called directly from a click handler, so this speak() call is
    // synchronously inside the user gesture that triggered it — the one
    // guarantee mobile browsers require for audio to actually start.
    activeUtteranceRef.current = null;
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(cleaned);
    utterance.voice = preferredVoiceRef.current;
    utterance.rate = 0.97;
    activeUtteranceRef.current = utterance;
    utterance.onstart = () => { if (activeUtteranceRef.current === utterance) setIsSpeaking(true); };
    utterance.onend = utterance.onerror = () => { if (activeUtteranceRef.current === utterance) { activeUtteranceRef.current = null; setIsSpeaking(false); } };
    window.speechSynthesis.speak(utterance);
  }

  function handleSpeakerClick() {
    stopListening();
    activeUtteranceRef.current = null;
    clearSpeechWatchdog();
    window.speechSynthesis.cancel(); // also cancel queued audio before onstart
    setIsSpeaking(false);
    if (isSpeaking) {
      return;
    }
    setBlockedSpeechText(null);
    setSpeakEnabled((v) => !v);
  }

  function clearSilenceTimer() {
    if (silenceTimerRef.current) {
      clearTimeout(silenceTimerRef.current);
      silenceTimerRef.current = null;
    }
  }

  // Resets on every result (interim or final) — only fires after genuine silence,
  // so someone mid-thought with pauses between phrases doesn't get cut off, but a
  // real stop (~1.5-2s of nothing) ends listening automatically.
  function armSilenceTimer() {
    clearSilenceTimer();
    silenceTimerRef.current = setTimeout(() => {
      try {
        recognitionRef.current?.stop();
      } catch {
        // already stopped
      }
    }, SILENCE_STOP_MS);
  }

  function stopLocalMedia() {
    laptopVoice.cancel();
    stopListening();
    activeUtteranceRef.current = null;
    if (speechSynthesisSupported) window.speechSynthesis.cancel();
    clearSpeechWatchdog();
    setIsSpeaking(false);
    setBlockedSpeechText(null);
    outputPermissionRef.current = null;
  }

  function stopListening() {
    mediaEpochRef.current++;
    clearSilenceTimer();
    if (voiceDeadlineRef.current) clearTimeout(voiceDeadlineRef.current);
    const recognition = recognitionRef.current;
    recognitionRef.current = null;
    try { recognition?.abort(); } catch { /* already ended */ }
    setVoiceCapture(null);
  }

  async function startListening() {
    laptopVoice.cancel();
    stopListening();
    activeUtteranceRef.current = null;
    clearSpeechWatchdog();
    window.speechSynthesis?.cancel(); // explicit barge-in; no model/tool replay
    setIsSpeaking(false);
    setBlockedSpeechText(null);
    setVoiceError(null);
    const epoch = mediaEpochRef.current;
    setVoiceCapture("starting"); // A second tap also cancels pending capability checks.
    try {
      const [settings] = await Promise.all([getPersonaSettings(), mediaPermission("voice_input")]);
      if (settings.voice_mode === "off") throw new Error("Voice input is turned off in Settings.");
      const recognition = await prepareLocalRecognition(SpeechRecognitionCtor, VOICE_LANG);
      if (epoch !== mediaEpochRef.current || !mediaAliveRef.current || document.visibilityState === "hidden") { recognition.abort(); return; }
      recognition.interimResults = true;
      recognition.continuous = true;
      let finalTranscript = "";
      const baseInput = input.trim();
      const currentRecognition = () =>
        epoch === mediaEpochRef.current && recognitionRef.current === recognition;
      recognition.onaudiostart = () => {
        if (currentRecognition()) setVoiceCapture("capturing");
      };
      recognition.onaudioend = () => {
        if (currentRecognition()) setVoiceCapture("finishing");
      };
      recognition.onresult = (event: any) => {
        if (epoch !== mediaEpochRef.current || recognitionRef.current !== recognition) return;
        armSilenceTimer();
        let interim = "";
        for (let i = event.resultIndex; i < event.results.length; i++) {
          if (event.results[i].isFinal) finalTranscript += (finalTranscript ? " " : "") + event.results[i][0].transcript;
          else interim += event.results[i][0].transcript;
        }
        setInput([baseInput, finalTranscript, interim].filter(Boolean).join(" ")); // draft only; never auto-send
      };
      recognition.onerror = () => {
        if (epoch !== mediaEpochRef.current) return;
        stopListening();
        setVoiceError("On-device voice input stopped. Check microphone access or use typing.");
      };
      recognition.onend = () => { if (recognitionRef.current === recognition) stopListening(); };
      recognitionRef.current = recognition;
      recognition.start();
      armSilenceTimer();
      voiceDeadlineRef.current = setTimeout(stopListening, 30000);
    } catch (error) {
      if (epoch !== mediaEpochRef.current || !mediaAliveRef.current) return;
      stopListening();
      setVoiceError(error instanceof Error ? error.message : "On-device voice input is unavailable.");
    }
  }

  function toggleListening() {
    if (!isSecureContext) {
      setVoiceError("Voice input requires HTTPS on mobile. Open ECHO through its secure address.");
      return;
    }
    if (voiceUnavailableReason) {
      setVoiceError(`Voice input is unavailable (${voiceUnavailableReason}).`);
      return;
    }
    if (listening) {
      stopListening();
      return;
    }
    void startListening();
  }

  function handleFilesSelected(fileList: FileList | File[] | null) {
    if (!fileList || fileList.length === 0) return;
    const combined = [...attachedFiles, ...Array.from(fileList)];
    const totalBytes = combined.reduce((sum, f) => sum + f.size, 0);
    if (totalBytes > MAX_ATTACHMENT_BYTES) {
      setAttachmentError(
        `Attachments must be under 15MB total (currently ${(totalBytes / (1024 * 1024)).toFixed(1)}MB) — remove something and try again.`
      );
      return;
    }
    setAttachmentError(null);
    setAnalyzeMedia(false);
    setAttachedFiles(combined);
  }

  function removeAttachedFile(index: number) {
    setAnalyzeMedia(false);
    setAttachedFiles((prev) => prev.filter((_, i) => i !== index));
    setAttachmentError(null);
  }

  async function handleSend() {
    stopLocalMedia();
    setShowCamera(false);
    const responseEpoch = mediaEpochRef.current;
    const text = input.trim();
    if ((!text && attachedFiles.length === 0) || sending || saveOnlyBusyRef.current) return;
    setStreamError(null);
    const analyzeThisTurn = analyzeMedia;
    setAnalyzeMedia(false);
    const filesToSend = attachedFiles;
    setInput("");
    setAttachedFiles([]);
    setAttachmentError(null);

    const optimisticUser: DisplayMessage = {
      id: `pending-${Date.now()}`,
      role: "user",
      content: text || "(files attached)",
      reasoning: null,
      provider: null,
      atlas_citations: [],
      attachments: filesToSend.map((f) => {
        const understood = guessUnderstood(f);
        return {
          filename: f.name,
          mime_type: f.type || "application/octet-stream",
          size_bytes: f.size,
          understood,
          analysis_status: guessAnalysisStatus(f, understood),
          generated: false,
          base64_preview: null,
        };
      }),
      fallback_note: null,
      independence_nudge_reason: null,
      conversation_snippets: [],
      envelope_status: "missing",
      envelope_degradation_reason: null,
      sources_used: [],
      current_info_intent: null,
      search_failure_reason: null,
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, optimisticUser]);

    if (filesToSend.length > 0) {
      const result = await runSendWithFiles(text, provider, filesToSend, conversationId, analyzeThisTurn);
      if (!result) return;
      if (responseEpoch === mediaEpochRef.current) expectedReplyConversationRef.current = result.conversation_id;
      selectConversation(result.conversation_id);
      setMessages((prev) => [...prev, { ...result.message, memory_update: null }]);
      if (responseEpoch === mediaEpochRef.current) void speak(result.message.content);
      refreshConversations();
      return;
    }

    // Local Intelligence Engine path: it only integrates into non-streaming
    // POST /api/chat, so route there directly (no live typing indicator) when
    // it's enabled and the provider pin wouldn't bypass it anyway.
    if (localIntelligenceEnabled && (provider === "auto" || provider === "ollama")) {
      const result = await runSend(text, provider, conversationId, goalId || undefined);
      if (!result) return;
      if (responseEpoch === mediaEpochRef.current) expectedReplyConversationRef.current = result.conversation_id;
      selectConversation(result.conversation_id);
      setMessages((prev) => [
        ...prev,
        {
          id: result.message_id,
          role: "echo",
          content: result.content,
          reasoning: result.reasoning,
          provider: result.provider_used,
          atlas_citations: result.atlas_citations,
          attachments: [],
          memory_update: result.memory_update,
          fallback_note: result.fallback_note,
          independence_nudge_reason: result.independence_nudge_reason,
          conversation_snippets: result.conversation_snippets,
          envelope_status: result.envelope_status,
          envelope_degradation_reason: result.envelope_degradation_reason,
          sources_used: result.sources_used,
          current_info_intent: result.current_info_intent,
          search_failure_reason: result.search_failure_reason,
          created_at: new Date().toISOString(),
        },
      ]);
      if (responseEpoch === mediaEpochRef.current) void speak(result.content);
      refreshConversations();
      return;
    }

    // Streaming path (text-only — file uploads use the non-streaming branch
    // above, since POST /api/chat/stream doesn't accept attachments).
    const streamingId = `streaming-${Date.now()}`;
    setMessages((prev) => [
      ...prev,
      {
        id: streamingId,
        role: "echo",
        content: "",
        reasoning: null,
        provider: null,
        atlas_citations: [],
        attachments: [],
        fallback_note: null,
        independence_nudge_reason: null,
        conversation_snippets: [],
        envelope_status: "missing",
        envelope_degradation_reason: null,
        sources_used: [],
        current_info_intent: null,
        search_failure_reason: null,
        created_at: new Date().toISOString(),
        streaming: true,
      },
    ]);

    const controller = new AbortController();
    streamAbortRef.current = controller;
    setIsStreaming(true);

    await streamChatMessage(
      text,
      provider,
      conversationId,
      {
        onToken: (piece) => {
          if (streamAbortRef.current !== controller) return;
          setMessages((prev) =>
            prev.map((m) => (m.id === streamingId ? { ...m, content: m.content + piece } : m))
          );
        },
        onDone: (data: StreamDoneEvent) => {
          if (streamAbortRef.current !== controller) return;
          streamAbortRef.current = null;
          if (responseEpoch === mediaEpochRef.current) expectedReplyConversationRef.current = data.conversation_id;
          selectConversation(data.conversation_id);
          setMessages((prev) =>
            prev.map((m) =>
              m.id === streamingId
                ? {
                    id: data.message_id,
                    role: "echo",
                    content: data.content,
                    reasoning: data.reasoning,
                    provider: data.provider_used,
                    atlas_citations: data.atlas_citations,
                    attachments: [],
                    memory_update: data.memory_update,
                    fallback_note: data.fallback_note,
                    independence_nudge_reason: data.independence_nudge_reason,
                    conversation_snippets: data.conversation_snippets,
                    envelope_status: data.envelope_status,
                    envelope_degradation_reason: data.envelope_degradation_reason,
                    sources_used: data.sources_used,
                    current_info_intent: data.current_info_intent,
                    search_failure_reason: data.search_failure_reason,
                    created_at: m.created_at,
                  }
                : m
            )
          );
          if (responseEpoch === mediaEpochRef.current) void speak(data.content);
          refreshConversations();
          setIsStreaming(false);
        },
        onError: (detail) => {
          if (streamAbortRef.current !== controller) return;
          handleStopStreaming();
          setStreamError(detail);
        },
      },
      controller.signal
    );
  }

  // Local cancellation cannot confirm the backend outcome.
  function handleStopStreaming() {
    const controller = streamAbortRef.current;
    if (!controller) return;
    streamAbortRef.current = null;
    controller.abort();
    setIsStreaming(false);
    setMessages((prev) => prev.map((m) => (m.streaming ? { ...m, streaming: false, streamIncomplete: true } : m)));
  }

  async function handleSaveOnly() {
    if (sending || saveOnlyBusyRef.current || analyzeMedia || !attachedFiles.length) return;
    stopLocalMedia();
    setShowCamera(false);
    setStreamError(null);
    setAttachmentError(null);
    const epoch = mediaEpochRef.current;
    const text = input.trim();
    const prior = saveOnlyDraftRef.current;
    const draft = prior?.text === text && prior.files === attachedFiles && prior.conversationId === conversationId
      ? prior
      : { id: crypto.randomUUID(), text, files: attachedFiles, conversationId };
    saveOnlyDraftRef.current = draft;
    saveOnlyBusyRef.current = true;
    try {
      const result = await runSendWithFiles(text, "ollama", draft.files, conversationId, false, draft.id);
      if (!result) return;
      saveOnlyDraftRef.current = null;
      if (!mediaAliveRef.current || epoch !== mediaEpochRef.current) return;
      setInput((value) => value.trim() === text ? "" : value);
      setAttachedFiles((files) => files.filter((file) => !draft.files.includes(file)));
      expectedReplyConversationRef.current = result.conversation_id;
      selectConversation(result.conversation_id);
      setMessages((prev) => [...prev.filter((item) => item.id !== result.message.id), result.message]);
      refreshConversations();
    } finally {
      saveOnlyBusyRef.current = false;
    }
  }

  // Deliberately separate action from handleSend — must only ever run from an
  // explicit click on the dedicated "Generate image" button, never automatically.
  async function handleGenerateImage() {
    const prompt = input.trim();
    if (!prompt || generatingImage || sending) return;
    setInput("");

    const optimisticUser: DisplayMessage = {
      id: `pending-${Date.now()}`,
      role: "user",
      content: `Generate image: ${prompt}`,
      reasoning: null,
      provider: null,
      atlas_citations: [],
      attachments: [],
      fallback_note: null,
      independence_nudge_reason: null,
      conversation_snippets: [],
      envelope_status: "missing",
      envelope_degradation_reason: null,
      sources_used: [],
      current_info_intent: null,
      search_failure_reason: null,
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, optimisticUser]);

    const result = await runGenerateImage(prompt, conversationId);
    if (!result) return;

    selectConversation(result.conversation_id);
    setMessages((prev) => [...prev, result.message]);
    refreshConversations();
  }

  async function handleSummarize(saveToKnowledgeVault: boolean) {
    if (!conversationId) return;
    setSummarizing(true);
    setSummaryError(null);
    try {
      setSummary(await summarizeConversation(conversationId, saveToKnowledgeVault));
    } catch (err) {
      setSummaryError(err instanceof Error ? err.message : "Couldn't summarize this conversation.");
    } finally {
      setSummarizing(false);
    }
  }

  return (
    <div className="flex h-full">
      <aside className="hidden lg:flex w-60 flex-col border-r border-zinc-800 bg-zinc-950 p-3">
        <ConversationList compact />
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 border-b border-zinc-800 px-3 py-2 sm:px-4">
          <EchoPresence state={presenceState} showLabel />
          <div className="flex min-w-0 flex-wrap items-center gap-2">
            {speechSynthesisSupported && (
              <button
                onClick={handleSpeakerClick}
                title={
                  isSpeaking
                    ? "Stop speaking"
                    : speakEnabled
                      ? "Voice replies: on (click to turn off)"
                      : "Voice replies: off (click to turn on)"
                }
                className={`flex h-11 w-11 items-center justify-center rounded-lg text-sm transition-colors sm:h-8 sm:w-8 ${
                  speakEnabled
                    ? "bg-accent/15 text-accent"
                    : "text-zinc-500 hover:bg-zinc-900 hover:text-zinc-300"
                }`}
              >
                {isSpeaking ? "⏹" : speakEnabled ? "🔊" : "🔈"}
              </button>
            )}
            {conversationId && (
              <button
                onClick={() => void handleSummarize(false)}
                disabled={summarizing}
                title="Summarize this conversation"
                className="flex h-11 w-11 items-center justify-center rounded-lg text-sm text-zinc-500 sm:h-8 sm:w-8 hover:bg-zinc-900 hover:text-zinc-300 disabled:opacity-50"
              >
                📝
              </button>
            )}
            {showModelSelector && <ModelPicker />}
            {showUsage && <UsageStatus />}
          </div>
        </header>

        {(summary || summaryError || summarizing) && (
          <div className="border-b border-zinc-800 bg-zinc-950/80 px-4 py-3 text-sm">
            {summarizing && <div className="text-zinc-500">Summarizing…</div>}
            {summaryError && <div className="text-red-400">{summaryError}</div>}
            {summary && !summarizing && (
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="font-medium text-zinc-100">{summary.title}</div>
                  <p className="mt-1 text-zinc-400">{summary.summary}</p>
                  {summary.decisions_json.length > 0 && (
                    <p className="mt-1 text-xs text-zinc-500">Decisions: {summary.decisions_json.join("; ")}</p>
                  )}
                  {summary.next_steps_json.length > 0 && (
                    <p className="mt-1 text-xs text-zinc-500">Next steps: {summary.next_steps_json.join("; ")}</p>
                  )}
                </div>
                <div className="flex shrink-0 gap-2">
                  <button
                    onClick={() => void handleSummarize(true)}
                    className="rounded-lg border border-zinc-700 px-2.5 py-1 text-xs text-zinc-300 hover:bg-zinc-900"
                  >
                    Save to Knowledge Vault
                  </button>
                  <button onClick={() => setSummary(null)} className="rounded-lg border border-zinc-700 px-2.5 py-1 text-xs text-zinc-300 hover:bg-zinc-900">
                    Dismiss
                  </button>
                </div>
              </div>
            )}
          </div>
        )}

        <div className="relative flex-1 overflow-y-auto p-4 space-y-4">
          {/* Ambient atmosphere: two large, very low-opacity blurred blobs drifting
              slowly. Fixed behind content (not scrolling with it), transform/opacity
              only so it's cheap, and off entirely under prefers-reduced-motion. */}
          <div className="pointer-events-none fixed inset-x-0 top-24 bottom-0 -z-10 overflow-hidden">
            <div
              className="motion-safe:animate-ambient-drift absolute left-1/4 top-10 h-72 w-72 rounded-full opacity-[0.07] blur-3xl"
              style={{ background: "radial-gradient(circle, #7c9eff 0%, transparent 70%)" }}
            />
            <div
              className="motion-safe:animate-ambient-drift absolute right-1/4 bottom-20 h-80 w-80 rounded-full opacity-[0.05] blur-3xl [animation-delay:-11s]"
              style={{ background: "radial-gradient(circle, #a8c0ff 0%, transparent 70%)" }}
            />
          </div>
          {messages.length === 0 && (
            <div className="mx-auto flex max-w-md flex-col items-center pt-12">
              <div className="mb-5">
                <EchoPresence state={presenceState} size="lg" />
              </div>
              {welcome ? (
                <div className="flex w-full justify-start">
                  <div className="flex max-w-[90%] flex-col items-start">
                    <div className="rounded-2xl border border-zinc-800 bg-zinc-900 px-4 py-2.5 text-sm leading-relaxed text-zinc-100 whitespace-pre-wrap">
                      {welcome.greeting}
                    </div>
                    {/* welcome.referenced_memories (raw recalled Atlas snippets)
                        deliberately not shown — the greeting may use them
                        internally, but the normal chat view doesn't surface
                        internal memory detail. See MessageBubble.tsx's same
                        policy for regular replies. */}
                  </div>
                </div>
              ) : !welcomeLoading && (
                <div className="text-center text-sm text-zinc-500">
                  Ask Echo anything.
                </div>
              )}
            </div>
          )}
          {messages.map((m) => (
            <MessageBubble key={m.id} message={m} />
          ))}
          {generatingImage && (
            <div className="flex items-center gap-2 pl-1 text-xs text-zinc-500">
              <span className="animate-pulse">🎨</span>
              <span>Generating image… this can take several seconds.</span>
            </div>
          )}
          {error && (
            <div className="rounded-lg border border-red-900 bg-red-950/50 px-3 py-2 text-xs text-red-300">
              {error}
            </div>
          )}
          {generateImageError && (
            <div className="rounded-lg border border-red-900 bg-red-950/50 px-3 py-2 text-xs text-red-300">
              Image generation failed: {generateImageError}
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        <div className="border-t border-zinc-800 p-3">
          {networkInterrupted && (
            <p role="alert" className="mb-2 text-sm text-amber-200">
              Network interrupted. Check the connection to Echo before resending.
            </p>
          )}
          {localIntelligenceEnabled && (provider === "auto" || provider === "ollama") && goals.length > 0 && (
            <div className="mb-2 flex items-center gap-2">
              <label htmlFor="chat-goal" className="text-[10px] uppercase tracking-wide text-zinc-500">
                Goal context
              </label>
              <select
                id="chat-goal"
                value={goalId}
                onChange={(e) => setGoalId(e.target.value)}
                className="min-h-[32px] rounded-lg border border-zinc-700 bg-zinc-950 px-2 py-1 text-xs text-zinc-300"
              >
                <option value="">None</option>
                {goals.map((goal) => (
                  <option key={goal.id} value={goal.id}>
                    {goal.title}
                  </option>
                ))}
              </select>
            </div>
          )}
          {attachmentError && (
            <div className="mb-2 rounded-lg border border-red-900 bg-red-950/50 px-3 py-1.5 text-xs text-red-300">
              {attachmentError}
            </div>
          )}
          {attachedFiles.some((f) => /^(image|audio|video)\//.test(f.type)) && (
            <label className="mb-2 flex items-center gap-2 text-xs text-zinc-300">
              <input type="checkbox" checked={analyzeMedia} onChange={(e) => setAnalyzeMedia(e.target.checked)} />
              Analyse media locally on Send (up to 30 seconds; videos use at most two visual samples)
            </label>
          )}
          {attachedFiles.length > 0 && (
            <button type="button" onClick={() => void handleSaveOnly()} disabled={sending || analyzeMedia}
              title="Save attachments without analysis or a model reply"
              className="mb-2 min-h-11 rounded-lg border border-zinc-700 px-3 text-sm text-zinc-200 disabled:opacity-40">
              Save only
            </button>
          )}
          {visionWarning && (
            <div className="mb-2 rounded-lg border border-amber-900 bg-amber-950/40 px-3 py-1.5 text-xs text-amber-300">
              ⚠ {visionWarning}
            </div>
          )}
          {voiceError && (
            <div className="mb-2 rounded-lg border border-red-900 bg-red-950/50 px-3 py-1.5 text-xs text-red-300">
              {voiceError}
            </div>
          )}
          {showCamera && <LocalCamera key={conversationId ?? "new"} visionAvailable={visionAvailable === true}
            onAttach={(file) => handleFilesSelected([file])} onClose={() => setShowCamera(false)} />}
          {blockedSpeechText && (
            <div className="mb-2 flex items-center justify-between gap-2 rounded-lg border border-amber-900 bg-amber-950/30 px-3 py-1.5 text-xs text-amber-200">
              <span>Your browser blocked automatic audio.</span>
              <button
                onClick={retryBlockedSpeech}
                className="shrink-0 rounded-md border border-amber-700 px-2 py-0.5 font-medium text-amber-100 hover:bg-amber-900/50"
              >
                ▶ Tap to play
              </button>
            </div>
          )}
          {attachedFiles.length > 0 && (
            <div className="mb-2 flex flex-wrap gap-2">
              {attachedFiles.map((f, i) => (
                <div
                  key={i}
                  className="flex items-center gap-1.5 rounded-lg border border-zinc-700 bg-zinc-900 px-2 py-1 text-xs text-zinc-300"
                >
                  <span>{fileTypeIcon(f.type)}</span>
                  <span className="max-w-[140px] truncate">{f.name}</span>
                  <button
                    onClick={() => removeAttachedFile(i)}
                    aria-label={`Remove ${f.name}`}
                    className="text-zinc-500 hover:text-red-400"
                  >
                    ✕
                  </button>
                </div>
              ))}
            </div>
          )}
          {laptopVoice.phase && (
            <div className="mb-2 flex flex-wrap items-center gap-2 text-sm text-zinc-200">
              <span role="status">
                {laptopVoice.phase === "requesting" && "Waiting for microphone…"}
                {laptopVoice.phase === "recording" && "Recording a voice draft…"}
                {laptopVoice.phase === "ready" && "Recording ready. Transcription sends it to your laptop only."}
                {laptopVoice.phase === "transcribing" && "Transcribing on your laptop…"}
              </span>
              {laptopVoice.phase === "recording" && (
                <button type="button" onClick={laptopVoice.stop} className="min-h-11 px-2">Stop recording</button>
              )}
              {laptopVoice.phase === "ready" && (
                <button type="button" onClick={() => void laptopVoice.transcribe()} className="min-h-11 px-2">
                  Transcribe on my laptop
                </button>
              )}
              <button type="button" onClick={laptopVoice.cancel} className="min-h-11 px-2">Cancel voice draft</button>
            </div>
          )}
          {listening && (
            <button type="button" onClick={stopListening}
              className="mb-2 min-h-11 rounded-lg border border-zinc-700 px-3 text-sm text-accent hover:bg-zinc-900">
              Stop voice input
            </button>
          )}
          <div className="flex items-end gap-2">
            <input
              ref={fileInputRef}
              type="file"
              multiple
              className="hidden"
              onChange={(e) => {
                handleFilesSelected(e.target.files);
                e.target.value = "";
              }}
            />
            <ChatActionMenu
              onAttachFile={() => fileInputRef.current?.click()}
              onToggleVoice={toggleListening}
              onGenerateImage={handleGenerateImage}
              onOpenCamera={() => { stopLocalMedia(); setShowCamera(true); }}
              onStartVoiceDraft={features?.local_voice_draft && isSecureContext && laptopVoice.supported
                && voiceMode !== "off" && !laptopVoice.phase && !sending && !networkInterrupted && !showCamera
                ? () => { stopLocalMedia(); setVoiceError(null); void laptopVoice.start(); } : undefined}
              voiceUnavailableReason={voiceUnavailableReason}
              listening={listening}
              canGenerateImage={canGenerateImage}
              imageGenerationUnavailableReason={imageGenerationUnavailableReason}
            />
            <textarea
              value={input}
              onChange={(e) => { if (listening) stopListening(); setInput(e.target.value); }}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  handleSend();
                }
              }}
              rows={1}
              aria-label="Message Echo"
              placeholder="Message Echo…"
              className="min-h-11 min-w-0 flex-1 resize-none rounded-xl border border-zinc-700 bg-zinc-900 px-3 py-2 text-sm text-zinc-100 focus:border-accent focus:outline-none"
            />
            {isStreaming ? (
              <button
                onClick={handleStopStreaming}
                className="min-h-11 rounded-xl border border-red-800 bg-red-950/40 px-4 py-2 text-sm font-medium text-red-300 hover:bg-red-950/70"
              >
                Stop
              </button>
            ) : (
              <button
                onClick={handleSend}
                disabled={sending || (!input.trim() && attachedFiles.length === 0)}
                className="min-h-11 rounded-xl bg-accent px-4 py-2 text-sm font-medium text-zinc-950 disabled:opacity-40"
              >
                Send
              </button>
            )}
          </div>
          {generatingImage && (
            <p className="mt-1.5 pl-1 text-[10px] text-amber-600/80">
              🎨 Generating image… uses a paid model, a few cents per image.
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
