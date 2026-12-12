# Backend tests

CI selects complete modules with `python ../scripts/ci_backend.py --shard N`
from `backend/` (six shards). It preserves master's exact sorted-file stride
`files[N::6]`, including new modules and every genuine embedding test. MiniLM
cache restoration/provisioning is conditional on each shard's actual marker-bearing
modules (currently shards0,2,4); the real cached model and offline policy remain.
Use `--dry-run` to inspect selection without importing pytest or running tests.
See [CI measurements and limitations](../../docs/testing/ci_stabilisation_checkpoint.md).
The helper's execution mode requires all offline/search/cloud-disabled variables
configured by CI. Ordinary local pytest commands below remain unchanged.
Each normal CI run emits `ECHO_CI_FILE_TIMINGS` JSON lines for every selected file:
setup/call/teardown seconds, total, collected count, report outcomes and completeness.
These aggregate every runtest report, rather than only the slowest ten. They exclude
collection/session hooks, worker setup/install time, captured output and parameter IDs.
Missing phases, invalid/duplicate reports and interrupted/collection-error runs are
marked incomplete; a forcibly killed worker may emit no timing summary. Timing
completeness is separate from passing tests. Do not optimise allocation using partial
or unmatched-commit data; record runner/cache/dependency differences when comparing.

## Running

Match CI's test-process settings from `backend/` in PowerShell:

```powershell
$env:HF_HUB_OFFLINE='1'
$env:TRANSFORMERS_OFFLINE='1'
$env:WEB_SEARCH_ENABLED='false'
$env:WIKI_SEARCH_ENABLED='false'
$env:RSS_SEARCH_ENABLED='false'
```

Dedicated search tests provide their own settings and fake HTTP responses. The CI workflow
prepares MiniLM in a separate online step on a cache miss.

From `backend/`:
```bash
pytest
```

From the repo root:
```bash
pytest backend/tests
```

Both work — `conftest.py` adds `backend/` to `sys.path` itself, so `from app import ...`
resolves regardless of which directory you run from.

Ordinary tests use a deterministic 384-dimensional lexical embedding and actively block
non-loopback sockets/DNS. To run only that fast, model-free set:

```bash
pytest -m "not real_embeddings"
```

Tests marked `real_embeddings` are the dedicated semantic integration boundary. They use
the real `all-MiniLM-L6-v2` model in cache-only mode and still block external network access:

```bash
pytest -m real_embeddings
```

CI must pre-populate the normal Hugging Face cache with that model before running the marked
set. A missing cache is an honest integration-environment failure; tests never download it.

## Isolation

`conftest.py` redirects `DATABASE_URL`, `CHROMA_DIR`, and `ATTACHMENTS_DIR` to a fresh
temp directory *before* any `app.*` module is imported, and the `db_session` fixture
gives each test its own throwaway SQLite file. The app's `backend/data/` stays outside
test storage. Session files can remain in the system temp directory after pytest exits.

**Chroma isolation rule:** `atlas.py`'s and `conversation_search.py`'s Chroma
collection handles are cached by the app's `_get_collection()` functions. Tests clear those
caches and use separate temporary persistence paths for deterministic and real embeddings.
The autouse `_isolate_chroma_collections` fixture wipes both collections'
*contents* before every single test — don't rely on a prior test's Atlas entries or
indexed messages still being there, and don't add a test that depends on another test
having run first to seed Chroma state. If you see an unrelated persona/router test fail
in a full run but pass in isolation or on retry, that was this exact class of bug before
2026-07-14 (see PROJECT_HEALTH_REPORT.md) — if it recurs, suspect a new place that reads
Chroma without going through the isolated fixture.

No paid services are used. Ordinary Atlas/Chroma tests use the deterministic fixture;
only explicitly marked semantic integration tests instantiate the same cached local
`sentence-transformers` model the app uses. Nothing calls a real provider
(Anthropic/OpenAI/Gemini/Grok) or costs money.

## What's covered so far

- `test_app_smoke.py` — the app imports and starts.
- `test_memory_extraction.py` — parsing/validation of the model's `MEMORY:` envelope
  section, and the explicit "remember that..." save path.
- `test_council.py` — Guardian Council vote tallying and ratification/rejection logic.
- `test_constitution_guard.py` — the amendment invariant guard (obvious and "sneaky"
  attempts to weaken a Value Invariant get blocked; legitimate amendments don't).
- `test_search_intent.py` — the deterministic current-info/background classifier
  (`app/search_intent.py`), regex-only, no network.
- `test_web_search.py` — SearXNG/Wikimedia/RSS/direct-page providers and the
  `gather_sources()` router (`app/web_search.py`). `httpx.get` is faked via
  `tests/fake_http.py`'s real-but-offline `httpx.Response` objects — no real network
  calls, no API keys.
- `test_persona_search_injection.py` — `build_system_prompt()`'s wiring of search
  results into the prompt (block injection, the honest "couldn't verify" note when
  search was needed but nothing was found).

This is a foundation, not full coverage — broader feature/route tests aren't in scope yet.
