# Shared editable artifact increment

Base: merged master `0f4c8b4b`. Owner authorises source implementation only.

One versioned document schema reuses Library, Task13 execution/composition,
report-preview escaping, verified mathematics/decimal receipts and Atlas scientific
records. No new database, scheduler, editor framework, dependencies or provider.

Input is one JSON string <=4000 UTF8 bytes: `report` (existing title/narrative/
columns/rows), optional `mathematics` (one existing operator request, or null),
`citations` (<=4 distinct selected Atlas evidence IDs and content SHA256).
Report <=10 rows/8 columns. Cells may use existing decimal receipts or
`{"math_index":0}` to select a scalar/vector component of the single verified
math output. Original per-primitive precision/rounding/limits remain unchanged.
All produced representations together <=256KiB; reject excess, never truncate.

Pure `artifact_preview` produces an editable canonical JSON source plus existing
Markdown/CSV previews and provenance. Citation requests stay explicitly unverified
until export. Composition accepts only existing bounded string projections and
revalidates upstream math/preview receipts through the unchanged Task13 host.
The file-writing/database-aware export is deliberately NOT a composable source or
target. Hand the bounded source to a separate explicit confirmed export run;
the existing ban on DB-verifier/write tools in composed graphs is retained.
This increment is a registry/service workflow using existing authenticated tools
and Library downloads, not a new GUI editor or a deployed user interface.

Explicit `artifact_export` rerenders and verifies, checks file_write/file_read and
confirmation through the existing tool host, validates selected active Atlas
scientific records against their original Library source and page quote, then
exports json/md/csv using a fixed content-addressed filename under attachments.
Citation validation means original-source/quote correspondence; never scientific
truth, inference endorsement, independent review or online freshness.

Library metadata preserves source document, revisions, arithmetic and citation
provenance and content hashes. Export ID is content/format-bound, never caller path.
Exclusive file creation never overwrites. Existing exact file/row can reconcile
an interrupted explicit retry; partial, conflicting, linked or drifted artifacts
fail closed. Task13 export is NOT automatic-write-replay-safe. No exactly-once
cross-filesystem/SQLite transaction claim. Cooperative deadlines and private
application-controlled storage are required; no hostile-local-OS race guarantee.

Acceptance: deterministic source edits create distinct immutable exports; all three
formats downloadable through authenticated Library; fake/rehashed arithmetic,
receipt tampering, stale/mismatched citation, traversal/link, denied permissions,
cancel/deadline and interrupted persistence fail safely. Verify original domain
records unchanged; synthetic fixtures only. No private records in test evidence.

Deferred: rich WYSIWYG/Office/PDF formats, arbitrary imported documents, native
application automation, general citation discovery, claim entailment, remote/mobile
activation, packaging and all previous Task14/design/advanced-maths gates.
Rollback: remove additive adapter/ToolSpecs and new guarded Library branch/helper
option; retain original tools and private exported files/Library history. Never
delete user artifacts as part of source rollback. Independent local review must
remain distinct from historical external GAUGE HOLD.

## Using the existing local authenticated workflow

Supply this synthetic editable source as the `artifact_json` string:

```json
{"report":{"title":"Example","narrative":"Supplied assumptions, not verified claims.","columns":["Quantity","Value"],"rows":[["total",{"math_index":0}]]},"mathematics":{"operation":"dot","left_json":"[\"2\",\"3\"]","right_json":"[\"4\",\"5\"]"},"citations":[]}
```

Use existing authenticated `POST /api/tools/artifact_preview/run` with
`{"input":{"artifact_json":"<source JSON string>"},"confirm":true}`.
Inspect `output_json`: exact dot result is `23.000000`, attached full mathematics
receipt and selected cell coordinates preserve proof provenance. Claims remain
supplied/unverified. The editable source is `output_json.artifact_json`.
For text-only documents use `mathematics:null` and ordinary string cells.

After explicit owner confirmation, use `POST /api/tools/artifact_export/run`
with `input.artifact_json` equal to that selected source and `input.format` one of
`json`, `md`, `csv`, plus `confirm:true`. Existing authentication/client-header and
Permission Center rules apply. JSON contains the editable source, generated
representations and full provenance; Markdown/CSV are derived editable views and
their Library metadata retains the same full bundle. Retrieve only by returned
Library ID through existing authenticated download; never accept a destination path.

To cite already-retrieved evidence, supply `citations` entries containing the
selected Atlas evidence `evidence_id` and SHA256 of its exact UTF8 content. Export
requires the scientific research feature already enabled, active same-case source
and evidence, matching Library metadata/path, bounded intact cached original
PDF/metadata and an exact original page-quote match. No online retrieval happens.
Editing an exported view externally does not update its receipt: re-preview/export
the edited source for a fresh identity. Existing exports are never overwritten.

## Verification and remaining gates

Targeted regression:349passed194.31s across new artifact/report/mathematics/decimal/
composition/execution/legacy isolation/registry/Library files. Independent review
found citation preflight needed binding to the actual selected Library row before
the existing parser. Minimal repair added exact source/path/metadata checks and
3 denial regressions; final artifact-only run71passed68.49s. Counts overlap; no
full-suite or hosted-CI claim. All281unchanged prior regression cases reused.
Scoped Ruff/diff/scanner pass evidence is recorded in ACTIVE_TASK and protected
Task15/editable-artifacts. Final separate local review verdict follows there.
No application deployment, physical-device or native editor roundtrip acceptance.
