# Secret Scanner Repair

Date: 2 December 2026

Status: **Verified**

## Finding classification

The required scanner originally reported 24 matches across 21 lines in 12 backend test files. Metadata-only inspection confirmed every line belongs to an explicit security/configuration test: redaction, privacy rejection, public configuration serialization, secret-patch rejection, or supervised-maintenance file rejection. No value was reproduced in this report, and no real credential was identified.

## Correction

- Added exact path-plus-line-SHA-256 exceptions for the 21 approved synthetic fixture lines. A fixture value, assertion, code, or whitespace change invalidates its exception.
- Kept every existing detection expression and continued scanning test directories normally.
- Added stale-exception detection for any allowlisted fixture file that remains tracked after its approved line changes or disappears.
- Removed matched-value snippets from scanner output. Findings now report only file, line, and rule type.
- Added a self-contained regression harness using temporary Git repositories. It proves approved repository fixtures pass, changed values in an approved test file fail, unexpected test-file credentials fail, and all four existing rule families remain enforced without echoing matched values.

## Verification

- Required repository scan: exit 0; 585 tracked files scanned; 24 approved synthetic matches accounted for; zero findings.
- Scanner regression harness: passed.
- All 12 affected fixture test files: 243 passed.
- No test directory, file class, or credential pattern was excluded.
- No full backend suite, dependency/tool installation, commit, or push was performed.

## Remaining limitations

- The scanner remains a focused regex gate rather than a full entropy/history scanner.
- It intentionally scans Git-tracked working-tree files; ignored and untracked files remain outside this gate.
- Existing documentation/example-file exclusions predate this repair and were not broadened.
- Approved fixture lines are intentionally brittle. Any legitimate fixture edit requires an explicit review and regenerated line hash; silent drift fails the scan.

## Rollback

Selectively revert Task 05 changes to `scripts/check_secrets.ps1` and remove `scripts/test_check_secrets.ps1` plus this report. That restores the original 24 false positives and matched snippets; it does not affect application data or runtime behavior. Do not use a broad working-tree reset because earlier stabilisation changes remain uncommitted.

## Independent review

Independent review reproduced the clean repository scan, regression harness, syntax checks, and 243 affected tests. It confirmed exact path-plus-line hashing, unchanged detection patterns, continued test-directory scanning, stale-exception failure, and value-safe output. No corrective finding remained.
