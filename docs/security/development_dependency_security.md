# Development dependency security

Date: 3 December 2026 (Adelaide)

Status: **Verified by independent review; remote CI pending**

## Reconciliation

The primary master checkout was fast-forwarded to merged checkpoint
`c5d3bf6076cd3c57befeb2c40b4426326bd75c8b`. A restricted external snapshot
preserves all 32 previously modified/untracked files. A local preservation stash
provides a second recovery copy. PROGRESS.md and private operational notes were
restored byte-for-byte. Credential file hashes were verified unchanged. The
completed Task 06 handoff is archived locally under tasks/completed.

## Changes

- Vite 6.4.3 to 6.4.6, within Vite 6.
- Vitest 2.1.9 to 4.1.12. Version metadata showed that Vitest 3 retains the
  affected Tinypool dependency, while Vitest 4.1.12 supports the existing Vite 6
  and Node 24 environment. Existing tests and config required no edits.
  [Vitest migration guide](https://v4.vitest.dev/guide/migration)
- Capacitor Assets 3.0.5 to 4.0.0 removes the nested old Capacitor CLI dependency
  and permits patched Sharp 0.35.6. Its release explicitly updates Sharp.
  [Capacitor Assets release](https://github.com/ionic-team/capacitor-assets/releases/tag/v4.0.0)
- Targeted transitive updates within declared ranges addressed Cross-spawn,
  Handlebars, XML DOM, Browserslist, PostCSS, Nanoid, source maps, WebSocket and
  other affected dependency families. Tar was updated to 7.5.24.

Package changes are confined to development tooling. Lockfile comparison found
zero production package-version changes. No forced audit fix or dependency
override was used. The package file changes only the Assets, Vite and Vitest
minimum ranges. Application source, assertions and Vite binding configuration
were preserved.

## Results

- Baseline audit: 29 findings, including 5 critical, 14 high and 10 moderate.
- Final audit: 5 findings, including 0 critical, 1 high and 4 moderate.
- Production audit: 0 findings.
- Frontend tests: 13 passed across 3 files.
- Frontend typecheck and production build: passed. Existing bundle-size warning
  remains. The production bundle filenames match the earlier verified build.
- Capacitor Assets CLI help, asset-library import and a Sharp PNG resize passed.
- Capacitor Android Doctor and installed dependency-tree consistency passed.
- Diff whitespace validation passed.

The small final Tar/Glob updates occurred after the frontend build and were
verified through the affected CLI/asset checks and dependency consistency.
Backend regression results from the verified checkpoint were reused.

## Remaining blockers

| Package | Severity | Constraint |
| --- | --- | --- |
| tar | High | Capacitor CLI 8.4.3 declares `^7.5.3`. Tar 7.5.24 still has findings requiring Tar 8.0.2 or newer. |
| glob | Moderate | Rimraf 6.1.3 declares `^13.0.3`. Installed Glob 13.0.7 retains an advisory requiring a newer major. |
| minimatch | Moderate | Glob 13.0.7 declares `^10.2.2`. Installed Minimatch 10.2.6 remains affected through 11.0.7. |
| postcss-selector-parser | Moderate | Latest Typography 0.5.20 pins exactly 6.0.10. Fixed versions start at 6.1.5. |
| @tailwindcss/typography | Moderate | Propagated finding from its pinned selector parser. |

These require parent-package changes or separately assessed dependency overrides.
They remain visible in the full audit. No forced version substitution or test
weakening was introduced.

## Exploitability and conditional deferrals

This assessment combines the advisories with the installed dependency call sites.
The absence of an identified input path is conditional on the current workflow.

| Finding | Reachability in Echo | Deferral and controls |
| --- | --- | --- |
| Tar, high | Capacitor's `dist/util/template.js` and `dist/util/spm.js` use async extraction. Add/update/migrate obtain templates from the installed CLI's assets directory. A malicious or tampered archive could exploit this development-time path, including filesystem escape or resource exhaustion. The normal frontend CI commands do not invoke native template extraction. | Defer the incompatible Tar 8 substitution while CLI 8 declares Tar 7. Use the reviewed lockfile and trusted package installation. Review template changes before native add/update/migrate; never supply downloaded/user-uploaded archives to this extraction helper. Reassess when a compatible CLI fix is available or before archive input sources change. |
| Glob, moderate | The affected ignore-pattern expansion requires attacker-controlled glob options. Installed Rimraf 6 enters Glob only when `options.glob` is enabled. The reviewed Capacitor migrate/iOS-build calls pass literal paths without that option. No application import of this Glob instance was found. | Defer until Rimraf supports a patched Glob major. Reassess before adding glob-enabled cleanup or user-controlled ignore patterns. Keep CI job limits and restrict build commands to reviewed sources. |
| Minimatch, moderate | Glob pulls Minimatch 10. The escape/matching defect can widen or narrow matches when callers construct patterns from untrusted strings. The globparts-amplification advisory also permits CPU exhaustion from crafted patterns under `optimizationLevel: 2`, which Glob uses. This branch is behind the same disabled Rimraf glob option; no Echo call to this instance's escape API was identified. | Defer until the parent accepts a patched Minimatch release. Do not use this instance for access-control decisions or interpolate untrusted strings into matching patterns. Reassess any new caller or untrusted pattern/options input. |
| Selector parser, moderate | Typography's `commonTrailingPseudos()` calls `astSync()` while Tailwind compiles plugin/source selectors. Long hostile selectors can consume CPU. The reviewed browser bundle does not run this build-time parser on chat/Markdown input. Untrusted source/configuration contributions remain a build-time input risk. | Defer the exact 6.0.10 pin until Typography updates it or a narrow override is independently assessed. Review CSS/Tailwind configuration changes before trusted builds, and keep untrusted CI work on credential-free hosted runners with time limits. Reassess before accepting uploaded/generated selectors for compilation. |
| Typography, moderate | This is the propagated selector-parser finding and shares its input path. | Same deferral and controls as the parser; track both npm nodes without treating them as two independent attack paths. |

The project owner is the follow-up owner for these conditional deferrals. Review
them when parent dependencies release fixes, when new archive/pattern/selector
inputs are introduced, and before the next native tooling upgrade. The full
dependency audit remains visible in CI. Production audit remains enforced.

Advisories supporting the assessment include the
[Tar archive resource-exhaustion advisory](https://github.com/advisories/GHSA-7c32-79xj-j3jp),
[Glob ignore-pattern advisory](https://github.com/advisories/GHSA-qxr8-q827-836c),
[Minimatch escaping advisory](https://github.com/advisories/GHSA-c859-jr93-m5j4), and
[selector-parser CPU-exhaustion advisory](https://github.com/advisories/GHSA-rj75-hqrm-r3gf).
The additional [Minimatch amplification advisory](https://github.com/advisories/GHSA-g3hv-75wg-m249)
shares the reviewed pattern-input boundary.

## Independent review

An independent reviewer confirmed the development-only dependency scope,
unchanged production package graph, preservation of source/configuration and
assertions, and the validity of the existing test results. The reviewer checked
the installed Tar, Rimraf/Glob/Minimatch and Typography call sites and found the
conditional deferrals justified. The report includes both Minimatch escaping
and amplification prerequisites. Diff validation passed. No repeated local
regression was required.

## Recovery procedure

Preserve the reconciliation snapshot and stash until the owner accepts the
reconciled checkout. To roll back Task 07's dependency changes, restore only
frontend/package.json and frontend/package-lock.json from the merged checkpoint,
then reinstall the locked dependencies. The snapshot includes the original
user-owned files and private notes. Review the stash before applying it, since
it also contains earlier stabilisation hunks already present in merged master.
