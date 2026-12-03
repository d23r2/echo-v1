# Stabilisation checkpoint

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
