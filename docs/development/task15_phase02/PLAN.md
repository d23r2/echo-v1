# Task15 Phase02 — deterministic Markdown/CSV preview

Owner-approved isolated increment at master `dbc6f7f1`. No dependency, provider,
runtime setting, frontend, export/save or file-access capability is added.
Use existing registry `report_preview`, Task13 skill/plan/run records and Phase01
canonical JSON/arithmetic receipt verification. Existing Library registration is
for files; previews do not create files, Library rows or a competing store.
Scientific dossiers stay in the existing Atlas research system; this formatter
does not fetch their content or certify supplied prose. No general document engine.

## Contract: report-preview/1

Tool input is exactly `{"report_json": "<JSON object>"}` so the existing string
parameter SkillSpec can pass it without extending workflow schemas or chaining.
The UTF-8 JSON string is at most32768bytes/codepoints before parsing. Duplicate
JSON keys at any depth, malformed/deep JSON, unknown fields and invalid types fail
closed with fixed safe errors. No request data in errors. No silent truncation.

Decoded keys are exactly `title`, `narrative`, `columns`, `rows`:

- title: nonblank string, at most120codepoints.
- narrative: string, at most2000codepoints; explicitly unverified supplied text.
- columns:1–8 distinct nonblank strings, at most80codepoints each.
- rows:0–50 lists, exact column width. A cell is either a string of at most256
  codepoints or exactly `{"calculation": <complete decimal-l0/1 receipt>}`.
- At most8 calculation cells. Reverify each with existing Phase01 semantic replay
  and fixed approved decimal revision. No automatic lookup by run/memory/file ID.
- Text permits LF/tab; other Unicode category-C characters (including CR, controls,
  bidi formatting, zero-width formatting and surrogate/private-use codes) fail.

These are bounded implementation limits for this increment, not invented global
or constitutional thresholds. No resource-intensive model or unbounded parsing.

Output: `contract`, `input_sha256`, `implementation_revision`, `policy`, `markdown`,
`csv`, `provenance`, `markdown_sha256`, `csv_sha256`, `receipt_sha256`.
Input hash binds canonical `{"contract":...,"request":<exact outer request>}`,
including lexical JSON differences. Receipt hash excludes only itself; canonical
JSON uses Phase01 sort_keys/ASCII/compact/noNaN UTF-8 rules. Format hashes cover
exact UTF-8 text. Source revision pins LF-normalised formatter bytes and the fixed
decimal revision; changes fail until explicitly reviewed/repinned. Hashes are
integrity checks against trusted host records, not signatures or truth evidence.
Output validation regenerates both formats and provenance and compares the exact
canonical receipt, rechecking embedded arithmetic; rehashed altered outputs fail.

Markdown: title, explicit trust notice, optional literal narrative, table and a
zero-based coordinate/hash list of verified arithmetic cells. Supplied values use
literal code spans with delimiters longer than any input backtick run. Pipe/LF/tab
are inert entities outside spans to preserve table structure. This also prevents
GFM's post-decoding email/www autolinks, unlike punctuation escaping alone. No active
raw links, HTML, image references or citation generation. Text remains unverified.
CSV: table only (no prose/title), quote-all UTF-8 text with LF record separators.
Untrusted text beginning with tab/LF or whitespace followed by `= + - @` gets an
apostrophe prefix, recorded in `csv_escaped_cells` (header row index-1). Verified
decimal results retain numeric minus signs. Round-trip reflects documented formula
neutralisation; CSV must not be described as lossless raw-text export in those cells.
Each format at most65536UTF-8 bytes; excess rejects with OUTPUT_LIMIT.

Citations, source IDs, Library paths, exports and bibliography inputs are unsupported
and rejected as unknown fields. Citation verification and artifact saving remain
future separately scoped work; arbitrary supplied prose is never citation evidence.
No private Atlas/Library data is retrieved or implicitly disclosed.

Example decoded report (pass its JSON serialization as `report_json` through the
existing tools or explicit skill parameter API, with confirmation):

```json
{"title":"Synthetic table","narrative":"Supplied text; not evidence.","columns":["Item","Value"],"rows":[["Sample","0.300000"]]}
```

That value remains unverified text. To mark arithmetic verified, replace its cell
with `{"calculation": <complete Phase01 receipt>}` explicitly; a bare numeric string,
caller assertion or rehashed forged receipt does not confer verification authority.
The tool returns editable text only. No new frontend view or download endpoint is
claimed; use the existing authenticated tool/skill JSON interfaces.

## Host authority, verification and rollback

Existing `code_execution` permission plus explicit confirmation required; live
permission settings unchanged. Tool is durable/replay-safe/model-free, cache off.
Existing zero-call scopes, inherited deadlines, fresh replay authority, cancellation,
attempt accounting and leases apply. No new recovery system; no OS preemption claim.
No new route: authenticated existing tool/skill APIs are the only execution surface.

Targeted checks cover strict bounds/shape/Unicode/duplicates, deterministic/CSV
round-trip output, Markdown/formula injection, fixed numeric evidence/rehashed
forgeries/pin mismatch, forbidden effects, zero-call dispatch, permissions,
deadlines and durable recovery/tamper/revocation/cancellation. Reuse existing
offline conftest and Python3.12 venv; run new report file and directly affected
registry/Phase01/skill/recovery files once, scoped Ruff/diff and existing scanner.
No frontend/build gate for this backend-only addition. Independent read-only
review follows actual command evidence. No commit/push/deployment authorised.

Rollback if directed: remove only report module/test/registration and this planning
increment. No schema migration, file export, data or live setting needs restoration.
Preserve Phase01 PASS/external historical HOLD and Task14 pending physical/runtime,
thermal, indicator, iPhone, packaging/deployment and dependency gates. Keep cloud
disabled, loopback containment, Constitution/LEIA and 12R/13 unchanged.
