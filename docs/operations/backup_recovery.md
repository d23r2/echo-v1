# Secure Echo backup and isolated recovery

Task 09 extends the existing `backup_echo_data.ps1` / `restore_echo_data.ps1`
commands through one shared helper. No application/memory/authentication system,
provider, model or dependency is added. Reuse Task 01's verified cold-copy and
isolated-restore evidence; its original backup remains untouched.

## Backup contract

Use an existing project Python environment (or explicitly supply `-PythonPath`).
The helper does not install tools or import models/providers. Backup uses the
already-declared python-dotenv to validate storage paths; restore is stdlib only.

```powershell
# From the reviewed implementation checkout; SourceRoot is the actual live repo.
.\scripts\backup_echo_data.ps1 -SourceRoot '<live Echo checkout>' -QuiesceDocker
# Manual/offline alternative, only after all writers are stopped:
.\scripts\backup_echo_data.ps1 -SourceRoot '<Echo checkout>' -WritersStopped -OutputPath '<private external directory>'
```

Default output is `D:\EchoSecureBackups\Task09`, not inside the source/data tree.
An existing unrelated nonempty output folder is refused; do not pass a drive root
or the original Task 01 directory. Managed roots are bound to one source checkout.
Output must be outside every known Git worktree; reparse/junction paths are refused.

`-QuiesceDocker` identifies only the backend with the matching Compose working
directory and `/app/data` bind mount. It stops a running backend, verifies a clean
exit, then resumes the exact same container in a finally block even on backup
failure. A previously stopped backend stays stopped. No Compose recreation,
unrelated container stop, image change or network change occurs. Other manual
writers must remain stopped. A cross-output-root source lock prevents overlap.

Each completed snapshot includes:

- All essential backend data, including Atlas SQLite, Chroma, attachments,
  identity/personality/project records and authentication credentials/session hashes.
  Historical `backups` / `pre-restore-*` directories and the lock are excluded.
- Standalone consistent copies of Echo/auth SQLite through SQLite's backup API;
  no incomplete live WAL copy. Chroma/files are copied with backend writers stopped.
- Private runtime `.env` files, relevant Compose/nginx/SearXNG configuration and
  actual Docker runtime environment, without printing their values.
- HEAD-only Git history bundle, private tracked working patch/untracked files and
  the exact recovery tools. Other branches/stashes/external project directories
  are intentionally not exported; preserve those separately.
- Complete payload SHA-256/size manifest, database integrity/foreign-key/schema/
  table-count evidence and recovery instructions. Only verified snapshots receive
  a final `backup-*` name and update `last-success.json`; failures retain incomplete
  staging for diagnosis. No automatic backup deletion or retention pruning.

Unsupported/custom storage outside `backend/data` fails closed rather than silently
omitting it. Explicitly extend the approved snapshot scope before using such storage.
Do not rely on a success message without the completed manifest/verification evidence.

## Privacy and security boundary

New managed roots/snapshot directories use an exact protected current-user DACL
on Windows (0700/0600 on Unix). Old explicit non-owner grants are removed from the
managed root. Copies inherit the private destination's permissions. Existing live
data directory permissions and Task 01/08 backup permissions are not rewritten.
No password, key, token, file content or database row is printed in reports.

This is filesystem access protection, **not at-rest encryption**. Administrators,
the backup account, malware running as that account and physical access to an
unencrypted disk remain outside that protection. Do not claim BitLocker/encryption
or off-device recovery without evidence. Protect exports on any new device before
copying credentials/private memories; key-managed encryption needs its own approved
recovery design, not an improvised password/key file beside the backup.

## Isolated restoration

```powershell
.\scripts\restore_echo_data.ps1 -BackupPath '<complete backup folder>' `
  -DestinationPath '<NEW isolated directory>' -SourceRoot '<live Echo checkout>'
```

The target must not exist and must be outside live/source/worktree and backup
paths. The legacy `-Force` bypass is rejected. All manifest paths, payload hashes,
SQLite integrity and recorded schema/counts are checked before target creation.
Duplicate, traversal, absolute, ADS, junction, missing and unexpected payloads
are rejected. Copies are verified again; application table counts must match.

Credentials remain identical, but restored **session hashes are deleted only in
the isolated copy**, so an old browser/bearer session cannot become active after
recovery. The source backup and running auth store remain unchanged. Fresh login
uses the existing password. Task 01's pre-auth `echo-backup-v1` layout is accepted,
but its result honestly reports that authentication data is absent.

Read the new `RESTORE_VERIFIED.json`. No restored app is launched and no live
promotion is automated. Before any separately approved promotion, stop writers,
retain a fresh safety snapshot and preserve current-user permissions on auth and
configuration. Restore staged data/config selectively; do not overwrite newer
configuration or private changes blindly. Source recovery uses the included Git
bundle/working patch and private untracked files without publishing them.

## Native automation (no AI credits or OS password)

```powershell
.\scripts\register_echo_backup.ps1 -SourceRoot '<live Echo checkout>' -DailyAt '02:00' -PlanOnly
# After reviewing the plan and independent script review:
.\scripts\register_echo_backup.ps1 -SourceRoot '<live Echo checkout>' -DailyAt '02:00'
# Rollback only the owned schedule; leave snapshots/tools intact:
.\scripts\register_echo_backup.ps1 -Remove
```

The single `Echo Secure Backup` task uses the current user's interactive token,
Limited privileges, daily local 02:00, AC-power start, missed-run catch-up and no
wake. It does not store a Windows password or run an agent. It finishes a running
backup if AC is disconnected and avoids forced termination while the backend is
paused. Concurrent task instances are ignored; source locking also covers manual
runs. If the user is logged out, Docker unavailable or the machine remains on
battery, a backup can be delayed; review Task Scheduler status and last-success
age. No unattended availability guarantee is claimed.

The action runs hash-addressed frozen copies of reviewed tools in the private
backup root, not a changing development worktree. Re-registration updates only
this task after ownership checks. If Windows denies registration, stop and report
the exact approval needed; do not elevate or change unrelated tasks automatically.
Retain the implementation worktree and existing backups. Branch publication is
owner-authorised; merging and live recovery promotion require separate approval.

## Targeted verification and remaining recovery limit

```powershell
& '<existing Python>' -I -B -m unittest discover -s scripts/tests -p test_echo_recovery.py -v
```

The synthetic harness tests complete continuity, the real auth service using
synthetic credentials, session revocation, corrupt/tampered manifests/data,
path/reparse/overwrite guards, source locking, backend cleanup and wrapper safety.
No semantic retrieval mock replaces real MiniLM tests; those unchanged tests and
full application regression evidence are reused, not rerun for these scripts.

C: and D: were observed as partitions on physical Disk 0. D: is useful for logical
rollback but is **not** protection against whole-disk/laptop loss. Budget remains
A$0. Continue with current hardware for development; prepare an independently
protected backup location before claiming disaster/device-loss continuity.
No hardware purchase, cloud transfer, encryption claim or Task 10 is authorised.

## Task 09 verification checkpoint — 3 December 2026

Independent review verified the implementation after correcting effective-setting
precedence/case handling and Windows scheduled-task owner-name/SID matching.
There are 27 distinct passing targeted cases across the recorded applicable runs;
lint, PowerShell parsing, diff checks and the required secret scan passed locally.
Existing application/real-embedding evidence remains applicable and was not rerun.

A real 34-file cold snapshot and isolated restoration verified schema 12, all 84
application table counts and credential preservation. Post-operation live data
and credentials were unchanged and the original backend resumed healthy. The
restored session table was empty; the real snapshot had zero sessions, while
synthetic actual-AuthStore coverage verifies nonzero restored-session revocation.
Private payloads, source patches, paths and detailed operational evidence remain
outside Git. Remote access remains disabled.

The daily 02:00 local Interactive/Limited task is registered with the documented
AC/catch-up settings. Its exact action succeeded manually; first timed delivery
has not been observed. Hosted CI results must be verified separately on the draft
PR; the local evidence does not assert that GitHub Actions passed.
