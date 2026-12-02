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

Publish only `codex/stabilisation-checkpoint` and review its pull request against
`master`. Keep merging subject to the owner's decision. Selective rollback can
reverse the corresponding commits while preserving data and private recovery
artifacts.
