# Tasks 01–06 checkpoint

Status: **Verified**
Owner: `User`
Implementer: `Codex`
Reviewer: `Independent Codex reviewer`
Base commit: `48963b6f73b4d9b5fec20843b5e2209c705af294`
Branch: `codex/stabilisation-checkpoint`

## Implementation map

Publish the reviewed network containment, Capacitor security patch, deterministic
offline test fixtures, secret-scanner repair and CI restoration in separate
commits. Keep private recovery material and unrelated user changes in the source
workspace. Reuse verified tests and verify the published workflow run.

## Review handoff

Independent reviews verified Tasks 03–06. Task 04 review corrected Chroma mode
isolation. Task 06 review corrected the CI backend runner for the existing Windows
junction test. The approved fixture corrections preserve every existing assertion.
The consolidated backend result is 1,660 passed, with six real-embedding tests.
See `docs/testing/ci_stabilisation_checkpoint.md` for the other verification and
remaining CI environment requirements.

The owner approved this branch, commits and publication. Merging remains pending.
Task 07 requires separate approval.
