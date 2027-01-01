"""Disposable native publisher checks; stdlib only, never registers production tasks."""
import argparse
import ctypes
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from contextlib import contextmanager
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PUBLISHER = REPO / "scripts/publish_host_resources.ps1"
REGISTER = REPO / "scripts/register_host_resources.ps1"
PS = Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
HIDDEN = 0x08000000 if os.name == "nt" else 0
ROOT = Path(os.environ.get("ECHO_LIFECYCLE_TEST_ROOT", str(Path(tempfile.gettempdir()) / "echo-host-lifecycle-tests")))
PS_ENV = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}
# Do not feed PowerShell7 modules to a Windows PowerShell5 child via Python.
# With this child-only variable absent, Windows supplies its normal OS module path.


def command(root, action, script=PUBLISHER):
    return [str(PS), "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden",
            "-File", str(script), "-OutputDirectory", str(root), action]


def invoke(root, action, *, ok=True):
    result = subprocess.run(command(root, action), capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=20, creationflags=HIDDEN, env=PS_ENV)
    if ok and result.returncode:
        raise AssertionError(result.stderr)
    return result


def initialize(root):
    return json.loads(invoke(root, "-Initialize").stdout)


def spawn(root, tag="worker"):
    out = (root / (tag + ".out")).open("wb")
    err = (root / (tag + ".err")).open("wb")
    p = subprocess.Popen(command(root, "-Continuous"), stdout=out, stderr=err, creationflags=HIDDEN, env=PS_ENV)
    out.close()
    err.close()
    return p


def wait_sample(root, p, *, generation=None, timeout=15, misses=None):
    deadline = time.monotonic() + timeout
    path = root / "observations/snapshot.json"
    while time.monotonic() < deadline:
        if p.poll() is not None:
            raise AssertionError("worker exited before expected sample")
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (FileNotFoundError, PermissionError):
            if misses is not None:
                misses.append(time.monotonic())
        else:
            if generation is None or value["generation"] == generation:
                return value
        time.sleep(.01)
    raise AssertionError("sample timeout")


def stop(root, p):
    invoke(root, "-Stop")
    if p.wait(timeout=5) != 0:
        raise AssertionError("worker stop failed")
    if (root / "observations/snapshot.json").exists():
        raise AssertionError("snapshot survived clean shutdown")


def native_command(code, **variables):
    return subprocess.run([str(PS), "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", code],
                          env={**PS_ENV, **variables}, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=30, creationflags=HIDDEN)


@contextmanager
def snapshot_reader(path, *, delete_shared=False):
    """A real Windows reader; no delete-sharing reproduces replacement contention."""
    from ctypes import wintypes as w
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, ctypes.c_void_p,
                                  w.DWORD, w.DWORD, w.HANDLE]
    kernel.CreateFileW.restype = w.HANDLE
    kernel.CloseHandle.argtypes = [w.HANDLE]
    handle = kernel.CreateFileW(str(path), 0x80000000, 3 | (4 if delete_shared else 0), None, 3, 0x80, None)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        yield kernel, handle
    finally:
        kernel.CloseHandle(handle)


@unittest.skipUnless(os.name == "nt", "Native Windows lifecycle verification")
class PublisherTests(unittest.TestCase):
    def setUp(self):
        ROOT.mkdir(parents=True, exist_ok=True)
        self.root = ROOT / ("case-" + uuid.uuid4().hex)
        self.pin = initialize(self.root)["publisher_session"]
        self.children = []

    def tearDown(self):
        for p in self.children:
            if p.poll() is None:
                try:
                    stop(self.root, p)
                except Exception:
                    p.kill()  # Only a child created and tracked by this disposable test.
                    p.wait(timeout=5)

    def launch(self):
        p = spawn(self.root, str(len(self.children)))
        self.children.append(p)
        return p

    def test_clean_stop_persists_and_explicit_resume_recovers(self):
        p = self.launch()
        first = wait_sample(self.root, p)
        stop(self.root, p)
        result = invoke(self.root, "-Continuous")
        self.assertIn("OWNER_STOP_LATCHED", result.stdout)
        self.assertFalse((self.root / "observations/snapshot.json").exists())
        invoke(self.root, "-Resume")
        second = self.launch()
        recovered = wait_sample(self.root, second)
        self.assertEqual(recovered["publisher_session"], self.pin)
        self.assertEqual(recovered["generation"], first["generation"] + 1)
        self.assertNotEqual(recovered["publisher_run"], first["publisher_run"])

    def test_held_reader_expires_unchanged_then_same_run_recovers(self):
        p = self.launch()
        wait_sample(self.root, p)
        path = self.root / "observations/snapshot.json"
        with snapshot_reader(path):
            frozen = path.read_bytes()
            value = json.loads(frozen)
            spec = importlib.util.spec_from_file_location(
                "isolated_host_protocol", REPO / "backend/app/services/host_resources.py")
            reader = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(reader)
            reader._read_only_mount = lambda _: True  # Windows fixture only; real RO Linux remains a separate gate.
            reader.read_host_sample(str(path), self.pin)
            time.sleep(2.3)
            self.assertIsNone(p.poll())
            self.assertEqual(path.read_bytes(), frozen)
            with self.assertRaises(reader.HostResourceUnavailable) as caught:
                reader.read_host_sample(str(path), self.pin)
            self.assertEqual(caught.exception.code, "STALE_OR_FUTURE")
        deadline = time.monotonic() + 4
        while True:
            recovered = wait_sample(self.root, p)
            if recovered["sequence"] > value["sequence"]:
                break
            self.assertLess(time.monotonic(), deadline)
            time.sleep(.01)
        self.assertEqual(recovered["publisher_run"], value["publisher_run"])
        self.assertEqual(recovered["generation"], value["generation"])
        self.assertGreater(recovered["observed_unix_ms"], value["observed_unix_ms"])
        reader.read_host_sample(str(path), self.pin)
        stop(self.root, p)
        self.assertIn("SNAPSHOT_CONTENTION", (self.root / "0.out").read_text())
        self.assertIn("SNAPSHOT_PUBLICATION_RECOVERED", (self.root / "0.out").read_text())
        self.assertEqual(list(path.parent.glob("*.tmp")), [])

    def test_delete_shared_reader_retains_atomic_old_object(self):
        from ctypes import wintypes as w
        p = self.launch()
        wait_sample(self.root, p)
        path = self.root / "observations/snapshot.json"
        with snapshot_reader(path, delete_shared=True) as (kernel, handle):
            frozen = path.read_bytes()
            time.sleep(2.2)
            current = wait_sample(self.root, p)
            self.assertGreater(current["sequence"], json.loads(frozen)["sequence"])
            kernel.ReadFile.argtypes = [w.HANDLE, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD), ctypes.c_void_p]
            buffer = ctypes.create_string_buffer(2048)
            count = w.DWORD()
            self.assertTrue(kernel.ReadFile(handle, buffer, len(buffer), ctypes.byref(count), None))
            self.assertEqual(buffer.raw[:count.value], frozen)
            self.assertIsNone(p.poll())

    def test_short_sharing_conflict_retries_within_one_attempt(self):
        definition = PUBLISHER.read_text().split("Add-Type -TypeDefinition @'", 1)[1].split("'@", 1)[0]
        definition += r'''
public static class ShortReaderFixture {
 public static object[] Run(string path) {
  string pin = new string('a',32), run = new string('b',32);
  EchoHostMemoryNative.WriteSnapshot(path,pin,123,1,true,1,run);
  string before = System.IO.File.ReadAllText(path);
  var held = new System.IO.FileStream(path,System.IO.FileMode.Open,System.IO.FileAccess.Read,System.IO.FileShare.ReadWrite);
  var release = new System.Threading.Thread(delegate() { System.Threading.Thread.Sleep(40); held.Dispose(); });
  release.Start();
  var watch = System.Diagnostics.Stopwatch.StartNew();
  bool result;
  try { result = EchoHostMemoryNative.WriteSnapshot(path,pin,123,2,true,1,run); }
  finally { release.Join(); held.Dispose(); }
  return new object[] { result, watch.ElapsedMilliseconds, before, System.IO.File.ReadAllText(path) };
 }
}
'''
        source = self.root / "fixture.cs"
        source.write_text(definition)
        result = native_command(r'''
Add-Type -TypeDefinition ([IO.File]::ReadAllText($env:ECHO_DEFINITION))
[ShortReaderFixture]::Run($env:ECHO_SNAPSHOT) | ConvertTo-Json -Compress
''', ECHO_DEFINITION=str(source), ECHO_SNAPSHOT=str(self.root / "observations/snapshot.json"))
        self.assertEqual(result.returncode, 0, result.stderr)
        published, elapsed, before, after = json.loads(result.stdout)
        self.assertTrue(published)
        self.assertLess(elapsed, 500)  # Outer scheduling guard; production retry budget remains100ms.
        self.assertEqual(json.loads(before)["sequence"], 1)
        self.assertEqual(json.loads(after)["sequence"], 2)

    def test_bounded_mode_contention_reports_failure(self):
        root = self.root / "bounded-sharing"
        p = subprocess.Popen(command(root, "-Samples") + ["2"], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, env=PS_ENV, creationflags=HIDDEN)
        path = root / "snapshot.json"
        deadline = time.monotonic() + 10
        try:
            while not path.exists():
                self.assertIsNone(p.poll())
                self.assertLess(time.monotonic(), deadline)
                time.sleep(.01)
            with snapshot_reader(path):
                frozen = path.read_bytes()
                out, err = p.communicate(timeout=10)
                self.assertNotEqual(p.returncode, 0)
                self.assertIn(b"SNAPSHOT_CONTENTION", err)
                self.assertEqual(path.read_bytes(), frozen)
        finally:
            if p.poll() is None:
                p.kill()  # This owned disposable bounded test process only.
                p.wait(timeout=5)

    def test_nonsharing_error_is_fatal_with_stage_diagnostic(self):
        definition = PUBLISHER.read_text().split("Add-Type -TypeDefinition @'", 1)[1].split("'@", 1)[0]
        source = self.root / "fatal-fixture.cs"
        source.write_text(definition)
        path = self.root / "observations/snapshot.json"
        path.mkdir()  # Isolated destination-type error; do not silently treat it as contention.
        result = native_command(r'''
$ErrorActionPreference='Stop'
Add-Type -TypeDefinition ([IO.File]::ReadAllText($env:ECHO_DEFINITION))
try {
 [EchoHostMemoryNative]::WriteSnapshot($env:ECHO_SNAPSHOT,('a'*32),123,1,$true,1,('b'*32)) | Out-Null
 @{failed=$false} | ConvertTo-Json -Compress
} catch { @{failed=$true;message=$_.Exception.InnerException.Message} | ConvertTo-Json -Compress }
''', ECHO_DEFINITION=str(source), ECHO_SNAPSHOT=str(path))
        self.assertEqual(result.returncode, 0, result.stderr)
        value = json.loads(result.stdout)
        self.assertTrue(value["failed"])
        self.assertTrue(value["message"].startswith("SNAPSHOT_MOVE_IO_"), value)
        self.assertEqual(list(path.parent.glob("*.tmp")), [])

    def test_cleanup_lock_cannot_mask_primary_write_error(self):
        p = self.launch()
        wait_sample(self.root, p)
        folder = self.root / "observations"
        path = folder / "snapshot.json"
        saved = self.root / "original-observations-acl.txt"
        try:
            with snapshot_reader(path):
                denied = native_command(r'''
$ErrorActionPreference='Stop'
$acl=[IO.Directory]::GetAccessControl($env:ECHO_FOLDER,[Security.AccessControl.AccessControlSections]::Access)
$acl.GetSecurityDescriptorSddlForm([Security.AccessControl.AccessControlSections]::Access) | Set-Content -LiteralPath $env:ECHO_ACL
$sid=[Security.Principal.WindowsIdentity]::GetCurrent().User
$rule=[Security.AccessControl.FileSystemAccessRule]::new($sid,([Security.AccessControl.FileSystemRights]::WriteData -bor [Security.AccessControl.FileSystemRights]::AppendData),[Security.AccessControl.AccessControlType]::Deny)
$acl.AddAccessRule($rule)
[IO.Directory]::SetAccessControl($env:ECHO_FOLDER,$acl)
''', ECHO_FOLDER=str(folder), ECHO_ACL=str(saved))
                self.assertEqual(denied.returncode, 0, denied.stderr)
                p.wait(timeout=5)
                self.assertNotEqual(p.returncode, 0)
                self.assertIn("SNAPSHOT_WRITE_TEMP_IO_5", (self.root / "0.err").read_text())
                self.assertIn("SNAPSHOT_REMOVE_FAILED", (self.root / "0.out").read_text())
        finally:
            if saved.exists():
                restored = native_command(r'''
$ErrorActionPreference='Stop'
$acl=[IO.Directory]::GetAccessControl($env:ECHO_FOLDER,[Security.AccessControl.AccessControlSections]::Access)
$acl.SetSecurityDescriptorSddlForm(([IO.File]::ReadAllText($env:ECHO_ACL)).Trim(),[Security.AccessControl.AccessControlSections]::Access)
[IO.Directory]::SetAccessControl($env:ECHO_FOLDER,$acl)
''', ECHO_FOLDER=str(folder), ECHO_ACL=str(saved))
                self.assertEqual(restored.returncode, 0, restored.stderr)

    def test_duplicate_and_concurrent_resume_cannot_touch_active_lease(self):
        p = self.launch()
        first = wait_sample(self.root, p)
        generation = (self.root / "generation.json").read_bytes()
        duplicate = invoke(self.root, "-Continuous", ok=False)
        self.assertNotEqual(duplicate.returncode, 0)
        self.assertIn("PUBLISHER_ALREADY_RUNNING", duplicate.stderr)
        self.assertNotEqual(invoke(self.root, "-Resume", ok=False).returncode, 0)
        current = wait_sample(self.root, p)
        self.assertEqual(current["publisher_run"], first["publisher_run"])
        self.assertEqual(current["publisher_pid"], p.pid)
        self.assertEqual((self.root / "generation.json").read_bytes(), generation)

    def test_crash_restart_uses_same_pin_and_new_generation(self):
        p = self.launch()
        first = wait_sample(self.root, p)
        p.kill()
        p.wait(timeout=5)
        self.assertTrue((self.root / "observations/snapshot.json").exists())
        second = self.launch()
        recovered = wait_sample(self.root, second, generation=first["generation"] + 1)
        self.assertEqual(recovered["publisher_session"], self.pin)
        self.assertNotEqual(recovered["publisher_run"], first["publisher_run"])

    def test_missing_journal_is_not_implicitly_reinitialized(self):
        identity = (self.root / "identity.json").read_bytes()
        (self.root / "generation.json").unlink()
        self.assertNotEqual(invoke(self.root, "-Continuous", ok=False).returncode, 0)
        self.assertFalse((self.root / "generation.json").exists())
        self.assertEqual((self.root / "identity.json").read_bytes(), identity)

    def test_corrupt_journal_invalidates_previous_lease_only_after_lock(self):
        p = self.launch()
        wait_sample(self.root, p)
        p.kill()
        p.wait(timeout=5)
        (self.root / "generation.json").write_text("{}", encoding="utf-8")
        self.assertNotEqual(invoke(self.root, "-Continuous", ok=False).returncode, 0)
        self.assertFalse((self.root / "observations/snapshot.json").exists())
        self.assertEqual((self.root / "generation.json").read_text(), "{}")

    def test_invalid_generation_types_fail_closed(self):
        for value in [True, "1", -1, 1.5, 2**63-1]:
            with self.subTest(value=value):
                (self.root / "generation.json").write_text(json.dumps({"version": 2, "generation": value}))
                self.assertNotEqual(invoke(self.root, "-Continuous", ok=False).returncode, 0)
                self.assertFalse((self.root / "observations/snapshot.json").exists())

    def test_identity_source_and_session_tampering_denied(self):
        path = self.root / "identity.json"
        identity = json.loads(path.read_text())
        for key, value in [("publisher_sha256", "0"*64), ("publisher_session", ["a"*32]),
                           ("version", "2"), ("owner_sid", "S-1-5-21-0-0-0-99999")]:
            with self.subTest(key=key):
                path.write_text(json.dumps({**identity, key: value}))
                self.assertNotEqual(invoke(self.root, "-Continuous", ok=False).returncode, 0)
        path.write_text(json.dumps(identity))

    def test_legacy_bounded_snapshot_retained_and_limits_preserved(self):
        root = ROOT / ("legacy-" + uuid.uuid4().hex)
        args = command(root, "-Samples") + ["2"]
        subprocess.run(args, check=True, capture_output=True, creationflags=HIDDEN, timeout=20, env=PS_ENV)
        value = json.loads((root / "snapshot.json").read_text())
        self.assertEqual(value["version"], 1)
        self.assertEqual(value["sequence"], 2)
        self.assertNotIn("generation", value)
        bad = ROOT / ("too-many-" + uuid.uuid4().hex)
        p = subprocess.run(command(bad, "-Samples") + ["601"], capture_output=True,
                           creationflags=HIDDEN, timeout=20, env=PS_ENV)
        self.assertNotEqual(p.returncode, 0)
        self.assertFalse(bad.exists())

    def test_native_plan_is_limited_logon_and_no_registered_task(self):
        args = [str(PS), "-NoProfile", "-NonInteractive", "-File", str(REGISTER),
                "-ControlDirectory", str(self.root), "-PlanOnly"]
        p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", creationflags=HIDDEN, timeout=30, env=PS_ENV)
        self.assertEqual(p.returncode, 0, p.stderr)
        plan = json.loads(p.stdout)
        self.assertFalse(plan["registered"])
        xml = Path(plan["plan"]).read_text(encoding="utf-16")
        self.assertIn("<LogonTrigger>", xml)
        self.assertIn("<RunLevel>LeastPrivilege</RunLevel>", xml)
        self.assertIn("<LogonType>InteractiveToken</LogonType>", xml)
        self.assertIn("<MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>", xml)
        self.assertIn("<ExecutionTimeLimit>PT0S</ExecutionTimeLimit>", xml)
        self.assertNotIn("<RestartOnFailure>", xml)
        self.assertIn("-Supervise", xml)
        self.assertEqual(plan["restart_attempts"], 3)
        self.assertEqual(plan["outer_scheduler_restart_count"], 0)
        self.assertEqual(plan["restart_mechanism"], "owned_supervisor")
        self.assertIn("<WakeToRun>false</WakeToRun>", xml)

    def test_supervisor_budget_stop_and_single_parent(self):
        result = native_command(r'''
$ErrorActionPreference='Stop'
$tokens=$null;$errors=$null
$ast=[Management.Automation.Language.Parser]::ParseFile($env:ECHO_REGISTER,[ref]$tokens,[ref]$errors)
$names=@('Assert-ExecutablePath','Invoke-TelemetrySupervisor')
foreach($f in $ast.FindAll({param($node)$node -is [Management.Automation.Language.FunctionDefinitionAst]},$true)) {
 if($names -contains $f.Name){. ([ScriptBlock]::Create($f.Extent.Text))}
}
$script:starts=0;$script:waits=0
function Start-TelemetryWorker {
 $script:starts++
 $p=[pscustomobject]@{ExitCode=1}
 $p|Add-Member ScriptMethod WaitForExit {}
 $p|Add-Member ScriptMethod Dispose {}
 return $p
}
function Wait-TelemetryRestart {$script:waits++;return $true}
$exhausted=Invoke-TelemetrySupervisor $env:ECHO_ROOT 'unused' 'unused'
if($exhausted -ne 1 -or $script:starts -ne 4 -or $script:waits -ne 3){throw 'RETRY_BUDGET_FAILED'}
$script:starts=0
function Wait-TelemetryRestart {return $false}
$stopped=Invoke-TelemetrySupervisor $env:ECHO_ROOT 'unused' 'unused'
if($stopped -ne 0 -or $script:starts -ne 1){throw 'BACKOFF_STOP_FAILED'}
$held=[IO.FileStream]::new((Join-Path $env:ECHO_ROOT 'supervisor.lock'),[IO.FileMode]::Open,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None)
try {
 $denied=$false
 try{Invoke-TelemetrySupervisor $env:ECHO_ROOT 'unused' 'unused'|Out-Null}catch{$denied=$_.Exception.Message -match 'SUPERVISOR_ALREADY_RUNNING'}
 if(-not $denied -or $script:starts -ne 1){throw 'DUPLICATE_PARENT_FAILED'}
}finally{$held.Dispose()}
@{budget=$true;stop=$true;duplicate_parent=$true}|ConvertTo-Json -Compress
''', ECHO_REGISTER=str(REGISTER), ECHO_ROOT=str(self.root))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('"budget":true', result.stdout)

    def test_rollback_stops_owned_worker_without_deleting_control_data(self):
        p = self.launch()
        wait_sample(self.root, p)
        identity = (self.root / "identity.json").read_bytes()
        args = [str(PS), "-NoProfile", "-NonInteractive", "-File", str(REGISTER),
                "-ControlDirectory", str(self.root), "-Remove"]
        r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", creationflags=HIDDEN, timeout=30, env=PS_ENV)
        self.assertEqual(r.returncode, 0, r.stderr)
        p.wait(timeout=5)
        self.assertFalse((self.root / "observations/snapshot.json").exists())
        self.assertTrue((self.root / "stop.request").exists())
        self.assertEqual((self.root / "identity.json").read_bytes(), identity)

    def test_untrusted_state_file_acl_is_rejected(self):
        path = self.root / "generation.json"
        original = self.root / "original-acl.txt"
        changed = native_command(r"""
$ErrorActionPreference='Stop'
$acl=Get-Acl -LiteralPath $env:ECHO_PATH
[IO.File]::WriteAllText($env:ECHO_ORIGINAL,$acl.Sddl)
$principal=[Security.Principal.SecurityIdentifier]::new('S-1-5-32-545')
$acl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new($principal,'Write','Allow'))
Set-Acl -LiteralPath $env:ECHO_PATH -AclObject $acl
""", ECHO_PATH=str(path), ECHO_ORIGINAL=str(original))
        self.assertEqual(changed.returncode, 0, changed.stderr)
        try:
            result = invoke(self.root, "-Continuous", ok=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("UNTRUSTED_FILE", result.stderr)
        finally:
            restored = native_command(r"""
$ErrorActionPreference='Stop';$acl=Get-Acl -LiteralPath $env:ECHO_PATH
$acl.SetSecurityDescriptorSddlForm([IO.File]::ReadAllText($env:ECHO_ORIGINAL))
Set-Acl -LiteralPath $env:ECHO_PATH -AclObject $acl
""", ECHO_PATH=str(path), ECHO_ORIGINAL=str(original))
            self.assertEqual(restored.returncode, 0, restored.stderr)

    def test_reparse_executable_is_rejected_before_staging(self):
        code = self.root / "code"
        code.mkdir()
        (code / "publish_host_resources.ps1").write_bytes(PUBLISHER.read_bytes())
        alias = self.root / "alias"
        created = native_command(
            "New-Item -ItemType Junction -Path $env:ECHO_ALIAS -Target $env:ECHO_CODE | Out-Null",
            ECHO_ALIAS=str(alias), ECHO_CODE=str(code))
        self.assertEqual(created.returncode, 0, created.stderr)
        try:
            p = subprocess.run([str(PS), "-NoProfile", "-NonInteractive", "-File", str(REGISTER),
                                "-ControlDirectory", str(self.root), "-PublisherScript",
                                str(alias / "publish_host_resources.ps1"), "-PlanOnly"],
                               env=PS_ENV, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=20, creationflags=HIDDEN)
            self.assertNotEqual(p.returncode, 0)
            self.assertIn("EXECUTABLE_REPARSE_REJECTED", p.stderr)
        finally:
            assert alias.resolve().is_relative_to(self.root.resolve())
            os.rmdir(alias)  # Remove only this owned junction, never recurse into its target.

    def test_modified_scheduler_action_is_never_overwritten(self):
        result = native_command(r"""
$ErrorActionPreference='Stop'
function Get-ScheduledTask {
 [CmdletBinding()]param($TaskName,$TaskPath)
 $identity=Get-Content -Raw (Join-Path $env:ECHO_ROOT 'identity.json')|ConvertFrom-Json
 [pscustomobject]@{
  TaskName='Echo Host Resource Telemetry'
  Description=('Echo host telemetry v2; source='+$env:ECHO_ROOT+'; hash='+$identity.publisher_sha256)
  Principal=[pscustomobject]@{UserId=[Security.Principal.WindowsIdentity]::GetCurrent().User.Value;LogonType='Interactive';RunLevel='Limited'}
  Actions=@([pscustomobject]@{Execute=(Join-Path $env:SystemRoot 'System32/WindowsPowerShell/v1.0/powershell.exe');Arguments='changed';WorkingDirectory=$env:ECHO_ROOT})
 }
}
function Register-ScheduledTask {throw 'UNEXPECTED_TASK_MUTATION'}
function Unregister-ScheduledTask {throw 'UNEXPECTED_TASK_MUTATION'}
& $env:ECHO_REGISTER -ControlDirectory $env:ECHO_ROOT -PublisherScript $env:ECHO_PUBLISHER -Register
""", ECHO_ROOT=str(self.root), ECHO_REGISTER=str(REGISTER), ECHO_PUBLISHER=str(PUBLISHER))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("UNRELATED_OR_MODIFIED_TASK_NOT_CHANGED", result.stderr)
        self.assertNotIn("UNEXPECTED_TASK_MUTATION", result.stderr)

    def test_scheduler_query_failure_cannot_stage_or_mutate_any_task(self):
        for flag in ("-Register", "-Remove"):
            with self.subTest(flag=flag):
                result = native_command(r"""
$ErrorActionPreference='Stop'
function Get-ScheduledTask {throw 'SCHEDULER_QUERY_FAILED'}
function Register-ScheduledTask {throw 'UNEXPECTED_TASK_MUTATION'}
function Unregister-ScheduledTask {throw 'UNEXPECTED_TASK_MUTATION'}
$flags=@{ControlDirectory=$env:ECHO_ROOT;PublisherScript=$env:ECHO_PUBLISHER}
if ($env:ECHO_FLAG -eq '-Register') {$flags.Register=$true} else {$flags.Remove=$true}
& $env:ECHO_REGISTER @flags
""", ECHO_ROOT=str(self.root), ECHO_REGISTER=str(REGISTER),
                                        ECHO_PUBLISHER=str(PUBLISHER), ECHO_FLAG=flag)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("SCHEDULER_QUERY_FAILED", result.stderr)
                self.assertNotIn("UNEXPECTED_TASK_MUTATION", result.stderr)
                self.assertFalse((self.root / "tools/publish_host_resources.ps1").exists())
                self.assertFalse((self.root / "stop.request").exists())


def counters(pid):
    from ctypes import wintypes as w
    class Memory(ctypes.Structure):
        _fields_ = [("cb", w.DWORD), ("faults", w.DWORD)] + [
            (name, ctypes.c_size_t) for name in (
                "peak_ws", "ws", "peak_paged", "paged", "peak_nonpaged", "nonpaged",
                "pagefile", "peak_commit", "private")]
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    a = ctypes.WinDLL("psapi", use_last_error=True)
    k.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
    k.OpenProcess.restype = w.HANDLE
    k.CloseHandle.argtypes = [w.HANDLE]
    k.GetProcessTimes.argtypes = [w.HANDLE] + [ctypes.POINTER(w.FILETIME)]*4
    a.GetProcessMemoryInfo.argtypes = [w.HANDLE, ctypes.POINTER(Memory), w.DWORD]
    handle = k.OpenProcess(0x0400 | 0x0010, False, pid)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        m = Memory()
        m.cb = ctypes.sizeof(m)
        times = [w.FILETIME() for _ in range(4)]
        if not a.GetProcessMemoryInfo(handle, ctypes.byref(m), m.cb) or not k.GetProcessTimes(
                handle, *(ctypes.byref(t) for t in times)):
            raise ctypes.WinError(ctypes.get_last_error())
        cpu = sum((t.dwHighDateTime << 32) | t.dwLowDateTime for t in times[2:]) / 10_000_000
        return {"ws_mib": m.ws/1048576, "private_mib": m.private/1048576,
                "os_peak_ws_mib": m.peak_ws/1048576, "os_peak_commit_mib": m.peak_commit/1048576,
                "cpu_seconds": cpu}
    finally:
        k.CloseHandle(handle)


def sustain(evidence, duration):
    evidence.mkdir(parents=True, exist_ok=True)
    root = evidence / "control"
    pin = initialize(root)["publisher_session"]
    p = spawn(root, "sustained-worker")
    sample = wait_sample(root, p)
    started = time.monotonic()
    source_hash = hashlib.sha256(PUBLISHER.read_bytes()).hexdigest()
    runner_bytes = Path(__file__).read_bytes()
    (evidence / "runner-source.py").write_bytes(runner_bytes)
    (evidence / "publisher-source.ps1").write_bytes(PUBLISHER.read_bytes())
    (evidence / "STARTED.json").write_text(json.dumps({
        "pid": p.pid, "pin": pin, "control": str(root), "duration_seconds": duration,
        "publisher_sha256": source_hash, "runner_sha256": hashlib.sha256(runner_bytes).hexdigest(),
        "first_sample": sample}, indent=2))
    records = []
    misses = []
    try:
        while time.monotonic()-started < duration:
            value = wait_sample(root, p, timeout=.2, misses=misses)
            elapsed = time.monotonic()-started
            age_ms = time.time()*1000-value["observed_unix_ms"]
            assert value["publisher_session"] == pin and value["generation"] == 1
            assert value["available_bytes"]/1048576 >= 4096, "existing host safety floor failed"
            assert -500 <= age_ms <= 2000, "stale native sample"
            if records:
                assert elapsed-records[-1]["elapsed"] <= 2, "observation gap exceeds existing freshness"
            record = {"elapsed": elapsed, "sequence": value["sequence"], "age_ms": age_ms,
                      "host_available_mib": value["available_bytes"]/1048576, **counters(p.pid)}
            records.append(record)
            # Durable progress evidence if the tool/session is interrupted. This
            # observer-only log is not a publisher grant or production journal.
            with (evidence / "observations.jsonl").open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(record) + "\n")
                stream.flush()
            time.sleep(1)
        assert records[-1]["elapsed"] > 600 and records[-1]["sequence"] > 600
        peak_ws = max(r["os_peak_ws_mib"] for r in records)
        peak_commit = max(r["os_peak_commit_mib"] for r in records)
        average_cpu = records[-1]["cpu_seconds"]/(time.monotonic()-started)*100
        assert peak_ws <= 192 and peak_commit <= 192, "frozen worker memory budget failed"
        assert average_cpu < 1, "frozen average single-core CPU budget failed"
        assert hashlib.sha256(PUBLISHER.read_bytes()).hexdigest() == source_hash, "publisher changed during test"
        stop(root, p)
        result = {"verdict": "PASS", "elapsed_seconds": time.monotonic()-started,
                  "last_sequence": records[-1]["sequence"], "sample_count": len(records),
                  "os_peak_ws_mib": peak_ws, "os_peak_commit_mib": peak_commit,
                  "sampled_peak_private_mib": max(r["private_mib"] for r in records),
                  "average_single_core_cpu_percent_including_worker_startup": average_cpu,
                  "minimum_host_available_mib": min(r["host_available_mib"] for r in records),
                  "publisher_sha256": source_hash, "clean_stop": True, "no_production_task": True,
                  "bounded_read_misses": len(misses), "read_miss_budget_seconds": .2,
                  "maximum_observation_gap_seconds": max(b["elapsed"]-a["elapsed"] for a, b in zip(records, records[1:], strict=False)),
                  "scope": "worker parent process; no transient compiler-child measurements"}
        (evidence / "RESULT.json").write_text(json.dumps(result, indent=2))
        print(json.dumps(result), flush=True)
    finally:
        (evidence / "observations.json").write_text(json.dumps(records, indent=2))
        if p.poll() is None:
            try:
                stop(root, p)
            except Exception:
                p.kill()
                p.wait(timeout=5)


if __name__ == "__main__":
    if "--sustain" in sys.argv:
        parser = argparse.ArgumentParser()
        parser.add_argument("--sustain", action="store_true")
        parser.add_argument("--evidence-root", type=Path, required=True)
        parser.add_argument("--duration", type=int, default=660)
        args = parser.parse_args()
        if args.duration < 660:
            parser.error("sustained acceptance requires at least660 real seconds")
        sustain(args.evidence_root, args.duration)
    else:
        unittest.main()
