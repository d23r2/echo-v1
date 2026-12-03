# ECHO-STAB-009 Secure backup automation and continuity

Status: **Verified**
Owner: User
Implementer: Codex
Reviewer: Independent Codex reviewer
Branch: codex/backup-continuity
Base commit: c87e29bd4297ef054c0766a90d9c0dcc3efc0dc0

## Objective and scope

Harden existing backup/restore scripts, automate secure single-user backups and
verify isolated restoration. Preserve authentication, Atlas/identity/personality,
configuration and approval/network boundaries. Reuse existing tools and recovery
evidence; no application source, dependencies or duplicate infrastructure.

## Required context and allowed paths

Follow AGENTS.md, the owner-approved canonical Master Development Plan and the
existing dual-agent workflow. Changes are limited to the existing backup/restore
entry points, shared scripts/echo_recovery.py, scripts/register_echo_backup.ps1,
scripts/tests/test_echo_recovery.py, docs/operations/backup_recovery.md,
DEVELOPMENT.md, PROGRESS.md and this task record. Operational snapshots, private
settings and detailed local handoffs remain outside the published checkpoint.

## Agent implementation notes

Use one cold-snapshot/manifest/SQLite helper behind the existing commands, new
isolated restore destinations and restored-session revocation. Freeze reviewed
tools for one native user-level daily schedule. Preserve existing source/private
changes and prior recovery evidence; no retention deletion or new spending.
Owner subsequently approved commit/push and a draft PR; no merge or Task 10.

## Implementation handoff

27 distinct targeted cases passed across applicable recorded runs: initial 23
cases (12.569s), six focused cases after the settings fix (4.787s, three new),
and one ownership regression (1.840s). No skips or weakened assertions.
Command: existing Python, from implementation root:
`python -I -B -m unittest discover -s scripts/tests -p test_echo_recovery.py -v`.
Focused invocations selected the settings/roundtrip/frozen-entry and ownership
cases. Ruff with backend/pyproject.toml, all three PowerShell parsers, diff checks
and the tracked-file secret scanner also passed. Existing application and real
MiniLM coverage remains applicable; no full local suite was repeated.

One real 34-file backup/isolated restore verified schema 12, all 84 application
table counts, credentials and post-operation live preservation. Original backend
resumed healthy; remote access remains disabled. Actual snapshot had zero
sessions; synthetic actual-AuthStore tests cover nonzero session revocation.
Daily 02:00 local schedule registered (Interactive/Limited, AC start, catch-up,
no stored OS password, wake or forced termination). Exact action passed manually;
first timed delivery remains unobserved. See the public recovery guide for rollback.

## Reviewer report

Independent review: **Verified**. Both confirmed P2 findings were resolved:
case-insensitive effective storage settings with correct environment precedence,
and native scheduled-task account-name/SID ownership equivalence. Final review
accepted applicable targeted results, real recovery and final native task settings.
No unresolved actionable implementation finding remained in the approved scope.

Milestone assessment covered functionality, regression evidence, security, purpose,
evidence quality, complexity, computation, cost, hardware and rollback. Continue
with existing hardware; backup/system partitions share one physical disk and
off-device protection/at-rest encryption are not verified. No purchase authorised.

## Resume checkpoint

Current: independently Verified; owner authorised isolated branch publication and
a draft PR. Verify the actual hosted CI for the published tip; local results do
not establish GitHub Actions success. Preserve private operational records.
No merge, deployment, Task 10 or remote access is authorised.

Separate documentation request: the approved 12-capability/Scientific Judgment
Engine/ATLAS research benchmark definitions were not found in the canonical
documents. Await their source text before extending Tasks 09–16; do not invent
requirements, renumber tasks or alter Tasks 17–21.
