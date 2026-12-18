export type PresenceState = "idle" | "thinking" | "starting-mic" | "listening" | "finishing-mic" | "speaking" | "error";

const STATE_LABEL: Record<PresenceState, string> = {
  idle: "Echo",
  thinking: "Echo is processing…",
  "starting-mic": "Echo is preparing voice input…",
  listening: "Echo is listening…",
  "finishing-mic": "Echo is finishing voice input…",
  speaking: "Echo is speaking…",
  error: "Echo needs attention",
};

export default function EchoPresence({
  state,
  size = "md",
  showLabel = false,
}: {
  state: PresenceState;
  size?: "sm" | "md" | "lg";
  showLabel?: boolean;
}) {
  const dims = size === "lg" ? "h-20 w-20" : size === "sm" ? "h-8 w-8" : "h-10 w-10";

  return (
    <div className="flex min-w-0 items-center gap-2.5">
      <span className={`echo-orb ${dims} shrink-0`} data-state={state} aria-hidden="true" />
      {showLabel && (
        <span role="status" aria-atomic="true" className="text-sm font-medium text-zinc-200">
          {STATE_LABEL[state]}
        </span>
      )}
    </div>
  );
}
