# Task15 Phase03 — bounded reusable repository inspection

Owner-approved base `5f1a162e`; reuse ApprovedRepository, maintenance code access,
existing permissions, registry and Task13 SkillPattern/Plan/ToolRun records. No
new executor/store/dependency, provider, live registration/activation or source
disclosure. Phase01/02, Task14 deferrals, Constitution, LEIA and12R13 remain intact.

## Smallest missing executable interface

`repository_inspect` uses the existing authenticated tools/skills APIs. Explicit
confirmation and `supervised_maintenance_read_code` are mandatory; `file_read`
must also remain allowed. Existing supervised-maintenance/analysis flags, active
repository mode, enabled flag and approved branch apply. Runtime defaults are not
changed; a live unregistered/disabled repository remains unavailable.

Input is exactly `{"inspection_json":"<JSON>"}` (existing string SkillSpec):

1. Scope metadata: `{"mode":"scope","repository_id":"<registered ID>"}`.
   Returns current HEAD/branch and approval digest without reading source files.
   This metadata is not approval. Owner selects/binds it into the subsequent run.
2. Selected files: `{"mode":"files","repository_id":"<ID>","expected_head":"<40 lowercase hex>","approval_sha256":"<64 lowercase hex>","paths":["backend/tests/test_sample.py"]}`.
   At most16 explicit relative paths; no directory traversal/list/search or caller
   root/argv. There is no implied full repository snapshot or clean-tree claim.

JSON <=16384 UTF8bytes/codepoints; duplicate keys/deep invalid JSON/unknown fields
and types fail closed. ID is1–64 ASCII letters/digits/underscore/hyphen. Paths
are1–200codepoints, no controls/format/surrogates, slash-normalised with no empty,
dot/dot-dot/ADS/drive/absolute components, trailing dot/space or casefold duplicates.
Existing containment and secret-content/filename checks run for every file. New
adapter additionally rejects all symlink/reparse/junction path components, configured
blocked patterns and private/generated path segments (.git/.venv/node_modules/data/
chroma/attachments/exports/logs/.env*). Initial text suffixes: py,ts,tsx,js,jsx,json,
md,txt,toml,yml,yaml,css,html. These narrow limits are scoped choices, not a widening
of owner-approved read scope. Per file <=16384 raw bytes and existing configured
read limit, whichever smaller. Existing maintenance read now uses limit+1 bounded
read instead of trusting only prior stat size, so growth cannot return excess data.
Before/after identity/size/mtime and containment checks reject observed races.

Receipt `repository-inspection/1` includes mode, registered ID, HEAD, branch, approval
digest, input hash, fixed implementation revision, selected file metadata and receipt
hash. Files sorted by selected path: path, raw-byte SHA256, byte count, line count,
filename-based kind (test_candidate/dependency_manifest/documentation/source).
No file content, snippets, dependency versions, test results, untracked filenames,
absolute roots, Git diff or command output. A test_candidate name is not proof tests
exist/pass; a manifest hash is not an audit. Repository instructions remain untrusted.

SHA256 canonical JSON rules reuse Phase01 receipts (sorted compact ASCII/noNaN UTF8).
Input digest binds exact outer input including lexical JSON differences. Receipt
digest excludes only itself. Revision pins LF-normalised adapter, maintenance read,
governance path/secret policy and shared canonical receipt source. No automatic pin
trust on code changes. Approval digest binds repo ID/root hash/registration fingerprint,
read scope, blocked patterns, approved branches, mode/enabled and configured read
limit. Exact expected HEAD and digest required before file reads; authority/HEAD/
policy checked again afterward. Scope/HEAD drift requires new owner-approved input.

Metadata-only Git calls reuse existing hardcoded read-only boundary: rev-parse
--show-toplevel, symbolic-ref --short HEAD, rev-parse HEAD. Detached/unapproved
branches fail closed. No status/diff broad disclosure, shell/user args, hooks/builds/
tests executed. No network; repository configuration/environment is trusted host
infrastructure, not an OS sandbox. Filesystem checks are cooperative, not an atomic
OS snapshot or protection against a hostile concurrent filesystem/interpreter.

## Durable skill and verification

Configure a SkillPattern through existing explicit skill API, then approve the
resolved plan with a fresh confirmed invocation. Reusable executable manifest:

```json
{"version":1,"steps":[{"key":"inspect","tool":"repository_inspect","inputs":{"inspection_json":{"$param":"inspection_json"}},"max_attempts":1}]}
```

Caller supplies exactly one bounded inspection_json parameter, max_tool_calls1 and
a bounded original deadline. Configuration does not execute or enable a repository.
No live SkillPattern rows are installed by source changes. Existing run records own
receipts/leases/cancellation/idempotency and attempts. Cache off; read-only replay
may execute again only under existing limits. Fresh output verification rechecks
repo/permissions/current file hashes, rejecting stale or rehashed forged receipts.
The existing output_verifier uses optional verifier_uses_db metadata to receive the
run's attached SQLAlchemy session; missing context fails closed. Old tools' revision
construction and two-argument validators
remain unchanged. Model-free zero-call scopes cover both handler and verifier.
Original deadlines checked around metadata/reads and by host acceptance; no hard
preemption/stream/cloud/native recovery claims. Receipt hashes are integrity against
trusted records, not signatures or truth claims about code.

Tests use only synthetic temporary repositories and disposable DB. Cover strict
shape/limits, traversal/ADS/secrets/symlink-junction containment, policy/mode/permission/
HEAD/branch revocation, bounded read growth, deterministic receipts/hash forgeries,
model-budget/deadline/cancellation and real registry/skill replay with no dispatch
on stale completed output. Run relevant new/affected maintenance, registry, skill
and receipt tests; scoped lint/diff/secret scan and independent review. Reuse existing
offline conftest/venv; no full suite/frontend build or acquisitions/provider calls.

## Deferred scope and rollback

Broad test discovery/status/search, raw source retrieval via this tool, execution,
editing, arbitrary repositories/roots and new project integrations are deferred.
Existing maintenance APIs are unchanged except bounded file reading; no new HTTP
route or automatic outbound handoff. Citation/export and Task14 gates remain deferred.
If directed, remove this module/test/registration/context-hook increment and restore
only the optional bounded-read change; no schema migration/settings/data change.
Stop before commit/push/deployment or any later phase pending owner approval.
