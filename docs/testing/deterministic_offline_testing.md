# Deterministic Offline Backend Testing

Date: 2 December 2026

Status: **Verified**

## Test boundary

Ordinary backend tests use real SQLite and Chroma storage with a deterministic, dependency-free 384-dimensional lexical embedding. The fixture is intentionally not a semantic model: it supports storage, lifecycle, filtering, fallback, and wiring tests without loading sentence-transformers or contacting Hugging Face.

Tests marked `real_embeddings` are the explicit semantic integration boundary. They instantiate the production `all-MiniLM-L6-v2` embedding implementation, but `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, and the suite-wide external socket/DNS guard keep execution cache-only. Deterministic and real modes use separate isolated Chroma persistence paths because Chroma persists embedding-function configuration at the collection boundary. The dedicated tests verify paraphrase ranking through both Atlas and previous-conversation search; no mock result replaces those assertions.

The suite permits loopback connections for local test servers and rejects non-loopback DNS lookups and socket connections before a packet leaves the Python process. The guard exposed and removed two pre-existing Wikipedia calls from Atlas persona tests; those tests now stub only web gathering and retain their original Atlas assertions.

## Commands

From `backend/`:

```powershell
$env:HF_HUB_OFFLINE = "1"
$env:TRANSFORMERS_OFFLINE = "1"
.\.venv\Scripts\python.exe -m pytest -m "not real_embeddings"
.\.venv\Scripts\python.exe -m pytest -m real_embeddings
```

Task 04 used targeted selections only. The full backend suite is reserved for the consolidated CI verification checkpoint.

## Task 04 verification

- Ordinary model-free selection: 69 passed, 5 real-embedding tests deselected.
- Adjacent mocked-web, Atlas lifecycle, memory extraction/deletion, and supervised-maintenance adversarial selection: 91 passed.
- Dedicated cached-model semantic selection: 5 passed, covering Atlas paraphrase ranking, hybrid memory retrieval, previous-conversation paraphrase retrieval, unrelated-result rejection, and same-process deterministic/real Chroma configuration isolation.
- Mixed-mode probes passed in both deterministic→real and real→deterministic order.
- Ruff on every changed Python test file: passed.
- The external-network guard test confirms a non-loopback Hugging Face lookup is rejected before DNS/network access.

## CI requirements

- Install the repository's existing backend requirements; no new dependency is introduced by this test design.
- Ordinary tests require no embedding-model cache.
- Before running `real_embeddings`, pre-populate the runner's normal Hugging Face cache with `sentence-transformers/all-MiniLM-L6-v2` through an approved cache/image preparation step.
- Keep Hugging Face and Transformers offline variables enabled during pytest. If the cache is absent or incomplete, the semantic integration tests must fail rather than download.
- The Python socket guard does not govern networking initiated by independent subprocesses. The targeted Task 04 paths make no such external subprocess request; the consolidated full-suite checkpoint remains responsible for detecting any separate subprocess requirement.

## Rollback

Revert the Task 04 changes to `backend/tests/conftest.py`, `backend/pytest.ini`, the affected test documentation/files, and `test_embedding_test_modes.py`. Production `backend/app/atlas.py` and `backend/app/conversation_search.py` were not changed, so no production data or Chroma rollback is required.

## Independent review

Independent review found and then verified the correction for Chroma's persisted embedding-function configuration: deterministic and real modes now use separate paths, and mixed-order probes pass in one process. The final documentation and focused lint/diff checks were also verified with no remaining finding.
