"""Targeted backup/recovery regressions: disposable data, no model/network calls."""
import contextlib
import importlib.util
import json
import os
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("echo_recovery", REPO / "scripts" / "echo_recovery.py")
recovery = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recovery)
sys.path.insert(0, str(REPO / "backend"))
from app.auth import AuthStore  # noqa: E402


class FakeBackend:
    def __init__(self, running=True):
        self.running = running
        self.calls = []

    def info(self):
        return {"State":{"Running":self.running}, "Config":{"Env":[]}}

    def stop(self):
        self.calls.append("stop")
        self.running = False

    def start(self):
        self.calls.append("start")
        self.running = True


class RecoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.seed = tempfile.TemporaryDirectory(prefix="echo_recovery_seed_")
        cls.password = secrets.token_urlsafe(24)
        cls.seed_auth = Path(cls.seed.name) / "auth" / "credentials.sqlite3"
        store = AuthStore(str(cls.seed_auth))
        store.setup(cls.password)
        cls.seed_token = store.login(cls.password)

    @classmethod
    def tearDownClass(cls):
        cls.seed.cleanup()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="echo_recovery_case_")
        self.root = Path(self.temp.name).resolve()
        self.source = self.root / "source"
        self.data = self.source / "backend" / "data"
        self.data.mkdir(parents=True)
        for folder in ("chroma", "attachments", "auth"):
            (self.data / folder).mkdir()
        with contextlib.closing(sqlite3.connect(self.data / "echo.db")) as db, db:
            db.executescript("CREATE TABLE schema_version(id TEXT,version INTEGER);"
                             "INSERT INTO schema_version VALUES('singleton',12);"
                             "CREATE TABLE atlas_entries(id INTEGER,content TEXT);"
                             "INSERT INTO atlas_entries VALUES(1,'synthetic Atlas continuity');"
                             "CREATE TABLE identity(id INTEGER,content TEXT);"
                             "INSERT INTO identity VALUES(1,'synthetic identity');"
                             "CREATE TABLE personality(id INTEGER,content TEXT);"
                             "INSERT INTO personality VALUES(1,'synthetic personality');")
        with contextlib.closing(sqlite3.connect(self.data / "chroma" / "chroma.sqlite3")) as db, db:
            db.execute("CREATE TABLE mirror(id INTEGER)")
            db.execute("INSERT INTO mirror VALUES(1)")
        (self.data / "attachments" / "manifest.json").write_text("synthetic attachment", encoding="utf-8")
        shutil.copy2(self.seed_auth, self.data / "auth" / "credentials.sqlite3")
        self.secret = secrets.token_urlsafe(32)
        (self.source / "backend" / ".env").write_text("OPENAI_API_KEY=" + self.secret, encoding="utf-8")
        self.output = self.root / "backups"
        self.target = self.root / "restored"
        self.patch = mock.patch.object(recovery, "find_backend", return_value=None)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.temp.cleanup()

    def make_backup(self):
        return Path(recovery.backup(self.source, self.output, writers_stopped=True)["backup_path"])

    def edit_manifest(self, backup, change):
        manifest = recovery.read_json(backup / "manifest.json")
        change(manifest)
        recovery.write_json(backup / "manifest.json", manifest)

    def test_complete_roundtrip_preserves_atlas_identity_auth_and_revokes_only_restored_sessions(self):
        source_auth = AuthStore(str(self.data / "auth" / "credentials.sqlite3"))
        before = recovery.digest(self.data / "echo.db")
        backup = self.make_backup()
        result = recovery.restore(backup, self.target, self.source)
        self.assertTrue(result["credentials_preserved"])
        self.assertEqual(result["restored_sessions_revoked"], 1)
        restored_auth = AuthStore(str(self.target / "data" / "auth" / "credentials.sqlite3"))
        self.assertFalse(restored_auth.valid(self.seed_token))
        self.assertTrue(restored_auth.valid(restored_auth.login(self.password)))
        self.assertTrue(source_auth.valid(self.seed_token))
        self.assertEqual(recovery.digest(self.data / "echo.db"), before)
        self.assertEqual((self.target / "configuration" / "backend.env").read_text(), "OPENAI_API_KEY=" + self.secret)
        self.assertEqual((self.target / "data" / "attachments" / "manifest.json").read_text(), "synthetic attachment")
        with contextlib.closing(sqlite3.connect(self.target / "data" / "echo.db")) as db:
            self.assertEqual(db.execute("SELECT content FROM atlas_entries").fetchone()[0], "synthetic Atlas continuity")
            self.assertEqual(db.execute("SELECT count(*) FROM identity").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT count(*) FROM personality").fetchone()[0], 1)

    def test_no_quiescence_mode_is_rejected(self):
        with self.assertRaisesRegex(recovery.RecoveryError, "SELECT_QUIESCE"):
            recovery.backup(self.source, self.output)

    def test_running_backend_requires_explicit_quiesce(self):
        with mock.patch.object(recovery, "find_backend", return_value=FakeBackend()):
            with self.assertRaisesRegex(recovery.RecoveryError, "BACKEND_STILL_RUNNING"):
                recovery.backup(self.source, self.output, writers_stopped=True)

    def test_owned_backend_resumed_on_backup_failure(self):
        backend = FakeBackend()
        with mock.patch.object(recovery, "find_backend", return_value=backend):
            with mock.patch.object(recovery, "make_snapshot", side_effect=recovery.RecoveryError("TEST_FAILURE")):
                with self.assertRaisesRegex(recovery.RecoveryError, "TEST_FAILURE"):
                    recovery.backup(self.source, self.output, quiesce=True)
        self.assertEqual(backend.calls, ["stop", "start"])
        self.assertTrue(backend.running)
        self.assertFalse((self.output / "last-success.json").exists())
        self.assertEqual(recovery.read_json(self.output / "last-attempt.json")["code"], "TEST_FAILURE")

    def test_initially_stopped_backend_is_not_started(self):
        backend = FakeBackend(False)
        with mock.patch.object(recovery, "find_backend", return_value=backend):
            recovery.backup(self.source, self.output, quiesce=True)
        self.assertEqual(backend.calls, [])

    def test_overlapping_backups_are_rejected(self):
        with recovery.source_lock(self.source):
            with self.assertRaisesRegex(recovery.RecoveryError, "BACKUP_ALREADY_RUNNING"):
                with recovery.source_lock(self.source):
                    self.fail("Second lock acquired")

    def test_essential_auth_data_cannot_be_silently_omitted(self):
        (self.data / "auth" / "credentials.sqlite3").unlink()
        with self.assertRaisesRegex(recovery.RecoveryError, "ESSENTIAL_DATA_MISSING"):
            self.make_backup()

    def test_external_storage_configuration_is_rejected(self):
        with (self.source / "backend" / ".env").open("a") as stream:
            stream.write("\nAUTH_DB_PATH=../outside.sqlite3\n")
        with self.assertRaisesRegex(recovery.RecoveryError, "STORAGE_OUTSIDE_SNAPSHOT"):
            self.make_backup()

    def test_process_environment_storage_override_is_not_silently_omitted(self):
        for name in ("AUTH_DB_PATH", "DATABASE_URL", "CHROMA_DIR", "ATTACHMENTS_DIR"):
            value = "sqlite:///../outside.sqlite3" if name == "DATABASE_URL" else "../outside"
            with self.subTest(name=name), mock.patch.dict(os.environ, {name:value}):
                with self.assertRaisesRegex(recovery.RecoveryError, "STORAGE_OUTSIDE_SNAPSHOT"):
                    self.make_backup()

    def test_lowercase_dotenv_storage_keys_are_honored(self):
        (self.source / "backend" / ".env").write_text("auth_db_path=../outside.sqlite3\n")
        with self.assertRaisesRegex(recovery.RecoveryError, "STORAGE_OUTSIDE_SNAPSHOT"):
            self.make_backup()

    def test_docker_storage_uses_container_environment_not_host_override(self):
        with mock.patch.dict(os.environ, {"AUTH_DB_PATH":"../host-only.sqlite3"}):
            actual = recovery.validate_storage(self.source, {"auth_db_path":"/app/data/auth/credentials.sqlite3"})
        self.assertEqual(actual["AUTH_DB_PATH"], "/app/data/auth/credentials.sqlite3")

    def test_backup_root_inside_source_is_rejected(self):
        with self.assertRaisesRegex(recovery.RecoveryError, "UNSAFE_DESTINATION"):
            recovery.backup(self.source, self.data / "backups", writers_stopped=True)

    def test_unrelated_output_directory_is_not_repermissioned(self):
        self.output.mkdir()
        marker = self.output / "unrelated.txt"
        marker.write_text("keep")
        with self.assertRaisesRegex(recovery.RecoveryError, "OUTPUT_ROOT_NOT_MANAGED"):
            self.make_backup()
        self.assertEqual(marker.read_text(), "keep")

    def test_existing_destination_and_live_destination_never_overwritten(self):
        backup = self.make_backup()
        self.target.mkdir()
        marker = self.target / "keep.txt"
        marker.write_text("keep")
        for target in (self.target, self.data, self.source, REPO / "backend" / "data"):
            with self.subTest(target=target):
                with self.assertRaises(recovery.RecoveryError):
                    recovery.restore(backup, target, self.source)
        self.assertEqual(marker.read_text(), "keep")

    def test_tampered_or_missing_payload_rejected_before_destination_creation(self):
        backup = self.make_backup()
        path = backup / "data" / "attachments" / "manifest.json"
        path.write_text("tampered")
        with self.assertRaisesRegex(recovery.RecoveryError, "PAYLOAD_HASH_MISMATCH"):
            recovery.restore(backup, self.target, self.source)
        self.assertFalse(self.target.exists())
        path.unlink()
        with self.assertRaisesRegex(recovery.RecoveryError, "PAYLOAD_MISSING"):
            recovery.restore(backup, self.target, self.source)

    def test_manifest_traversal_absolute_unc_and_ads_rejected(self):
        backup = self.make_backup()
        original = recovery.read_json(backup / "manifest.json")
        for path in ("../outside", "data/../../outside", "/absolute", "C:/outside", "data/x:stream", "..\\outside", "//host/share"):
            with self.subTest(path=path):
                manifest = json.loads(json.dumps(original))
                manifest["files"][0]["path"] = path
                recovery.write_json(backup / "manifest.json", manifest)
                with self.assertRaises(recovery.RecoveryError):
                    recovery.restore(backup, self.target, self.source)
                self.assertFalse(self.target.exists())

    def test_unmanifested_extra_and_duplicate_paths_rejected(self):
        backup = self.make_backup()
        extra = backup / "unexpected.bin"
        extra.write_bytes(b"unexpected")
        with self.assertRaisesRegex(recovery.RecoveryError, "UNMANIFESTED_PAYLOAD"):
            recovery.restore(backup, self.target, self.source)
        extra.unlink()
        self.edit_manifest(backup, lambda m: m["files"].append(m["files"][0].copy()))
        with self.assertRaisesRegex(recovery.RecoveryError, "DUPLICATE_MANIFEST_PATH"):
            recovery.restore(backup, self.target, self.source)

    def test_corrupt_database_rejected_even_if_file_hash_is_updated(self):
        backup = self.make_backup()
        path = backup / "data" / "echo.db"
        path.write_bytes(b"not sqlite")
        def update(manifest):
            item = next(f for f in manifest["files"] if f["path"] == "data/echo.db")
            item.update(bytes=path.stat().st_size, sha256=recovery.digest(path))
        self.edit_manifest(backup, update)
        with self.assertRaises((recovery.RecoveryError, sqlite3.Error)):
            recovery.restore(backup, self.target, self.source)
        self.assertFalse(self.target.exists())

    def test_reparse_source_or_destination_rejected(self):
        other = self.root / "outside"
        other.mkdir()
        (other / "keep.txt").write_text("keep")
        link = self.data / "attachments" / "escape"
        if os.name == "nt":
            subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(other)], check=True, capture_output=True)
        else:
            link.symlink_to(other, target_is_directory=True)
        with self.assertRaisesRegex(recovery.RecoveryError, "REPARSE_PATH"):
            self.make_backup()
        with self.assertRaisesRegex(recovery.RecoveryError, "REPARSE_PATH"):
            recovery.external_path(link / "new", self.source)
        self.assertEqual((other / "keep.txt").read_text(), "keep")

    def test_task01_format_compatibility_without_repeating_real_restore(self):
        backup = self.make_backup()
        for file in (backup / "data" / "auth").iterdir():
            file.unlink()
        manifest = recovery.read_json(backup / "manifest.json")
        manifest["format"] = "echo-backup-v1"
        manifest["files"] = [f for f in manifest["files"] if not f["path"].startswith("data/auth/")
                             and f["path"] != "RECOVERY.md"]
        recovery.write_json(backup / "manifest.json", manifest)
        (backup / "RECOVERY.md").write_text("synthetic legacy note")
        result = recovery.restore(backup, self.target, self.source)
        self.assertFalse(result["credentials_preserved"])
        self.assertTrue(result["all_application_record_counts_match"])

    def test_automation_artifacts_are_frozen_and_tampering_rejected(self):
        artifact = recovery.stage_tools(self.source, self.output)
        path = Path(artifact["tools_path"]) / "backup_echo_data.ps1"
        path.write_text("tampered")
        with self.assertRaisesRegex(recovery.RecoveryError, "AUTOMATION_ARTIFACT_MISMATCH"):
            recovery.stage_tools(self.source, self.output)

    def test_frozen_backup_entry_point_can_use_its_managed_output_root(self):
        artifact = recovery.stage_tools(self.source, self.output)
        shell = shutil.which("powershell") if os.name == "nt" else shutil.which("pwsh")
        result = subprocess.run([shell, "-NoProfile", "-NonInteractive", "-File",
                                 str(Path(artifact["tools_path"]) / "backup_echo_data.ps1"),
                                 "-SourceRoot", str(self.source), "-OutputPath", str(self.output),
                                 "-PythonPath", sys.executable, "-WritersStopped"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "ok")

    def test_managed_backup_root_cannot_be_used_for_isolated_restore(self):
        backup = self.make_backup()
        with self.assertRaisesRegex(recovery.RecoveryError, "UNSAFE_DESTINATION"):
            recovery.restore(backup, self.output / "restored", self.source)

    def test_powershell_entry_points_and_force_refusal(self):
        backup = self.make_backup()
        shell = shutil.which("powershell") if os.name == "nt" else shutil.which("pwsh")
        self.assertIsNotNone(shell, "Existing PowerShell is required for this repository harness")
        base = [shell, "-NoProfile", "-NonInteractive", "-File", str(REPO / "scripts" / "restore_echo_data.ps1"),
                "-BackupPath", str(backup), "-DestinationPath", str(self.target), "-SourceRoot", str(self.source),
                "-PythonPath", sys.executable]
        result = subprocess.run(base + ["-Force"], capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.target.exists())
        result = subprocess.run(base, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(json.loads(result.stdout)["live_data_overwritten"])

    def test_stdout_does_not_contain_configuration_or_credential_values(self):
        import io
        stream = io.StringIO()
        with mock.patch.object(sys, "argv", ["echo_recovery.py", "backup", "--source", str(self.source),
                                            "--output", str(self.output), "--writers-stopped"]):
            with contextlib.redirect_stdout(stream):
                self.assertEqual(recovery.main(), 0)
        for private in (self.secret, self.password, self.seed_token):
            self.assertNotIn(private, stream.getvalue())

    def test_managed_root_removes_explicit_nonowner_grants(self):
        first = self.make_backup()
        if os.name == "nt":
            subprocess.run(["icacls", str(self.output), "/grant", "*S-1-1-0:R"], check=True, capture_output=True)
        else:
            self.output.chmod(0o777)
        second = self.make_backup()
        self.assertTrue(first.exists())
        if os.name == "nt":
            paths = [(self.output, "Directory"), (second / "data" / "auth" / "credentials.sqlite3", "File")]
            for path, kind in paths:
                literal = str(path).replace("'", "''")
                command = (f"$a=[System.IO.{kind}]::GetAccessControl('{literal}'); "
                           "$s=[System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value; "
                           "$bad=@($a.Access|Where-Object { $_.IdentityReference.Translate("
                           "[System.Security.Principal.SecurityIdentifier]).Value -ne $s }); "
                           "if ($bad.Count -ne 0) {exit 1}")
                result = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
                                        capture_output=True)
                self.assertEqual(result.returncode, 0)
        else:
            self.assertEqual(self.output.stat().st_mode & 0o777, 0o700)

    def test_schedule_owner_accepts_sid_or_account_but_not_other_identity(self):
        # Extract only the pure ownership function; never register/remove a task.
        script = str(REPO / "scripts" / "register_echo_backup.ps1").replace("'", "''")
        command = (
            "$tokens=$null;$errors=$null;"
            f"$ast=[System.Management.Automation.Language.Parser]::ParseFile('{script}',[ref]$tokens,[ref]$errors);"
            "$node=$ast.Find({param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] "
            "-and $n.Name -eq 'Test-EchoTaskOwnership'},$true);"
            ". ([scriptblock]::Create($node.Extent.Text));"
            "$me=[System.Security.Principal.WindowsIdentity]::GetCurrent();"
            "$task=[pscustomobject]@{Description='Echo Task 09 secure backup; fixture';"
            "Principal=[pscustomobject]@{UserId=$me.User.Value}};"
            "if (-not (Test-EchoTaskOwnership $task $me.User.Value)) {exit 1};"
            "$task.Principal.UserId=$me.Name;"
            "if (-not (Test-EchoTaskOwnership $task $me.User.Value)) {exit 2};"
            "$task.Principal.UserId='S-1-5-18';"
            "if (Test-EchoTaskOwnership $task $me.User.Value) {exit 3};"
            "$task.Principal.UserId='';"
            "if (Test-EchoTaskOwnership $task $me.User.Value) {exit 4};"
            "$task.Principal.UserId=$me.User.Value;$task.Description='unrelated';"
            "if (Test-EchoTaskOwnership $task $me.User.Value) {exit 5};"
            "$task.Description=$null;"
            "if (Test-EchoTaskOwnership $task $me.User.Value) {exit 6};"
            "$task.Description='Echo Task 09 secure backup; fixture';$task.Principal.UserId='S-1-invalid';"
            "if (Test-EchoTaskOwnership $task $me.User.Value) {exit 7}"
        )
        result = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
                                capture_output=True)
        self.assertEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
