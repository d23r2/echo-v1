# ECHO Mobile Audio — Test Plan

## Physical-device acceptance requirements (pending, no deployment)

These checks require actual named device/browser/OS versions and explicit access;
synthetic jsdom/model results are not device evidence. Use nonprivate ground-truth
samples, do not log raw media, and record outcomes/limitations rather than inferred
passes. Existing source-only tests are reused, not repeated as a substitute.

| Area | Actual-device requirement |
|---|---|
| Desktop microphone/TTS | Existing loopback authenticated session; installed local STT pack/localService voice or honest typed fallback. Known utterances in quiet/noise, stop/barge-in/autoplay, OS mic denial/revoke. No remote speech/download fallback. |
| Phone/PWA/native | Record browser/WebView secure-context/local-speech support, touch/layout/orientation and OS permission indicators. End-to-end phone/backend access needs separately approved secure connectivity; localhost on the phone is not the desktop backend. Keep LAN/Serve/Funnel disabled; don't silently add forwarding or rebuild native packaging. |
| Camera | Explicit Start only, video-only capture, front/rear orientation and frame limits. Capture stops tracks; Attach only creates draft; Send is authenticated. Background/lock/logout/navigation/late OS grants stop/discard correctly; no ambient media or automatic upload. |
| Uploaded speech/video audio | Explicit per-send confirmation and file_read ask/deny/allow; English ground-truth speech with accents/noise/digits, silence, unsupported/over30s/over15MiB input. Assess transcription errors; audio processing does not establish sound-event or visual understanding. |
| Visual semantics, after a local adapter passes synthetic acceptance | Real nonprivate shapes/objects with known colours/spatial positions under lighting/rotation changes; check wrong-object invention/abstention. Model interpretations remain unverified. Do not treat capture/storage or an HTTP200 as visual success. |
| Video sample semantics | Known timestamped short clips, including events between sampled frames. The accepted source adapter describes at most first/last frames plus optional speech; report actual samples/gaps. Sparse frames do not establish intervening events or whole-video understanding. Real-device checks remain pending. |
| Privacy/auth/session | Unauthenticated/expired session rejected, permission disabled before dispatch, explicit confirmation reset across files/chats, no media in PWA cache/logs. Document bounded polling/request-level behaviour; do not promise instant cross-device cancellation of native work already running. |
| Resources | Actual latency, available hostRAM, GPU residency/peak sampling, phone battery/thermal effects and UI responsiveness. Sequential loads and safe failure under pressure; never enable cloud or acquire models to conceal a failure. |

Prerequisites: separate deployment approval before testing the new source live;
separate connectivity approval before mobile end-to-end access. No purchase,
application closure, downloads or network-rule changes are authorised by this plan.
The Moondream diagnosis report specifies the next bounded model probe; do not rerun
transcription/suites or device checks already valid without an invalidating change.

---

Task14 audio-source acceptance now includes optional explicit uploaded speech
transcription (English,<=30s). After separate deployment approval, check unchecked
per-send confirmation, file_read deny/ask/allow, bad/long/silent media, unavailable
assets, native budget failures and truthful audio-only video labels. Current
synthetic WAV/MP4 source evidence is in the existing report; do not repeat it
without a changed adapter. No physical device, remote deployment or semantic
vision acceptance follows. Original device plan below remains applicable.

Owner deferral (5 December2026): host service changes and Ollama restart/effective
runtime validation are deferred until convenient. Do not repeat those checks.
All physical-device matrix rows remain pending; supported source verification and
source publication assessment do not establish device/deployment readiness.

## Current physical-acceptance prerequisites — 5 December2026

Owner requested user-participatory acceptance without deployment, downloads, cloud
or remote exposure. Before counting device passes, record actual device/OS/browser,
the reviewed source version being exercised and an already approved access path.
Task14 source is currently undeployed. The older live UI is only a baseline; do
not infer new-source acceptance from its behaviour. A phone's localhost is the
phone itself. Do not open LAN/Tailscale/Funnel or add forwarding to force a pass.
Ask for existing device/access details first; no physical-device result yet.

Participation sequence once prerequisites are satisfied (use nonprivate samples):
1. Runtime prerequisites: use an approved reviewed local test client; record
   separately deferred operator checks privately rather than inferring a pass.
2. Local speech: check installed local support before using the mic. Do not download
   missing packs or permit a remote recognizer. Known phrase should create only an
   editable draft; unsupported support must show an honest typing fallback.
3. TTS: installed local voice only; verify audible user-gesture playback, Stop,
   interruption and navigation cancellation. Record lack of local voices honestly.
4. Camera: explicit Start, local preview, Capture stops tracks, Attach remains a
   draft. Discard/navigation/background/OS revoke must stop capture and prevent
   late grants/uploads. Do not send private surroundings or people.
5. Auth/policy: user-participatory logout/revocation checks only in a safe test
   session. Keep OS media indicators and actual permission results in the record.
6. Device layout/orientation/PWA/native: record exact supported route and failures;
   lack of a deployed/connected supported client remains blocked, not a pass.
Reuse saved semantic image/Whisper/two-frame-video evidence instead of repeating
model benchmarks. Record user-observed results with provenance and limitations;
no screenshots/raw audio/video are required in documentation.

## Task14 remaining device acceptance — source only

Task14 reuses the existing speech/PWA/chat surface. Historical audit below is
superseded where code differs; do not rerun that audit. See the source checkpoint
in [the report](mobile_audio_test_report.md) for local API restrictions and evidence.

After separate deployment/device-access approval, use synthetic nonprivate input
and the existing authenticated interface on a supported secure context. Verify:

- Unsupported local STT API/installed pack fails closed with typing fallback;
  supported installed en-US pack creates an editable draft, never auto-sends.
- Only an installed local TTS voice speaks; absent local voice remains text.
  Check user-gesture replay, queued playback cancellation, barge-in and stop.
- Revoke input/output/camera permission, background/close/navigate/logout and
  check stopped media; include late OS grants. Policy polling is bounded, not
  instantaneous cross-device revocation. Never log raw speech/camera data.
- Camera Start alone gives a local silent preview. Capture stops tracks; Attach
  creates only a draft; Send uses authenticated same-origin API. Auth failure
  must reject access. Stop/discard/navigation removes pending frames.
- Check desktop/mobile layout, native secure-context/WebView compatibility,
  OS privacy controls and battery/latency with existing hardware. Record actual
  device/browser versions and failures, not desktop emulation as mobile evidence.
- Test public-shell update/offline navigation and unchanged protected API access.
  Offline UI is not a running backend. Keep remote access disabled unless the
  owner separately approves secure access/policy validation.

Do not download packs/models or enable cloud to make a device pass. No semantic
vision/audio/video quality claim is possible without an approved local adapter;
preserve that canonical requirement and record the demonstrated gap first.
Current automated evidence uses synthetic jsdom streams/voices and disposable
backend databases, not actual devices or live data. No new device tests occurred.

---

Read-only audit findings and the fix/verification plan for the mobile voice input/output diagnosis
task. Written before any functional code change, per the task's own mandate.

## 1. Current audio architecture (confirmed by direct code inspection, not assumption)

**Voice input**: **(A) Browser `SpeechRecognition`/`webkitSpeechRecognition` API only.** No fallback
exists — confirmed zero occurrences of `MediaRecorder`, `getUserMedia`, `isTypeSupported`, or any
backend STT endpoint anywhere in the repo (`frontend/` and `backend/` both). Implementation lives
entirely in `frontend/src/components/chat/ChatView.tsx`:
- `SpeechRecognitionCtor` (module scope, line 89-90) — resolved once at module load from
  `window.SpeechRecognition || window.webkitSpeechRecognition`.
- `startListening()`/`stopListening()`/`toggleListening()` (lines 347-421) — creates a fresh
  `SpeechRecognitionCtor` instance per session, `lang="en-US"` hardcoded, `interimResults: true`,
  `continuous: true`. Transcript is written directly into the chat's `input` textbox — never sent as
  audio anywhere.
- `armSilenceTimer()` auto-stops after 1800ms of silence.
- Error mapping exists for `no-speech`/`audio-capture`/`not-allowed`/`service-not-allowed` (lines
  384-397) but falls through to a generic `Voice input error: ${event.error}` for anything else, and
  **the mic control disappears entirely with zero message** when `SpeechRecognitionCtor` is falsy
  (unsupported browser) — `ChatActionMenu.tsx` line 84's `{voiceSupported && (...)}`.

**Voice output**: **(A) Browser `speechSynthesis` only.** No backend TTS, no audio file/blob, no
streaming. Same file:
- Voice-list loading (lines 283-301) correctly handles the async `voiceschanged` event.
- `speak(text)` (lines 303-315) strips markdown, builds a `SpeechSynthesisUtterance`, calls
  `window.speechSynthesis.speak(utterance)`. **No autoplay-block detection exists at all** — `onerror`
  only sets `isSpeaking = false`, never distinguishes a blocked/`not-allowed` failure from a normal end,
  and there is no "tap to play" fallback.
- All three call sites (lines 486, 520, 593) fire `speak()` from inside an `async` function **after an
  `await`** on the backend response — i.e. outside the synchronous stack of the click/keypress that
  started the send. This is the single most likely reason TTS silently does nothing on mobile Safari,
  which requires speech synthesis to originate within an active user-activation window.

**Backend involvement**: none for actual audio. `voice_mode`/`tts_enabled` (`PersonaSettings`) only
reshape response *text* (shorter, less markdown-heavy) via `persona_service.py`'s `voice_first` flag —
confirmed no code path sends or receives audio bytes.

## 2. Supported / unsupported browsers (as currently implemented)

- **Supported (voice input)**: desktop Chrome/Edge, Android Chrome (real Chrome, not embedded WebView).
- **Unsupported/unreliable (voice input)**: iOS Safari (and therefore every iOS browser, all WebKit),
  Android Firefox, the Capacitor Android WebView (`android.webkit.WebView` doesn't implement the Web
  Speech API even though system Chrome does) — confirmed no `RECORD_AUDIO` permission is even declared
  in `frontend/android/app/src/main/AndroidManifest.xml`.
- **Voice output**: `speechSynthesis` has broad support including iOS Safari, but iOS enforces stricter
  user-activation requirements for playback than desktop — the missing autoplay handling above is
  therefore an iOS-specific likely failure even where the API itself is "supported."

## 3. Likely root causes (to verify, not assumed)

1. **No unsupported/insecure-context messaging for voice input** — the mic control just vanishes with
   no explanation, violating the "distinguish unsupported/permission-denied/insecure-context, don't
   show one generic error" requirement.
2. **No autoplay-block handling for TTS** — `speak()` calls fire outside the originating gesture with
   no `onstart`-watchdog, no `not-allowed` handling, no manual fallback control. This is the most
   likely explanation for "ECHO is not speaking responses back."
3. **Insecure-context deployment**: `frontend/src/api/client.ts`'s `resolveBaseUrl()`,
   `capacitor.config.ts`'s `androidScheme: 'http'`, and `vite.config.ts`'s `host: true` are all built
   around serving/reaching ECHO over plain `http://<LAN-ip>` rather than HTTPS — most mobile browsers
   treat that as a non-secure context and refuse microphone access regardless of `SpeechRecognition`
   support. **This is infrastructure/deployment configuration, not something this pass changes** (per
   the task's own "do not change production configuration" rule) — the fix here is limited to
   *detecting* this condition and telling the user clearly, not changing how ECHO is served.
4. **Stale service-worker cache**: `frontend/public/sw.js` caches the app shell under a static,
   never-bumped key (`"echo-shell-v1"`) — any fix could appear not to have taken effect on an
   already-visited phone until a hard reload/cache-clear. Documented as an operational note, not
   changed this pass (out of scope — a cache-versioning overhaul is a larger change than "smallest
   necessary fix" justifies for this diagnosis).

## 4. Test matrix

| # | Case | Method | Expected |
|---|---|---|---|
| T-1 | `SpeechRecognitionCtor` undefined | Chromium emulation, mock `window.SpeechRecognition`/`webkitSpeechRecognition` removed | Mic control shown disabled with "not supported in this browser" reason, not silently hidden |
| T-2 | `window.isSecureContext === false` | Emulation, override `isSecureContext` | Mic control shown disabled with "requires a secure connection" reason |
| T-3 | Permission denied | Emulation, mock `recognition.onerror({error: "not-allowed"})` | Existing message unchanged ("Microphone access was denied.") |
| T-4 | TTS blocked (no `onstart` fires) | Emulation, mock `speechSynthesis.speak()` to never fire `onstart`/`onend` | Fallback "Tap to hear reply" control appears after the watchdog window; text reply remains visible regardless |
| T-5 | TTS `onerror` with `not-allowed` | Emulation, mock utterance `onerror({error: "not-allowed"})` | Same fallback control appears |
| T-6 | TTS succeeds normally | Emulation, mock `onstart` firing promptly | No fallback control shown; speaking indicator behaves as before |
| T-7 | Regression | Existing voice-adjacent behavior (silence-timer, error mapping, markdown stripping) | Unchanged |

## 5. Fixtures / mocking approach

Frontend unit tests (Vitest + Testing Library, already introduced in this repo's Supervised Maintenance
Phase 6) with `window.SpeechRecognition`/`webkitSpeechRecognition`/`window.speechSynthesis` mocked per
the existing convention (`vi.stubGlobal` or direct property assignment on `window`), matching how
`SupervisedMaintenanceView.test.tsx` already mocks `../../api/client`.

## 6. Privacy precautions

No real audio is recorded or used in any test — every test drives mocked browser APIs. No change to
what data ECHO's backend receives (still nothing — voice stays 100% client-side, confirmed and
preserved by this pass's fixes).

## 7. Real-device coverage (explicit limitation)

This environment has no physical Android/iPhone device. Per user direction, this pass diagnoses and
fixes via code inspection plus Chromium mobile-viewport emulation (Browser pane), and marks the
required real-device matrix rows as "not run — needs your device" rather than claiming device-level
verification that didn't happen.

## 8. Stop conditions

Per the task's own list: do not auto-enable the microphone, do not weaken CSP/Permissions-Policy
(none exist to weaken), do not add a paid speech API, do not add a billing dependency, do not bypass
HTTPS by hacking around the secure-context check.

### Qwen source experiment checkpoint — 5 December2026

Three saved synthetic candidate fixtures accepted independently, but new real
normalized-image source probe failed; stop condition active. Do not run further
inference/device tests until owner resumes diagnosis. Physical capture, local
permissions, hardware/general accuracy and temporal-video tests remain pending.
Keep opt-in vision disabled in live configuration; existing audio evidence retained.

### Corrected Qwen / resource-admission checkpoint — 5 December2026

Owner resumed diagnosis after stop. Same normalized image confirmed prompt-dependent
128token exhaustion; general brief colour/shape prompt fixed without raising cap.
Image and first/last video-frame synthetic source checks passed; independent source
review accepted. Prior stopped statuses are history. No broad/device accuracy inferred.
Confirm on later approved physical-device validation: explicit Send/permission,
low-memory denial before codec/model, fresh authorization across video frames,
no partial-success label, clean unload and no cloud/native durable visual replay.
Owner-approved user startup/Ollama values persisted; service admin/thermal check
and effective Ollama restart verification remain pending. No permanent RAM remedy
or completed physical-device acceptance claimed.
