# ECHO-STAB-010 Local inference optimisation

Status: **Verified**
Owner: User
Implementer: Codex
Reviewer: Independent Codex reviewer
Branch: codex/local-inference-optimisation
Base commit: 4fa8a636282fc0ee04be7e639d6ee874bf410c46

## Objective and scope

Restore existing Ollama connectivity and optimise installed-model inference under
the approved Master Development Plan and LEIA. Preserve authentication, Atlas,
governance, permissions, recovery and loopback containment. No model/dependency
downloads, paid/cloud calls or new framework. Stop before Task 11.

## Required context and allowed paths

AGENTS.md, docs/ECHO_MASTER_DEVELOPMENT_PLAN.md, PROGRESS.md and the existing
dual-agent workflow apply. Public Task 10 changes are limited to config.py,
providers/ollama_provider.py, router.py, backend/.env.example, targeted provider/
router tests, the standalone benchmark/harness, operations guide, DEVELOPMENT.md,
PROGRESS.md and this record. The approved plan/reference is a separate ancestor
checkpoint, not an unrelated private-worktree export. Private operational data,
settings, detailed handoffs and rollback artifacts remain outside Git.

## Agent implementation notes

Reuse existing provider/router, role overrides, metrics, deterministic classifiers
and installed models. Diagnose the container-localhost URL, measure bounded
synthetic cases, then select only justified context/residency/cost controls.
Independent review precedes local application. Preserve explicit provider choices
and existing default behavior when the new controls are unset.

## Implementation handoff

Added opt-in local-only automatic routing, including streaming/failure paths, and
per-request context/residency options. Local Docker connectivity was restored using
the existing host gateway; retained llama3 and selected 8192 context/120-second
residency. Explicit provider choices and existing roles/permissions are unchanged.
The faster 3B model failed arithmetic; no promotion or hidden substitution. The
installed 36B model was not loaded because it exceeded the benchmark capacity
limit. See docs/operations/local_inference.md for measurements and limitations.

80 distinct targeted backend cases passed across applicable runs: 26 unchanged
initial cases, nine new-provider cases and 45 final router/fallback/streaming cases.
Commands used existing Python from the isolated implementation root:
`python -m pytest -q backend/tests/test_ollama_provider.py backend/tests/test_local_model_router.py backend/tests/test_provider_base.py backend/tests/test_router_fallback.py backend/tests/test_router_streaming.py backend/tests/test_provider_fallback_quota.py backend/tests/test_infrastructure_config.py`.
The first run exposed two new-fixture envelope errors; only fixture formatting
was corrected. A focused run exposed a legacy partial-settings compatibility
case; absent optional flag now preserves False. Final affected router groups
passed 45 cases in 28.60s; unchanged/new-provider results remain applicable.
No assertions, parser or tests were weakened or skipped.

`python -I -B -m unittest discover -s scripts/tests -p test_benchmark_ollama.py -v`:
nine passed (0.007s), without models/network. Ruff on touched Python with
backend/pyproject.toml and diff/secret checks passed. Existing real MiniLM/Atlas
evidence is preserved; no full local suite, audit or benchmark was repeated for
publication. Hosted results must be verified separately on the draft PR.

Actual local application used the exact existing image/dependencies and copied
only the three reviewed source files; no install/download. Only the backend was
recreated. Health/proxy/SearXNG/authentication and unauthenticated rejection401
passed. Real local-only router chat and streaming produced correct synthetic
JSON without production conversation writes. Context8192, expiration120seconds
and actual idle unload149seconds were observed. Schema12/all84application table
counts/integrity/FKs/credentials, unrelated environment, mounts and bindings were
unchanged. Model inventory and frozen backup schedule remain intact; host Ollama
is loopback-only and Serve/Funnel disabled. Exact private evidence is not published.

## Reviewer report

Independent code and operational review: **Verified**, no unresolved actionable
finding. Reviewer reconciled code/tests/metrics and exact live/frozen/worktree
source hashes; independently checked image/rollback identity, selected runtime
settings, preserved data reports, host/container availability and containment.
All ten Master Plan gates were assessed. Reused valid local inference and test
evidence rather than repeating it. Continue with existing hardware/manage RAM;
small-sample quality, energy/peak/long-context and off-device recovery limits
remain explicit. Exact original environment/image and source patch are retained
privately; backend-only rollback is documented in the operations guide.

## Resume checkpoint

Owner authorised commit/push and a draft PR on the isolated branch, including
the separately checkpointed approved plan ancestor. Verify actual CI for the
published tip; do not claim remote green from local results. Primary standalone
source remains the Task 09 checkpoint until an approved merge/synchronisation;
the verified local Docker runtime already includes these controls. Preserve
private changes and recovery records. No merge or Task 11 authorised.
