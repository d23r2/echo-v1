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

## Implemented host/guest boundary

Native Windows retains GlobalMemoryStatusEx. Detected Docker, Podman and WSL
require host telemetry even if HOST_RESOURCE_REQUIRED is false; other VMs must
explicitly set it true. Linux admission uses the smaller of host and guest RAM.
The existing 4,096 MiB floor and all stricter gates remain unchanged. Unavailable,
malformed, stale, future, rollback or writable telemetry fails closed with no
VM-only fallback. Existing media polling rechecks this boundary during work.

The operator supplies HOST_RESOURCE_SNAPSHOT_PATH and
HOST_RESOURCE_PUBLISHER_SESSION through existing Settings. The snapshot file
must be a regular file on a read-only mount, checked on its opened descriptor;
symlink paths are rejected. JSON is limited to 2,048 bytes, exact typed fields,
a pinned publisher session/PID, advancing sequence for changed observations, and
nondecreasing uptime/wall timestamps.
Observations expire after 2,000 ms; at most 500 ms future skew is tolerated.
Repeated fresh identical observations are valid measurements, not new dispatch
permissions; local monotonic expiry prevents extending the same observation by
clock rollback. Publisher restart requires an explicit new session binding.

scripts/publish_host_resources.ps1 is a manual bounded Windows producer using
GlobalMemoryStatusEx and GetTickCount64, atomic JSON replacement, and a new
owner/SYSTEM/Administrators-only output directory. It rejects untrusted write,
delete-child and permission-change grants on the immediate parent. Operators
must select a trusted local ancestry without replaceable ancestors or reparse
points; the script does not establish that broader machine trust automatically.
The session identifier is public provenance, not a credential. The transport
trust is host ACL plus an operator-configured read-only mount, not cryptographic
attestation or protection from malicious administrators/the same account.

Example preparation, not an activated schedule or deployment:

```powershell
.\scripts\publish_host_resources.ps1 -OutputDirectory '<trusted-new-local-directory>' -Samples 60
```

Pin the emitted session and read-only directory mount before explicitly approving
any deployment. Stopping the producer leaves an observation that expires closed;
restarting it needs a new pin. No background service, startup entry, listener,
network exposure or production configuration is installed by this change.
Without the approved mount/configuration, container media paths intentionally
deny work. Rollback source to the prior reviewed PDF layer; operational rollback
must keep semantic vision disabled and retain existing independent host gates.

## Limits and retained prerequisites

This is host RAM admission, not a memory reservation or GPU/thermal attestation.
The process-local media slot and existing execution ownership/Stop/deadline checks
remain; there is no new execution grant, budget reset, automatic retry, durable
payload journal or global concurrency manager. Native parser OS limits and existing
memory floor bound admitted work; unrelated Windows allocations can still race it.

The earlier design's execution-bound boot attestation, cross-process demand
reservation and GPU/thermal telemetry are retained prerequisites for broader
runtime activation, not claimed as implemented. Session rotation and observed
uptime rollback reject ordinary publisher/boot changes; they do not independently
attest host boot after backend restart with a hostile clock/source. Existing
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
