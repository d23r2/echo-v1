# Host-aware native resource admission (source only; not deployed)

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

## Host/guest boundary and restart protocol

Native Windows retains GlobalMemoryStatusEx. Docker, Podman and WSL require
trusted host telemetry even when HOST_RESOURCE_REQUIRED=false; other VMs must
explicitly require it. Effective RAM is min(host, guest), with the existing
4,096 MiB floor and all stricter gates unchanged. No permissions, Stop revision,
execution budget or recovery record is changed by reading an observation.

Operator settings remain HOST_RESOURCE_SNAPSHOT_PATH and
HOST_RESOURCE_PUBLISHER_SESSION. The opened snapshot descriptor must be a regular
file on a read-only mount; relative/symlink, writable, missing, malformed, duplicate
snapshot fields and stale data deny. Maximum2,048bytes, age2,000ms/future500ms and
same-observation monotonic expiry are unchanged. Never use browser/model-supplied
telemetry, silently repin a publisher or fall back to VM-only headroom.

Bounded v1 remains available (Samples1..600, default60). Its session is per process,
and PID/sequence/uptime/wall rollback continues to deny; restart needs an explicit
new owner binding. Existing v1 fixtures/assertions are preserved.

Managed v2 is an explicit new enrollment: a NEW private directory creates one
stable pinned lifecycle identity, owner SID, approved publisher SHA256 and a
per-start generation journal. Snapshots add publisher_run and generation. A
same-identity v2 recovery requires strictly advanced generation and a different
run GUID, with fresh data and nondecreasing wall time. Sequence/uptime may reset
on that documented process/host-reboot transition; within a generation PID, run,
sequence, uptime and wall rollback deny. A v1/v2 switch under the same cached
identity denies. This is trusted-host restart provenance, not independent boot
attestation or a defence against malicious same-user/admin state rollback.

Generation is atomically persisted/flushed before any snapshot. Missing/corrupt
journal, wrong owner/version/source hash, unavailable lock or unsafe ACL/path
fails closed with no implicit reinitialization. Generation gaps from failed
starts are permissible; reuse/rollback is not. Private control JSON is generated
by the owner process, must not be edited by hand, and is not an external payload
interface; duplicate snapshot JSON is rejected by the consumer independently.

## Native lifecycle controls (not production deployment)

The existing publisher has explicit Initialize/Continuous/Inspect/Stop/Resume
modes. Root, observations and tools directories are protected for current owner,
SYSTEM and Administrators; untrusted file writes, UNC/reparse control/executable
paths are rejected. Operators must still verify trusted ancestor replacement
rights before activation. The public lifecycle GUID is provenance, not a secret.

```powershell
.\scripts\publish_host_resources.ps1 -OutputDirectory '<new-private-control-directory>' -Initialize
.\scripts\register_host_resources.ps1 -ControlDirectory '<private-control-directory>' -PlanOnly
# Only after independent PASS and separate production activation approval:
.\scripts\register_host_resources.ps1 -ControlDirectory '<private-control-directory>' -Register
```

Plan-only is the default. It stages a hash-checked frozen publisher and native
Task Scheduler XML but does not register/start a production task. Future action
uses existing Windows PowerShell5, the logged-on owner's InteractiveToken/Limited
principal, logon trigger, IgnoreNew, no wake/password and no execution time limit.
The recovery correction uses a frozen copy of the existing registration launcher
in `-Supervise` mode. It waits for the unchanged worker to exit, then permits at
most three worker restarts at60-second intervals per launcher invocation. The
counter never resets during an invocation. Outer scheduler retries are disabled
to prevent multiplied budgets. Availability gaps still deny; runtime acceptance
of this correction must be recorded separately from the earlier source PASS.
Telemetry can run on battery; the existing AC-only backup policy is untouched.
No Windows service, new framework, Python runtime dependency or network listener.
The launcher holds a separate exclusive lock throughout worker execution/backoff;
the existing publisher lock still prevents multiple writers. Removal requests
durable Stop and must acquire both locks before unregistering the owned task.
Stop is checked before each launch, after worker exit and throughout backoff. A
hung worker is not forcibly killed: removal times out and retains the task and
evidence. Both launcher and worker copies are hash-bound in the task ownership
description. Upgrades require removal with the matching old version, not an
overwrite of a different frozen launcher.

This introduces an additional persistent native process whose overhead must be
measured separately. Termination of the launcher itself is not self-recovering;
trusted telemetry may remain unavailable until a new owner logon/manual start.
That limitation requires explicit owner acceptance before operational approval;
neither child recovery nor source tests establish full boot/deployment readiness.
Actual reboot/logon/service-manager acceptance is separate from isolated direct
worker and plan validation; no unattended production recovery is claimed untested.

Continuous sampling uses native physical-memory APIs once per interval, without
CIM/model calls. An exclusive OS file handle prevents duplicate writers across
manual/scheduled starts and is released on crash. Explicit owner Stop atomically
persists a marker; worker checks it each interval, removes its initialized
lifecycle's observation lease under exclusive ownership and closes handles.
Cleanup may invalidate a prior crashed run's lease; duplicate lock denial cannot
remove the active writer's snapshot. Stop remains latched after retries/logon;
Resume takes the writer lock and does not itself start work.

```powershell
.\scripts\publish_host_resources.ps1 -OutputDirectory '<private-control-directory>' -Stop
# Once stopped, explicit owner resume plus explicit start, no automatic unstop:
.\scripts\publish_host_resources.ps1 -OutputDirectory '<private-control-directory>' -Resume
# Owner task may be explicitly started after activation; this is not a model run.
```

Mount ONLY the observations child directory read-only (not the individual file,
which is atomically replaced). Pin the initialized lifecycle GUID once. Do not
mount controls/tools, Docker socket, data or entire drives into the reader.
Existing backend data/auth/Whisper mounts, loopback ports, iPhone-only frontend
HTTPS and Funnel-disabled configuration stay untouched. Source/version upgrades
need a deliberately initialized new control directory and explicit binding;
never rewrite the old identity/journal or silently trust new code/session.

## Rollback and verification boundaries

```powershell
.\scripts\register_host_resources.ps1 -ControlDirectory '<private-control-directory>' -Remove
```

Only the exact SID/principal/description/execute/args/cwd-owned task may change.
Scheduler lookup errors fail before staging or mutation; absence must come from
a successful query. Remove durably requests Stop, waits for writer lock release,
then unregisters only that owned task. It preserves identity/journal/tools and
stop latch; it does not delete data or force-kill a hung process. If shutdown or
ownership verification fails, report failure and retain the task/control evidence.
Use the old frozen publisher explicitly when rolling back a different source
version. Never remove the host boundary and resume guest-only native admission.

Isolated verification requires real >10minute operation (660seconds), advancing
observations, bounded resource overhead, duplicate denial, clean Stop, crash/
restart same-pin/new-generation recovery, missing/stale/unsafe input denial and
owned rollback. A native simulated host-low case must not consume actual RAM.
Observer read retries, when used to tolerate native atomic-replacement open races,
are bounded below freshness; the real consumer still denies every unavailable
read immediately. Keep failed/superseded runs and bind final source/evidence.
No production activation, model inference or broadened permissions during tests.

## Limits and retained prerequisites

This is host RAM admission, not a memory reservation or GPU/thermal attestation.
The process-local media slot and existing execution ownership/Stop/deadline checks
remain; there is no new execution grant, budget reset, model/tool retry, durable
payload journal or global concurrency manager. Native parser OS limits and existing
memory floor bound admitted work; unrelated Windows allocations can still race it.

The earlier design's execution-bound boot attestation, cross-process demand
reservation and GPU/thermal telemetry are retained prerequisites for broader
runtime activation, not claimed as implemented. v1 rejects PID/uptime rollback;
v2 permits its documented fresh, advanced-generation/new-run restart transition.
Neither independently attests host boot after backend restart with a hostile
clock/source. Existing
vision fixture thresholds (3,072 MiB free VRAM, 87 C thermal abort, 1,024 MiB HP
spike abort), stricter llama gates and manual resource readiness remain intact.
No semantic vision, OCR or model is activated here. Magnitude remains HOLD.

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

### Reversible HP mitigation recommendation

Latest bounded read observed the same SysInfoCap PID at about 14 MiB, with
HPSysInfoCap and HPOmenCap Automatic/Running. Existing service recovery already
restarts after crashes; adding a competing restart watchdog is unjustified.
A prior observed same-PID return from multi-GiB usage is not evidence of a crash.

Use the prior one-graceful-restart approval only during a freshly confirmed
spike, after the owner checks OMEN fan/thermal controls and saves active work.
An elevated operator must revalidate the exact service executable/PID and take
before/after RAM/service/OMEN observations. Restart only HPSysInfoCap once;
never stop HPOmenCap, rpcss or ProfSvc, change startup, or alter recovery actions.
If it fails to return Running, restore that service to Running and stop further
work for owner diagnosis. Confirm fan/thermal controls manually afterwards.
Do not claim sustained recovery without a subsequent passive observation window.
No restart occurred in this implementation; permanent mitigation remains unproven.

### Snapshot readers and Windows sharing

The isolated sustained observer is a concurrent Windows reader of `snapshot.json`.
A held read handle without delete-sharing can block the publisher's atomic replace;
the same fixture with delete-sharing permits replacement and retains a complete old
object for that reader. This reproduces a failure mechanism, not the identity of
the process holding the historical failed snapshot. The passive RAM monitor reads
native memory counters and its own status files, not the publisher snapshot.

Publication still uses a private temporary file and atomic replace/move, never an
in-place update. Only replacement/move sharing or lock violations (Win32 32/33)
receive short sleeps within one monotonic 100 ms retry window, started before the
temporary write. This bounds retries, not the duration of a synchronous OS call.
If contention persists, continuous mode skips that heartbeat without changing the
old bytes or timestamps. The next sampling tick takes a new native measurement.
Unchanged observations expire through the existing 2000 ms freshness checks; there
is no grace period or admission fallback. Bounded v1 reports contention as failure.

Contention/recovery messages are emitted only on state transitions. Other I/O
failures terminate closed with operation and Win32-code diagnostics; cleanup
failures retain the primary error rather than silently replacing its description.
Owner pins, generation/run checks, read-only mounts, clock skew and RAM floors are
unchanged. No model/tool retries or service settings are involved.

A noncooperating handle can also block physical removal at shutdown. That remains
an explicit limitation: do not claim clean removal while a file is held; release
isolated fixture handles before cleanup, and retain stale/missing denial evidence.
Windows native protocol fixtures simulate only the read-only mount flag; actual
Linux read-only lifecycle recovery remains a separate acceptance gate.
