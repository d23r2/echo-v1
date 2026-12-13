# Bounded CAD application control

This increment adds one named registry adapter, `autocad_dxf_roundtrip`. It reuses
`rectangle_cad_preview`, decimal receipts, ToolRun, Task13 skill execution and the
Evaluation Lab. It is not an arbitrary shell, desktop-control or document-opening
interface. No new dependencies, providers, models or application deployment.

## Installed interface assessment

The local host has Inventor2024 and AutoCAD2024, including Core Console
24.3.152.0. Both COM application registrations exist. Prefer Core Console for this
bounded increment because it starts a separately owned process and does not attach
to an existing drawing/session. Inventor COM/GUI control and native certification
remain deferred. The Autodesk Authenticode signature was valid at inspection;
the exact installed console SHA256 is pinned in the adapter. A changed executable
requires renewed review, not automatic trust of an arbitrary configured path.

The installed console prints `/i <input dwg>`, `/s <script>`, `/l <language>` and
`/isolate <userid> <userDataFolder>`. Autodesk's
[Core Console training](https://blog.autodesk.io/wp-content/uploads/2025/09/APS-Training-AutoCAD-Automation-1.pdf)
also documents that interface. This is a local installed interface, not a cloud
automation service or an entitlement to activate a licence.

## Contract and authority

Only `cad_json` with the existing exact `width_mm`/`height_mm` grammar is accepted:
positive decimal strings, at most six fractional digits, at most10000mm per side.
No caller-supplied filename, directory, executable, script, expression or existing
document is accepted. The preview's pinned source and arithmetic are verified.
A pinned factory `acadiso.dwt` is copied into the exclusive reservation. A fixed
bootstrap script creates the verified rectangle with numeric-only coordinates and
exports a native DXF. A second owned Core Console imports that DXF and exports the
roundtrip DXF. Each script uses an absolute quoted adapter-owned path; callers
cannot supply commands or paths. The preview/arithmetic contract is unchanged.
The receipt binds the template hash, generated native input bytes, output bytes
and exactly two sequential native invocations.

Native execution is high risk, explicitly confirmed, with fresh code-execution
and file-write permission checks. The handler requires the trusted current ToolRun
context; direct unscoped service invocation is denied. Permissions and plan status
are rechecked while polling and before accepting output. Existing authenticated
API/registry access remains the entry point; no new unauthenticated endpoint.

Each ToolRun has a new exclusive UUID directory under the configured attachments
root, never a caller path. Reparse/symlink/hardlink redirection is rejected. Existing
directories are ambiguous and never overwritten. Native profiles/output remain in
that synthetic reservation; they are not exported, committed or exposed in receipts.
AutoCAD may populate its isolated user-data cache. `/isolate` is application-level
data separation, **not an OS sandbox or proof that vendor code cannot read user
settings, load installed components, perform licensing/network activity or write
other vendor-managed temporary files**. Do not supply private CAD or Echo data.

## Budgets, cancellation and recovery

Admission requires4GiB available physical RAM. A Windows Job Object receives the
suspended child before its first instruction: kill-on-close, at most4processes and
2GiB committed job memory. If assignment fails, the suspended process is terminated.
Only that owned job/descendants are terminated; no desktop PID or unrelated process
is attached. Polling enforces the shorter of the inherited execution deadline and
90seconds shared across both stages; permission revocation, plan cancellation, output overflow or exception
closes the job. The workspace is monitored at64MiB, with a2MiB bounded DXF read.
Console output goes to a private per-stage `console.log`, capped by polling and
never returned in API receipts/errors. Only explicit null-input/log handles are
inherited; parent inheritability is reset immediately after creation. A setup
failure before Job assignment also terminates the owned suspended process and
closes its thread/file handles. The directory monitor is not an atomic disk quota; vendor files outside it are not
covered. No settings, fan controls, Docker/WSL or Ollama limits are changed.

The adapter is model-free, non-cacheable, durable and **not replay-safe**. Existing
Task13 reservations account for tool attempts; zero model calls do not enlarge or
clamp an outer model budget. Verified completed output can reconcile without native
redispatch. Running/failed/unknown side effects require owner resolution; do not
infer that a timeout means nothing happened or automatically retry a new directory.
Persisted verified evidence is authoritative only while source, executable, file,
receipt, input, permissions and trusted ToolRun identity still match.

The registry's new optional run binding accepts a trusted run identity during
initial execution. Existing Task13 recovery supplies the actual attached input and
output attribute objects; their unique owning ORM ToolRun establishes the expected
identity independently of the receipt's run_id. Copied/unattached receipts require
an explicit trusted identity. Legacy tools default to no run binding. Task13's
existing verifier body, composed revision and pure-tool revisions are preserved;
only the new adapter's tool revision includes this extra binding requirement.
No live manifests, application settings or data have been migrated or modified.

## Verified postconditions and limits

Success requires a real native exported ASCII DXF, unique section framing with one
terminal EOF and exactly one ENTITIES section,
millimetre units, exactly one closed four-vertex LWPOLYLINE, no widths/bulges/
elevation/thickness, standard XY extrusion, and vertices within0.000001mm of the
independently recomputed preview. X/Y ordering is checked per vertex. Numeric
lexemes are limited to36characters,12integer/16fraction digits and2exponent digits
before rational conversion; parsing checks inherited deadlines. This is a bounded
geometry/section checker, not a complete validator of every native DXF metadata
object. Recovery rechecks file-write permission as well as the registry authority.
A receipt binds the source revisions, synthetic
preview, pinned executable, actual output bytes and trusted ToolRun. Rehashed wrong
geometry or cross-run substitution is rejected. A checksum alone is not verification.
The receipt conveys no structural/manufacturing/design certification.

Evaluation Lab's opt-in `include_cad_application=True` runs deterministic contract
and geometry-tampering checks only. Its result explicitly says native acceptance
is separate. Ordinary tests use synthetic native doubles, never installed CAD.

## Bounded native acceptance — 13 December 2026

Root cause was the lightweight preview DXF's incomplete native database structure,
initially reported as missing LWPOLYLINE handle/ErrorStatus53. Captured console
output established missing ownership/symbol-table/default/dictionary metadata too.
An absolute-input-path diagnostic did not repair that failure. Handwritten native
metadata attempts are retained as failed evidence and are absent from the final
implementation. The installed native serializer now supplies those structures via
the pinned blank template. Other confirmed command defects were relative script
lookup (`operation.scr` not found) and declining the final discard prompt. The
fixed script now uses an absolute path and `_Y` only for its owned synthetic document.
No licences, installations, security controls or desktop sessions were changed.

Final adapter revision `ca5a9f56cbd15db0d1281443f613d780d56deb8470a259b608e275e296f0dbfc`:

- Native16: real Task13 run for3.25mm×2.5mm completed in2.375s, two native invocations,
  one reserved tool attempt, zero model attempts; outer model budget stayed3.
- Native17: real12.5mm×4mm roundtrip completed in2.328s; two native invocations.
- Independent exact rational checks of both input and reopened/exported DXFs found
  the expected four closed vertices. Areas/perimeters were8.125mm²/11.5mm and
  50mm²/33mm respectively, with no coordinate deviation in these fixtures.
- Fresh-process recovery of native16 completed using the same ToolRun/reservation
  and validated files with native dispatch forbidden: zero redispatches.
- Native18 cancelled the isolated Plan after AutoCAD's heartbeat while the owned
  process was running. Job cleanup confirmed process termination, no success receipt,
  and rejected subsequent resume; no additional ToolRun. Observed post-revocation
  delay was below the host timer's resolution in this final run (an earlier same-flow
  run measured0.016s). This is a local state/Job test, not a UI latency guarantee.
- Adapter seed remains disabled. Only isolated synthetic test databases enabled it.
  This passes the bounded installed-runtime gate, not deployment or general CAD/
  Inventor/design certification, unrestricted control or whole Task15 acceptance.

The57-check adapter run passed25.16s. Final cleanup changes were checked with3
focused passes4.86s (two overlap the57; one new failure-path case). Prior unchanged
registry/Task13/composition/Evaluation Lab evidence is reused, not added as unique
new tests. The missing bootstrap/main folder distinction in one adapted tampering
fixture was repaired without weakening its negative assertion. No full suite,
frontend build or unrelated audit was repeated. Independent affected-diff review
and final preservation bindings are recorded in the canonical task and protected
`D:/EchoSecureBackups/Task15ApplicationControl` evidence. Vendor application-level
isolation is still not an OS-wide network/file sandbox. A hard host failure between
process creation and Job assignment can require manual inspection of an ambiguous
reservation; no automatic redispatch is permitted.

## Historical failed native evidence (superseded for bounded acceptance)

One isolated synthetic12.5mm×4mm operation was attempted through the real registry,
confirmed in an isolated database with private/live databases untouched. It failed
in0.875seconds, returned no receipt and produced no exported DXF. A synthetic
profile cache was populated. No remaining AutoCAD/Inventor process was observed;
about7.2GiB RAM remained available. No native retry, installation, licence activation,
security weakening or desktop CAD attachment followed. The exact failure stage/
native exit reason is not established by the safe generic error; old timestamps in
copied vendor logs are not proof of a current runtime cause.

Earlier, an interface-help probe entered the console prompt and needed its15second
bound; no CAD roundtrip was established by that probe. Its temporary cleanup first
encountered a transient lock; subsequent inspection found no CAD process remaining.
These outcomes must remain separate from passing synthetic tests. Native roundtrip,
licence/startup compatibility and real CAD cancellation acceptance remain pending.
Evidence stays protected under `D:/EchoSecureBackups/Task15ApplicationControl`.

## Rollback and next acceptance gate

Keep this capability disabled pending separately authorised activation/deployment. Bounded native acceptance above does not itself enable it. Rollback only this increment's
adapter/registry/Task13/Evaluation Lab/test/doc changes in the isolated worktree;
preserve private changes and all protected evidence. No schema migration exists.
Retain ambiguous reservation directories for owner inspection; do not automatically
delete or replay them. Any future version/template/hardware acceptance must use fresh explicit authority
and an isolated synthetic reservation. Preserve failed and successful evidence; do
not infer acceptance of another CAD version, Inventor, private drawings or UI flows.
