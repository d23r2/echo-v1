# Local inference — Task 10

Reuse one existing Ollama installation, Echo provider/router, role overrides and
metrics. No new model, paid service, dependency, cache/registry or orchestration
framework is required. Task 11 remains separately gated.

Execution levels reuse existing boundaries: L0 deterministic classifiers/checks,
L1 single local inference by default, and existing permission-gated L2 tool/L3
critic paths, which were not enabled here. General orchestration and L4 specialist
dispatch remain with Tasks 11–13; no new level router or capability registry is
introduced in Task 10.

## Connectivity and cost boundary

Host applications use `http://127.0.0.1:11434`. Inside the existing Docker backend,
`localhost` refers to that container: use `http://host.docker.internal:11434`
for the Windows installation. The latter was verified reachable from the actual
backend before any configuration change. Do not bind Ollama to a public/LAN
interface, change firewall/Tailscale or expose another published port.

Operator-selected private settings for this installation:

```dotenv
OLLAMA_BASE_URL=http://host.docker.internal:11434
DEFAULT_PROVIDER=ollama
LOCAL_ONLY_AUTO_ROUTING=true
OLLAMA_NUM_CTX=8192
OLLAMA_KEEP_ALIVE_SECONDS=120
```

Preserve the existing `OLLAMA_MODEL=llama3` and role overrides. The new local-only
flag constrains **automatic** routing, including streaming and local failure;
explicit provider choices retain existing permissions. FREE_MODE's optional
cloud chain alone is not a guarantee against external requests. No paid/cloud
provider is called in Task 10 verification. Do not enable the multi-call local
intelligence engine or cloud fallback to improve a benchmark result.

Resource settings are opt-in: omitting them preserves prior server policy.
Context accepts 512–32768 tokens; keep-alive accepts 0–3600 seconds, including
zero for immediate unload. Both streaming and ordinary requests receive the
same bounds, with original messages and explicit model selection intact. No
message is trimmed by this change. Context-window truncation remains an Ollama
boundary; longer histories need deliberate profiling, not a fabricated guarantee.

The host server reported a 262144-token default context. An explicit 8192-token
request retains the existing default model's advertised training window and
bounds allocation; 4096 was not selected globally because short sanity checks
do not justify halving that window. The shorter 120-second residency reduces
idle retention without changing model files. Server-wide parallel/model-loading
policy is unchanged; the existing engine semaphore remains its own boundary,
not a claim that every Ollama client shares an Echo process lock.

## Reusable bounded benchmark

Run while other model workloads are idle. The tool refuses pre-existing resident
models, remote/cloud-backed names and non-loopback/redirected/proxied endpoints.
This preflight is not a cross-application scheduler; coordinate other clients
during the run. It never pulls models or falls back. Only its selected model is
unloaded on completion/failure. Output contains synthetic scores/timing/resource
snapshots, not user conversations or provider response bodies. A failed run saves
partial measurements and stops loading further models.

```powershell
& '<existing Python>' -I -B scripts/benchmark_ollama.py `
  --models llama3:latest llama3.1:8b llama3.2:latest qwen3.6:latest `
  --context 8192 --output '<NEW report file in an existing directory>'
& '<existing Python>' -I -B -m unittest discover -s scripts/tests -p test_benchmark_ollama.py -v
```

Default admission is at most 6 GiB of model files. The installed 23.9 GB Qwen
36B model exceeds this conservative limit and was not loaded. This is a justified
capacity deferral, not a claim that its reasoning was benchmarked. Exact installed
names/sizes are resolved before inference; missing names fail rather than pull.

## Actual measurements — 3 December 2026

Ollama 0.40.19, RTX 3060 Laptop GPU (6 GiB), about 15.3 GiB usable system RAM.
Three fixed sanity cases: arithmetic, list reversal and acknowledging insufficient
evidence, temperature/seed zero, JSON output, at most 64 generated tokens.

| Installed model/profile | Correct | Decode tokens/s range | Resident VRAM MiB | First request seconds |
|---|---|---|---|---|
| llama3:latest, 4096 context | 3/3 | 27.9–30.3 | 4001 | 9.328 |
| llama3:latest, 8192 context | 3/3 | 19.7–23.6 | 3975 | 10.859 |
| llama3.1:8b, 4096 context | 3/3 | 22.8–25.1 | 4038 | 10.860 |
| llama3.2:latest, 4096 context after memory recovery | 2/3 | 78.6–119.7 | 2442 | 5.312 |

These are one-sample-per-case observations, not controlled throughput/quality
guarantees. The first 8B comparison overlapped background test startup; cold
loads, caching, laptop power and host activity vary. Do not infer a universal
ranking from small timing differences. The 8192 default profile reported about
5639 MiB total model residency with partial CPU/RAM offload; GPU snapshots are
not total RAM use or measured peaks.

Initial host free RAM fell below 200 MiB and an 8B load failed. After free RAM
recovered to about 8 GiB, both 8B models ran.
Earlier 3B results under pressure (about 14–15 tokens/s) are retained privately,
not substituted for the later usable-memory comparison. A 2048-token 3B profile
used 2216 MiB VRAM but still failed arithmetic. Recovered-memory 3B also returned
17 for 17×19: retain the failure and do not promote it as the general default.
The original llama3 default is retained; no new role/model taxonomy is invented.

Memory readings are before/after snapshots; energy, transient peak allocations,
long-context recall, broad reasoning and companion quality are not established.
An implausible laptop power sensor reading was excluded rather than used to claim
intelligence per watt. Additional spending/API cost is zero; electricity is not
claimed free. Continue with existing hardware and manage RAM pressure before any
purchase. Independent disk-loss recovery remains the Task 09 documented gap.

## Verification, deployment and rollback

Targeted backend evidence covers 80 distinct provider/config/router cases across
applicable runs; nine standalone benchmark safety cases pass. Initial new-fixture
envelope formatting and a legacy partial-settings compatibility case were fixed
without changing assertions or the production envelope parser. Ruff passes.
Unchanged Atlas/real MiniLM/frontend/full-CI evidence is reused from Task 09;
no full local suite or frontend build was repeated. Hosted CI is verified
separately on the draft PR; local evidence alone does not establish hosted results.

Local operational verification passed after independent code review: backend,
frontend and same-origin health proxy, SearXNG, configured authentication and
unauthenticated API rejection (401); real local-only router chat and streaming;
8192 context, 120-second expiration and actual idle unload observed at 149 seconds.
Schema 12, all 84 application table counts, credentials, unrelated environment,
bind mounts and published bindings were unchanged. Host Ollama remains on IPv4
loopback; Serve/Funnel remain disabled and frozen backup scheduling is intact.
All three live source hashes match the reviewed files. No synthetic conversation
was stored in production. Installed model names/sizes remain unchanged.

This application updates the local Docker runtime; reviewed source is published
on the isolated Task 10 branch. Primary master remains the Task 09 checkpoint;
its older standalone source does not yet implement these new controls. Preserve
the reviewed source and complete the normal commit/review/merge workflow before
treating an older standalone launch as equivalent to this verified Docker image.

Before a backend-only local recreation, retain private originals of `.env`, exact
container/image metadata, bindings/mounts and credential/database fingerprints.
Reuse Task 09 recovery evidence. Keep the original image under a rollback tag.
Reuse its installed dependencies and copy only the three reviewed application
files into a local derived image; no dependency/model download is needed.
Verify independent review before applying that image. Compare every unrelated
environment value, image source file, binding, mount and data count afterward.

Rollback: restore the protected original backend `.env`, retag the preserved
original image to the original Compose image name, then from the live checkout
run `docker compose up -d --no-deps --no-build --pull never backend`. Do not
delete volumes, overwrite data, restore old sessions or loosen bindings. Verify
health, authentication configuration and data continuity; keep the Task 09
snapshots and frozen schedule intact. Exact private paths/image IDs and actual
operational results belong in the local task record, not the published document.

API references: [Ollama chat options/timing](https://docs.ollama.com/api/chat),
[context/residency and GPU guidance](https://docs.ollama.com/faq),
[running-model memory/context fields](https://docs.ollama.com/api/ps).
