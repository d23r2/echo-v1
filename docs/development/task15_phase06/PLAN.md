# Task15 Phase06 — bounded rectangle CAD preview

Owner-approved source implementation against master
`7a04da525e6c6aa3e7d167ad48035d58b921b023`. No commit, push, acquisitions,
external calls, application activation, deployment or later-phase work.

## Assessment and smallest useful extension

Reuse existing [Task15 assessment](../TASK15_CAPABILITY_ASSESSMENT.md) and verified
Phases01–05. Phase01 supplies arithmetic/replay, Phase04 dimensional receipts,
Phase05 scenario reports, Phase02 safe document previews and Task13 run/recovery.
No native Inventor/FreeCAD/CAD adapter found in backend or scripts. No new general
scan of user projects, engineering files, model weights or private documents.

Read-only installed-program and explicit vendor executable metadata on12December2026
confirm Inventor Professional2024.2 (`Inventor.exe`28.20.27200.0000) and AutoCAD2024.1.2
(`acad.exe`R24.3.152.0.0; `accoreconsole.exe`24.3.152.0.0). No application launched,
COM object attached/created, document list read or licence credentials/state inspected.
Installed files do not establish entitlement, runtime readiness or API compatibility.
Existing tools should be reused later; FreeCAD remains conditional, no replacement
or acquisition needed for this finite sketch gap. No Autodesk/other network request.

| Candidate | Value and boundary | Disposition |
| --- | --- | --- |
| Native Inventor model automation | Useful but effectful: session/document/units/target identity, permission, preview/rollback, licensing and unknown-outcome recovery need acceptance first | Deferred; installation is not a verified Echo capability |
| General CAD kernel/FEA/constraint solver | Large unsupported modelling/validation scope, potential new dependency and no demonstrated need for this primitive | Defer; no acquisitions |
| Bounded rectangular sketch candidate | Reproducible geometry plus verified quantities, inspectable DXF string for later isolated import | Selected; no file or application effects |

This primitive is a deterministic preparation step for installed CAD, not native
Inventor control, a solid plate, BOM, physical simulation, manufacturing instruction,
validated interoperability or design certification. Previous requirements remain.

## Contract rectangle-cad-preview/1

Exact outer object `{"cad_json":"<JSON>"}`, at most1024UTF8bytes/codepoints before
parsing. Inner exact keys `width_mm`, `height_mm`, string dimensions. Positive decimal
literals: zero or1–6integer digits (no leading zeros), optional1–6fraction digits,
<=13characters, nonzero. Thus minimum0.000001mm and maximum999999.999999mm. Signs,
floats/exponents/Unicode digits/whitespace/nonfinite/zero/extra keys/units/expressions/
file paths are rejected. Duplicate/malformed/deep JSON and invalidUTF8 fail safely.
These are scoped admission limits, not physical appropriateness/operating limits.

```json
{"cad_json":"{\"width_mm\":\"12.5\",\"height_mm\":\"4\"}"}
```

Exact origin(0,0), XYplane, millimetres, axis-aligned counterclockwise rectangle:
(0,0),(width,0),(width,height),(0,height), closed. Six-place lexical coordinates
preserve input exactly. No arbitrary entities/layers, comments/text or callbacks.

Existing decimal-l0/1 operations, unchanged64precision/6scale/half-even policy:
1. Area = width*height, mm2.
2. Sum = width+height, mm.
3. Perimeter = sum*2, mm.

Sum is exact for admitted dimensions; its seven-integer/sixfraction maximum remains
within Phase01 input grammar, so no intermediate precision loss. Area may round,
including tiny positive rectangles displaying0.000000mm2; exact geometry is not
collapsed to the rounded area. Inexact/Rounded flags remain distinct and come from
respective existing receipts. No unsupported uncertainty/physical-validity inference.

DXF candidate is ASCII LF text using a fixed R2000/AC1015 header, `$INSUNITS`4(mm),
one closed LWPOLYLINE (four vertices) on layer0 and EOF. No path, active script,
block, embedded object, external reference, XDATA or user text can be injected.
This project's independent parser checks this fixed grammar/coordinates, not the
full DXF standard. **Native AutoCAD/Inventor import acceptance remains pending**:
the receipt explicitly sets `native_import_verified=false`. No compatibility claim
is inferred from version strings or synthetic parsing. Table/block/default semantics
may require future exporter adaptation after controlled importer evidence.

## Execution and provenance

New `rectangle_cad_preview` ToolSpec reuses `code_execution`, explicit confirmation,
zero-model execution, Task13 attempts/leases/idempotency, original deadlines and
fresh permission/recovery checks. Cacheoff; no shared host changes, new store,
provider calls, live SkillPattern registration or permission change. One host
attempt contains exactly three bounded pure arithmetic operations; no subtool calls.
Cooperative deadline checks between operations plus existing post-verification host
checks; no hard preemption or native/physical operation replay claim.

Receipt binds lexical request, exact vertices, closed state, unit/model policy,
area/perimeter quantities/flags, all three ordered arithmetic receipts, DXF text/
SHA256, fixed source revision and canonical input/receipt hashes. Host pin covers
LFnormalised adapter source plus unchanged reviewed decimal source pin. Actual
helper pin checked before work; a newly computed fingerprint never approves code.

Semantic verifier independently replays each ordered arithmetic receipt through
Phase01's rational oracle, binds the sum into the perimeter operation, regenerates
exact geometry/DXF and compares complete receipt. Rehashed false calculations,
changed vertices/closure/units/text/flags/certification labels fail. No checksum-only
trust. Canonical output <=8192bytes, reject excess; no truncation. Hashes are integrity
checks relative to trusted records, not signatures/runtime-compromise protection.
Host provenance source reads do not grant access to user files.

Optional existing executable skill configuration, not installed automatically:

```json
{"version":1,"steps":[{"key":"sketch","tool":"rectangle_cad_preview","inputs":{"cad_json":{"$param":"cad_json"}},"max_attempts":1}]}
```

Use existing authenticated skill-run/confirmation controls with `cad_json` string.
No endpoint/client/application adapter is added. Output is editable candidate text,
not a saved file; no file-library registration or export approval follows.

## Verification, deferred acceptance and rollback

Test fixed DXF grammar/geometry, independent shoelace area and rational rounding,
perimeter/max/min/ties/flags, strict bounds/Unicode/duplicate/expression injection,
fully rehashed receipts/geometry/text, helper pins, ambient/concurrent/effect denial.
Use actual isolated registry/SQL/Task13 for permission/confirmation/zero model budget,
original deadlines/cancellation/attempt admission/recovery/forged handler. Targeted
existing decimal/registry/skill/recovery regressions; reuse unchanged Phase02/04/05
evidence narrowly. Scoped lint/diff/scanner and independent local review. Exact
commands/results/protected snapshot in ACTIVE_TASK. No full-suite/frontend/hosted/
live CAD results claimed. No frontend changes, so build gate inapplicable here.

Next native acceptance needs separate owner-controlled isolated synthetic import,
licensing/runtime readiness and no private document/session interference; inspect
closedness/vertex counts/coordinate scale/area/bounds and roundtrip before changing
`native_import_verified` or adding native operations. No automatic run/retry now.
Design certification, solid features, engineering analysis, general mathematics,
citations/file export and all Task14/12R13 deferred gates remain pending.

Rollback removes only adapter/test/PLAN and additive registry pin/wrappers/spec;
preserve original modules, workflow history, receipts and private changes. No
dependency/migration/live setting/data to undo. If later activated, disable through
existing permissions before removal; no old-revision silent replay. Constitution,
LEIA/cloud-disabled/loopback and12R13 invariants remain. Stop before publication.
