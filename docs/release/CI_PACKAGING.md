# Source-review CI packaging

This is a deterministic **source-review package**, not an installer, container
release or deployable Echo distribution. It creates no registry entry or GitHub
Release. Models, dependencies, media binaries, private configuration and owner
data are excluded. Existing production, resource, hardware and operational HOLDs
remain unchanged. No application or deployment behavior changes.

## Source and reproducibility

The preparation base is `b7115268a7332c3014d1e917ba601650f7e91cf5`, reconciled with
remote master and the retained deployment candidate. A later approved packaging
commit includes this workflow/helper; select that full immutable SHA when running.
Do not build a dirty private checkout, upload an existing private image, or confuse
this preparation base with the eventual package commit. The existing candidate
image and rollback assets must remain available locally.

`scripts/package_release.py` selects explicit source paths from Git objects, never
working-tree bytes. The archive includes selected Python/TypeScript/CSS source,
build/dependency declarations, packaging/CI definitions and this procedure. It
excludes task records, other documentation, tests/evaluation corpora, private
logs/evidence, databases, caches, credentials, model weights, vendored packages and
binary/static assets. Consequently it is deliberately incomplete for installation
and does not claim frontend/native/mobile or optional-media runtime parity.

The uncompressed USTAR archive uses sorted paths, exact source bytes, fixed modes,
zero timestamps/owners and a canonical manifest. No clock, hostname, local path or
workflow run ID enters its bytes. Repeated assembly from the same source objects
and packaging implementation produces the same bytes in the tested environments;
there is no claim that floating Docker tags or third-party builds are reproducible.
The manifest binds commit, tree, each Git blob, byte length, mode and SHA256, and
records explicit distribution/media HOLDs. Symlinks, unsafe paths, unknown output
roots, malformed/tampered archives and configured size/count overruns fail closed.
Verification reads members without extracting or executing returned code.

## Licence reconciliation and blocked binary distribution

No top-level project licence was present at the preparation base. Public source
visibility is not a licence grant. This owner-directed review preparation neither
assigns a project licence nor authorises public redistribution. The manifest keeps
distribution on HOLD even if an owner separately approves retaining a CI artifact.

The existing optional pins remain unchanged: faster-whisper 1.2.1, CTranslate2
4.9.1, PyAV 18.0.0 and Pillow 12.3.0. Upstream [faster-whisper](https://github.com/SYSTRAN/faster-whisper/blob/master/LICENSE)
and [CTranslate2](https://github.com/OpenNMT/CTranslate2/blob/master/LICENSE) use
MIT source licences; [PyAV source](https://github.com/PyAV-Org/PyAV/blob/master/LICENSE.txt)
uses BSD terms. These facts do not clear the exact binary dependency closure.
The existing media requirements explicitly prohibit binary redistribution pending
review; no wheel, FFmpeg, x264/x265, model or other dependency is bundled here.

[FFmpeg's legal guidance](https://ffmpeg.org/legal.html) distinguishes LGPL builds
from optional GPL components and requires matching source/compliance materials.
[PyAV's upstream clarification](https://github.com/PyAV-Org/PyAV/issues/2270)
distinguishes source and wheel terms, including commercial-exception/GPL options.
It does not establish a no-cost proprietary redistribution exception for Echo's
exact cached wheels. No paid licence, replacement decoder, acquisition or source
rebuild is proposed or performed by this workflow.

Before any media/container/installer release, reconcile the exact wheel hashes,
vendor build/codec configuration, complete corresponding source/notices and
downstream obligations; obtain the owner's distribution/licence decision. Preserve
Whisper support as an acceptance requirement rather than silently omitting it and
claiming parity. Docker's floating bases/transitive OS and Python dependencies and
the Node20 Docker/Node24 CI difference also need a separately reviewed runtime
build reconciliation. The source-only profile safely avoids claiming clearance
that these unresolved prerequisites do not provide.

## Manual, separately approved hosted run

No job is run as part of local preparation. Before a future run, obtain approval
for the exact commit, GitHub standard public-repository CPU runner/free quota, and
any artifact disclosure/retention. No purchases, paid runner, private production
secret, model/API service, provider credentials or registry login are needed.
Stop if A$0 operation cannot be established. Do not invoke another CI run merely
to repeat already applicable evidence; reuse the exact-commit successful run.

The workflow `ECHO source-review package` has only `workflow_dispatch`, a ten-minute
timeout, per-commit concurrency and read-only contents/actions permissions. Supply:

- `expected_sha`: the full 40-character approved dispatch commit;
- `ci_run_id`: the successful existing `ECHO CI` run for that exact SHA;
- `retain_artifact`: **false** unless the owner separately approves storing the
  allowlisted source-review artifact in GitHub. Public-repository artifact access
  must not be represented as a private vault. Default operation retains no artifact.

GitHub requires a manual-dispatch workflow to exist on the default branch before
it can be triggered. Source publication/merge and a hosted packaging run therefore
remain separate owner gates; do not add an automatic PR trigger to bypass this.

The gate validates the exact repository, CI workflow path, commit, completed
success and latest recorded run attempt with precisely the six offline backend
shards, frontend job and config/security job, all successful. Missing, duplicate,
skipped, failed, stale-attempt or unrelated jobs deny packaging. Inputs are passed
through environment variables and checked, not interpolated as shell code.
The existing secret scanner runs on the clean checkout; no pattern or exception is
weakened. The focused stdlib packaging suite runs without application imports,
dependency installation, network calls, model provisioning or inference.

The build verifies its manifest/outer hash; a second CLI invocation and native
`sha256sum --check` verify the produced archive. Only the TAR and SHA256SUMS can be
retained, for one day if explicitly enabled. Actions are immutable-SHA pinned;
upload-artifact also supplies a [separate artifact digest](https://docs.github.com/en/actions/tutorials/store-and-share-data).
Neither unkeyed hashes nor a companion checksum file authenticate a malicious
publisher. Retain the trusted digest and source/tree identities through an
independently approved channel; SHA256SUMS alone is not that trust anchor.

Example local verification of an already approved downloaded artifact (no install):

```text
python scripts/package_release.py verify --archive echo-source-review.tar --sha256 <trusted-archive-sha256> --commit <approved-commit> --tree <approved-tree>
```

Full commit/tree membership is anchored by the trusted CI checkout/build procedure;
an offline verifier checks declared identities, blobs and hashes but cannot prove
Git tree membership from the TAR alone. Independent GAUGE reviews the immutable
workflow, source and observed hosted receipts before any release readiness claim.
Local targeted checks are not actual hosted CI or runtime acceptance.

## Rollback and preserved gates

Disable future manual dispatch or revert only the scoped packaging files on an
approved branch if necessary. Do not overwrite existing output roots or clear
claims to disguise an interrupted build; inspect failed artifacts and start a new
approved run identity only after reconciliation. This workflow creates no runtime
state requiring production rollback. It cannot stop/start services, register host
telemetry, clear emergency stop, alter permissions, enable CAD, expose a port or
deploy. Aja cutover still requires separate approval, unchanged sustained RAM
admission, fresh verified backup/data continuity and cached rollback readiness.
