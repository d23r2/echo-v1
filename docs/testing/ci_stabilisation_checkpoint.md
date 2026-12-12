# Stabilisation checkpoint

## 13 December 2026 — approved minimal revision (local, not hosted)

The previous case-count allocation did not demonstrate a runtime gain: PR25's
slowest backend job was1310s versus1258s in PR24, with substantial runner variance.
Restore master's exact sorted-file stride; saved collection evidence still gives
440/403/434/533/315/340 =2465tests in150modules, including all six real-model tests.
Remove the case-count profile rather than treating it as duration evidence.
Keep one global Ruff execution and frontend `tsc -b` + Vite build deduplication.
Only shards0,2,4 contain real-embedding markers with this placement, reducing six
MiniLM restores to three. Cache key, cold-cache online provisioning and offline
pytest remain unchanged; no semantic files are moved to force a single cache job.

The next normal CI run records every file's setup/call/teardown durations through
built-in pytest hooks in the existing selector, with metadata-only JSON log lines.
Collected counts, phase totals, report outcomes, exit status and completeness are
included. Captured output, parameter IDs, exception details and private paths are
excluded. Collection/session hooks and installation remain outside these totals;
interrupted/partial data must not be treated as full duration weights. No extra CI
run or installed-environment cache is introduced. Required eight jobs, all security
checks, offline flags, production audit and visible development findings remain.

Local verification: focused selector/telemetry tests include an isolated synthetic
pytest run with a deliberate failure, verifying truthful exit status and full hook
capture. Saved actual collection/log evidence is reused; no application suite,
frontend build or model benchmark is rerun. Actual hosted acceptance of this delta
is pending publication approval. PR25 remains draft/unmerged at18ac30db; historical
results below describe the earlier allocation, not this revision. No runtime gain
is claimed for the unrun revision. Private data, 12R/13 and historical external HOLD
remain preserved. Rollback: restore only the reviewed CI/helper/test/doc delta from
18ac30db, preserving unrelated/private files; no deployment/data migration exists.

## Historical evidence — original case-count experiment

## 13 December 2026 — isolated CI efficiency increment

PR24 merged unchanged `5a32a636` as `5ed1a0df`; all eight required jobs in
[run48981197683](https://github.com/d23r2/echo-v1/actions/runs/48981197683) passed.
Fetched master tree `c3e8198b2f21fa2f35f06aabea8aefe28b240fc9` exactly matches
the approved source tree. Private local checkout and all source deferrals remain.
The optimisation below is local/uncommitted; it has not run on GitHub Actions.

### Measurements and bounded changes

PR24 Windows backend jobs took747–1258s, with offline test steps627–1128s.
PR23 [run48974652790](https://github.com/d23r2/echo-v1/actions/runs/48974652790)
backend jobs took601–1815s. Substantial runner/test setup variance exists, so
case-count balance alone cannot establish runtime balance. PR24 tests passed by
shard:440/403/434/533/315/340 =2465. No backend tests rerun for this assessment.

Local collection-only verification of that unchanged source found2465nodes in
150files. Whole-file scheduling now uses deterministic greedy allocation with
recorded collected-case counts:411/411/410/411/411/411. Largest case bucket falls
533→411 (22.89%), spread218→1. This is a measured work-count gain, **not** a measured
22.89% runtime improvement. `scripts/ci_backend_timings.json` explicitly labels
its weights as collected counts, not per-file timings. New files are always
included using an AST test-function-count fallback (parameter counts may differ);
stale weights affect balance only, never selection or assertions. Refresh weights
from actual collection evidence when useful; no repeated audits or model calls.

All four modules containing the real-embedding marker share shard0 (35cases total
before other files are allocated). All six genuine cached-model tests remain.
Only this shard restores/prepares MiniLM. Cache key/content, separate online
provisioning, missing-cache failure and offline execution policy remain unchanged.
Actual PR24 restore steps were2/2/1/2/2/1s by shard0–5 (10s aggregate); five redundant
cache operations disappear, leaving the shard0 restore (2s historical observation).
Cold-cache wall time/download savings are not measured or claimed.

Ruff now runs once, still over the whole backend plus the CI helpers, in mandatory
shard0; its failure still fails the required job. Other shards retain all tests
and `pip check`. Six identical local Ruff invocations took3.351s total; their
one-run median was0.539s (2.694s of five duplicate median invocations). This is local
measurement, not hosted net savings. Initial12dry CLI invocations took9.582s.
Removing unnecessary AST parsing for already-profiled files reduced the same
12invocations to6.544s (31.70% measured local CLI improvement); source text is still
checked for markers and new files still use AST fallback. Final nine stdlib
regression tests took0.291s versus initial1.802s. These new orchestration overheads
must be included when interpreting future hosted gains; they were not zero before
the optimisation and are not a new end-to-end hosted speedup measurement.

Frontend keeps tests, typechecked production build and both dependency audits.
Only the duplicate standalone typecheck is removed: existing `npm run build`
executes `tsc -b && vite build`, and tsconfig already has `noEmit:true`, matching
the separate `tsc -b --noEmit`. The removed step took5s of the33s historical job.
A regression checks those script/config assumptions; changing them must preserve
the compiler gate. Existing PR24 frontend results apply to unchanged frontend code.

### Setup/cache decisions and security

All six dependency installs/pip consistency checks are retained. Even with6/6pip
cache hits, installs cost88–133s per runner (671s aggregate in PR24). A wheel cache
does not remove installation. Installed-environment caching/transfer is deferred:
Windows image/ABI/path compatibility, executable cache trust and incomplete
transitive pinning need demonstrated safe benefit. No dependency or cache-key
upgrade, new dependency installation, environment snapshot or download was made.
Existing npm cache and lockfile-exact `npm ci` are retained (5s install in PR24).
No unsafe setup saving is claimed.

All eight job names, six Windows workers, 35-minute backend limits, fail-fast=false,
read-only repository permission, real embeddings, assertions, Compose validation,
secret scanner/harness, required production audit and visible informational dev
findings remain. Cloud fallback is explicitly false in test execution. The existing
Python socket guard limitation for subprocess/native sockets remains unchanged;
this increment does not claim OS network sandboxing. Source/provider/live settings,
Constitution/LEIA/12R13, private data and historical external GAUGE HOLD are untouched.

### Verification, next gate and rollback

Nine stdlib selector regressions passed. Dispatch tests use a fake pytest callable
to check exact file arguments and offline denial; they are not application test
results. Collection/partition verification accounts for all2465actual nodes exactly
once, including all real-marker modules. Existing PyYAML structural validation
checks all8jobs and preserved gates; no parser dependency was added. Scoped Ruff
and diff checks passed. Detailed logs/measurements stay in the protected existing
evidence location `CI/efficiency`, outside Git. Independent local review is required.

No new workflow has been pushed: actual end-to-end runtime, changed-process grouping
and hosted cache/provisioning acceptance remain pending separate publication and
an actual successful workflow. The work-count reductions above must not be reported
as new remote CI success or a proven wall-clock speedup. No full suite/build rerun.
Rollback only this workflow increment and its two helper/profile files plus helper
tests/documentation; retain merged artifact source, Library/Atlas data, private
checkpoints, recovery evidence and all deferred native/device/design gates.

## Historical Task06 evidence

Tasks 01–06 have completed local verification and independent review. Task 01's
recovery backup, restore evidence and private operational notes remain external
to this repository. The local source checkout preserves user-owned changes.

Verified results reused for this checkpoint include 1,660 backend tests with six
cached MiniLM integration tests, 19 targeted fixture tests, 13 frontend tests,
frontend type checking and production build, Ruff, dependency consistency,
both Compose validations, and the secret scanner and regression harness.
The production audit had zero findings. The full audit reported 29 development
and build findings, which remain visible in CI.

The backend CI job uses Windows because an existing security test exercises NTFS
junctions through `cmd`. MiniLM provisioning uses Bash in a separate online step
on a cache miss. The cache key includes runner OS, architecture, model name and
requirements hash. Pytest uses offline Hugging Face/Transformers settings and
disables live search providers. Dedicated search tests supply synthetic responses.

The Python socket guard covers patched DNS and connection calls during pytest.
Subprocesses, native libraries and other socket APIs require an OS/container
boundary for stronger enforcement. Model revision and transitive Python
dependency pinning remain incomplete.

Actual GitHub Actions results must be checked for the published branch commit.
Local validation used Python 3.12. CI uses Python 3.11. Remote provisioning and
runner compatibility remain pending until a real workflow run completes.

## Hosted timeout correction

Two hosted monolithic attempts reached 780 and 1,056 passing tests before the
35-minute job limit. Their logs showed continued progress without assertion
failures. Backend tests now run in six parallel Windows jobs, with fail-fast
disabled. Sorted test-file paths are distributed by index modulo six, so every
file runs exactly once across the matrix. Every job retains the same offline
settings and access to the cached real MiniLM model.

Collection-only verification accounted for 124 files and 1,660 tests, including
all six real-embedding tests. Shard test counts are 280, 310, 307, 243, 189 and
331. Workflow syntax and partition checks passed. Remote results are pending.

Publish only `codex/stabilisation-checkpoint` and review its pull request against
`master`. Keep merging subject to the owner's decision. Selective rollback can
reverse the corresponding commits while preserving data and private recovery
artifacts.
