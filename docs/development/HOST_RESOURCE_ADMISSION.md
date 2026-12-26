# Host-aware native resource admission (design only)

ECHO-MM-001 uses the existing permission center, owner Stop latch, execution
state/deadlines, native media worker and local model provider. This design
does not enable a host service, network listener, model, scheduler or new
infrastructure. Magnitude's HOLD and pending authorization are unchanged.

## Current enforced boundary

The bounded PDF path uses the existing media slot and constrained worker:
15 MiB input, 20 PDF pages, at most 4,000 output characters and a 5-second
parent deadline. The worker retains existing 10-second CPU and Windows
512 MiB/Linux 1 GiB address-space limits. Its single-page extraction can
expand before the character slice; OS limits and wall cancellation contain
that work. Parent pipe capture is limited to 32 KiB. No OCR, model dispatch,
plaintext temporary file or durable PDF replay is introduced.

Permission and owner Stop epoch are re-read while waiting, including after
completion; an existing execution's older Stop epoch cannot be replaced by
a reset. The 4,096 MiB native memory floor remains. Control/resource denial
propagates rather than masquerading as empty extraction. Malformed, encrypted,
over-page and otherwise unextractable PDFs return no extracted text. Save only
returns before parsing. The route parses before a SQLite write transaction and
offloads its wait so another owner request can persist Stop.

These are limits, not a general-purpose OS security sandbox. They do not prove
that untrusted parser code could never access files/network. The current
parser receives selected bytes and no cloud credentials or external URL fetch
instructions. Existing offline test-network policy applies to parent Python;
it must not be relabelled as native-process egress isolation.

## Missing Windows host boundary

On Linux, memory_sample reads the VM/cgroup. This cannot establish available
Windows host RAM when SysInfoCap consumes host memory. The Windows sampler is
an assessment tool, not a trusted runtime admission channel. A process-local
slot is not a cross-process memory reservation. Do not treat VM headroom or
browser-supplied numbers as a host admission PASS.

For a native Windows backend, retain the existing GlobalMemoryStatusEx path.
For Docker, keep semantic vision disabled until an existing permissioned
desktop/native execution path can provide trustworthy host observations. Do
not add an unauthenticated bridge or enable LAN/Tailscale inference access to
solve telemetry. Current deployed browser/PWA access does not supply that
trusted native channel; no concrete production transport is claimed here.

## Proposed contract, to bind before any future implementation

Reuse the current execution ID, source/request hash and Stop revision. A host
observation must be produced by the approved local native runtime, with OS
boot/session identity, monotonic observation time, physical RAM availability,
GPU allocation/temperature when applicable and admitted worker demand. Bind
it to the requesting execution and resource class; reject stale, missing,
replayed, cross-boot, forged/client-supplied or authority-mismatched data.
Freshness/transport specifics require explicit review, not invented guarantees.

Admission requires BOTH host and guest gates. Preserve existing floors and
stricter task-specific gates; account for conservative in-flight native demand
using the existing execution ownership records. An admission snapshot alone
cannot reserve memory against Windows or unrelated apps. Recheck during work
and before publishing output; on failure cancel only the owned worker and
reap it, retain failure evidence and require explicit new work. Never reset
budgets, suppress a gate, evict another user's model or retry automatically.

For new OCR/parser work, a demand estimate must include worker/parent buffers
and measured headroom, not only file size. Do not lower the 4,096 MiB floor
because an operation uses CPU. Current vision fixture gates (3,072 MiB free
VRAM, 87 C thermal abort and 1,024 MiB HP spike abort) remain test conditions,
not newly implemented production sensors. Llama-specific stricter gates also
remain unchanged. No numeric host freshness guarantee is implemented here.

Required future regressions: host-low/guest-high denial, stale/forged/cross-boot
observations, Stop/reset fencing, overlapping admission, cancellation and
owned-worker cleanup, no duplicate recovery or model dispatch, and admission
loss after decode. Until that transport and evidence exist, report host
readiness as unknown/HOLD in Docker; do not assert broad Windows protection.

## SysInfoCap and supported recovery limits

Read-only evidence has repeatedly shown multi-GiB transient SysInfoCap
allocations followed by low usage with the same observed PID. Cause and any
relation to individual inventory calls are not established. Current service
dependencies are rpcss/ProfSvc, with no registered dependents observed; this
does not prove all HP functional coupling. Preserve Automatic startup,
HPOmenCap and thermal/fan controls. No permanent service change is included.

The existing conditional graceful-restart approval remains subject to an
active spike, elevated execution and before/after OMEN checks. It is not an
automatic retry policy or proof that restart fixes recurrence. This task's
diagnostics are non-elevated, and no restart was performed.

PDF extraction has no durable payload journal. It deliberately rejects a
Task 13 recovery context before spawning, without changing model budgets or
dispatching again. Ordinary explicit new reads may run again; no claim of
exactly-once durable PDF recovery is made. Client network disconnection alone
does not currently cancel parsing; owner Stop and bounded timeout do. A
future disconnected-client hook needs separate scoped acceptance.
