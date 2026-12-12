# Task15 Phase05 — reproducible DC scenario report

Owner-approved bounded local implementation against merged master
`ae94393a5e63d2ef31b944afecbdfecf30920e4e`. No commit, push, dependencies,
acquisitions, external provider calls, deployment or later-phase implementation.

## Capability gaps and selection under LEIA

| Area | Existing capability | Remaining gap / disposition |
| --- | --- | --- |
| Mathematics | Phase01 bounded decimal operations, independent rational replay; Phase04 finite exact-prefix conversions/DC power | No general symbolic algebra, roots, optimisation, statistical inference or validated arbitrary numerical algorithms. Defer; each needs separate semantics, error bounds and review. SymPy/Pint remain conditional candidates, no acquisition justified here. |
| Simulation | `simulation_engine.py` supplies bounded qualitative graph/text scenarios, explicitly forecasts/estimates | No verified quantitative parameter-sweep-to-document path. Compose existing numerical tools for one ideal DC formula; do not replace qualitative simulation or create new scenario persistence. General time integration, stochastic models and uncertainty calibration remain unimplemented. |
| Documents | Phase02 safe supplied-text Markdown/CSV previews with verified decimal cells; existing Library/export paths serve separate purposes | No checked engineering-scenario report composition. Reuse preview unchanged and bind its meaning to numeric scenarios. DOCX/PDF/Library file export, cited technical documents and automatic retrieval stay deferred. |

The smallest useful bridge is a reproducible **ideal DC power sweep report**:
one voltage and at most eight explicit currents, each P=V*I. This converts existing
verified calculations into a comparative editable table without new numerical
methods, filesystem permissions, libraries or a simulator framework. It is not a
general sensitivity derivative, empirical prediction, optimisation or certification.
Advanced maths/physical modelling/export remain canonical requirements, not removed.
Eight is a scoped implementation bound chosen to reuse Phase02's existing maximum
eight verified calculation cells, not a constitutional or physical limit.

## Contract dc-sweep-report/1

Outer exact object: `{"scenario_json":"<JSON>"}`. At most2048UTF8bytes and
codepoints checked before JSON parsing. Inner object has exactly `title`, `voltage`,
`currents`: title1–80characters, voltage a decimal string <=20characters, currents
a list of1–8decimal strings <=20characters each. Numeric grammar/12integer and
6fraction limits are enforced by unchanged Phase04/01. Case-sensitive units fixed:
voltage in V, current in A, result in W. Signs/duplicate currents/order preserved.
No inferred units, expressions, automatic ranges, callbacks, paths or extra fields.
Duplicate JSON fields, malformed/deep JSON, invalid UTF8 and wrong types rejected.
Phase02 title validation rejects blank/control/bidi/surrogate content and renders
accepted supplied text inertly. No truncation or partial-success report.

```json
{"scenario_json":"{\"title\":\"Synthetic DC sweep\",\"voltage\":\"12.5\",\"currents\":[\"0.2\",\"-1\",\"0.000001\"]}"}
```

Each scenario uses one Phase04/01 multiplication, fixed64precision/6scale/half-even,
with numeric loss/digit discard reported as distinct flags. No aggregate or
intermediate-rounded input substitution. Display columns: Scenario, Current(A),
Power(W), Inexact, Rounded. Current strings are supplied text with CSVformula
mitigation; power cells embed verified Phase01 receipts, including negative values.
Markdown literal-span and CSV safeguards remain Phase02's responsibility.

Narrative states ideal DC assumption and unverified supplied measurements; no
calibrated confidence, error bar, source citation or physical operating validation.
Signed P uses V*I sign convention; no AC/RMS, power-factor, efficiency, electrical
protection, thermal or structural sizing inference. Small results can round to zero.
Numeric correctness never implies input correctness or design certification.

## Shared execution, receipts and verification

One `dc_sweep_report` ToolSpec, existing `code_execution` permission plus explicit
confirmation. Durable/replay_safe, model_free, cacheoff. One host attempt includes
at most eight bounded pure calculations and one preview. Subcomputations are
receipt entries, not hidden provider calls or separately budgeted tool dispatches.
All physical model calls remain0. Existing ToolRun/SkillPattern/Plan/Task13 persist
the envelope, avoiding a new simulation/run/caching store. Deadline checks between
scenarios/rendering and existing post-verification checks retain the original
deadline. No hard process preemption or general physical-device replay claim.

Receipt binds parsed lexical inputs, fixed policy, ordered complete scenario
receipts, report receipt, existing dependency pins, implementation revision and
canonical input/output hashes. Source pin covers LF-normalised adapter and fixed
Phase01/02/04 pins. Verify actual dependency source pins before work; do not
automatically approve a recomputed source. Existing tools/revisions stay unchanged.
No user-supplied receipt or source revision is trusted as configuration.

Verifier independently replays every ordered Phase04 arithmetic receipt using the
existing rational oracle, reconstructs exact report input from validated inputs and
scenarios, verifies Phase02 rendering, then reconstructs the entire outer receipt.
Wrong/reordered/missing/extra scenarios, relabelled units, rehashed arithmetic,
report/provenance/flags/policy/revision forgeries fail. Maximum canonical output
32768bytes; excess rejected. A later invalid scenario produces failed host status
with no partial success output/hash. Fixed safe errors never echo malformed input.
Hashes are integrity relative to trusted records, not signatures or proof against
a compromised Python runtime. Source reads only check host provenance.

Existing fresh permission, source revision, confirmation, cumulative attempt/model
budgets, original deadlines, cancellation, leases and recovery apply unchanged.
No live SkillPattern rows, permissions or user data are created by source work.
Optional existing executable skill configuration (not automatically installed):

```json
{"version":1,"steps":[{"key":"sweep","tool":"dc_sweep_report","inputs":{"scenario_json":{"$param":"scenario_json"}},"max_attempts":1}]}
```

Submit `scenario_json` through existing authenticated skill-run interfaces, approve
and confirm using existing controls. No new endpoint, client UI, export or remote
access. Output Markdown/CSV strings are editable previews, not saved files.

## Verification, limitations and rollback

Synthetic golden table/flags, exact rational maximum sweep, one/eight input limits,
order/duplicates, malformed/oversized/Unicode inputs, nested forgeries and source
pins; reused renderer injection safeguards, ambient isolation/concurrency/effect
denial; real isolated registry/SQL host confirmation/permission/disabled tool,
zero physical dispatch, deadline/cancellation, attempt admission, recovery and
forged-handler checks. Run affected existing Phase01/02/04 and skill/recovery
regressions once, scoped lint/diff/scanner, then independent local review. Exact
commands/results in ACTIVE_TASK; protected logs/snapshot outside Git. No frontend
changes, full suite, hosted/live results or external validation claimed.

Rollback removes only adapter/tests/PLAN and additive registry pin/wrappers/spec;
retain prior modules, receipts, unrelated/private changes and workflow history.
No migration, new dependency or live configuration to undo. If activated later,
disable the tool through existing permissions before removing source; never replay
old receipts under a changed revision. Constitution/LEIA,12R13/cloud-disabled/
loopback, all Task14 and design-certification/citation/export/general-maths and
simulation prerequisites stay pending. Stop before commit or next phase.
