# Production Dependency Security

Date: 2 December 2026

Status: **Verified**

## Scope and baseline

This task reused the completed health report and addressed its only confirmed production dependency vulnerability. The installed `@capacitor/android` 8.4.1 matched GHSA-rvm3-566m-v7fv (`>=8.3.5 <8.4.3`, critical, CVSS 9.3). The other audit findings were in development/build dependencies and were deliberately excluded from this focused production patch.

## Change

- Updated `@capacitor/android`, `@capacitor/core`, and `@capacitor/cli` together from 8.4.1 to 8.4.3 in `package.json`, `package-lock.json`, and the local install.
- Used the fixed 8.4.3 boundary rather than a broad `npm audit fix` or unrelated package upgrades.
- Made no application-source, backend dependency, native feature, data, firewall, or Tailscale policy change.

## Verification

- Installed dependency tree: Android/Core/CLI are all 8.4.3.
- `npm audit --omit=dev`: 0 vulnerabilities at every severity.
- Full audit residual: 29 development/build-only findings (5 critical, 14 high, 10 moderate), reduced from the health report's 30 total by removing the production finding.
- Frontend tests: 13 passed across 3 files.
- Frontend typecheck: passed.
- Frontend production build: passed (existing bundle-size warning only).
- `npx cap doctor android`: `Android looking great`; installed Capacitor packages aligned at 8.4.3.
- No full backend suite, native rebuild, model download, commit, or push was performed.

## Independent review

An independent reviewer verified the package and lockfile scope, installed 8.4.3 alignment, zero-vulnerability production audit, 13 frontend tests, typecheck, production build, Capacitor Doctor, disabled firewall rule, and zero Tailscale Serve/Funnel entries. `git diff --check` passed with line-ending warnings only. No corrective change was requested. The user authorised transition to Task 04 after this review; Task 03 remains uncommitted and unpushed as required.

## Remaining risk and follow-up

The 29 development/build-tool findings still require a separately scoped compatibility upgrade and testing pass; they do not appear in `npm audit --omit=dev`. Do not run a broad automatic audit fix against the current working tree. Secure mobile access remains deferred, and Tailscale Serve/Funnel remain disabled.

## Rollback

Rolling back to 8.4.1 would restore the critical vulnerability and is not an acceptable normal recovery action. If 8.4.3 causes a newly discovered compatibility problem, preserve this state, select another non-vulnerable aligned Capacitor release, update Android/Core/CLI together, and repeat the production audit, frontend gates, and Capacitor Doctor verification.
