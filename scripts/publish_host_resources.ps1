<# Native RAM publisher. Bounded v1 remains compatible; managed v2 is opt-in. #>
[CmdletBinding(DefaultParameterSetName='Bounded')]
param(
    [Parameter(Mandatory)] [string]$OutputDirectory,
    [Parameter(ParameterSetName='Bounded')] [ValidateRange(1,600)] [int]$Samples = 60,
    [Parameter(Mandatory,ParameterSetName='Initialize')] [switch]$Initialize,
    [Parameter(Mandatory,ParameterSetName='Continuous')] [switch]$Continuous,
    [Parameter(Mandatory,ParameterSetName='Stop')] [switch]$Stop,
    [Parameter(Mandatory,ParameterSetName='Resume')] [switch]$Resume,
    [Parameter(Mandatory,ParameterSetName='Inspect')] [switch]$Inspect
)
$ErrorActionPreference = 'Stop'
if ($env:OS -ne 'Windows_NT') { throw 'WINDOWS_REQUIRED' }
$target = [IO.Path]::GetFullPath($OutputDirectory)
$sid = [Security.Principal.WindowsIdentity]::GetCurrent().User
$trusted = @($sid.Value,'S-1-5-18','S-1-5-32-544')
$write = [Security.AccessControl.FileSystemRights]::Write -bor [Security.AccessControl.FileSystemRights]::Delete -bor [Security.AccessControl.FileSystemRights]::DeleteSubdirectoriesAndFiles -bor [Security.AccessControl.FileSystemRights]::ChangePermissions -bor [Security.AccessControl.FileSystemRights]::TakeOwnership
function Assert-LocalPath([string]$Path) {
    if ($Path.StartsWith('\\')) { throw 'LOCAL_PATH_REQUIRED' }
    $node = $Path
    while ($node) {
        if ((Test-Path -LiteralPath $node) -and ((Get-Item -LiteralPath $node -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'REPARSE_PATH_REJECTED' }
        $next = Split-Path -Parent $node
        if ($next -eq $node) { break }; $node = $next
    }
}
function Assert-Parent([string]$Path) {
    $parent = Split-Path -Parent $Path
    if (-not (Test-Path -LiteralPath $parent -PathType Container)) { throw 'PARENT_MISSING' }
    foreach ($rule in (Get-Acl -LiteralPath $parent).Access) {
        if ($rule.AccessControlType -eq 'Allow' -and ($rule.FileSystemRights -band $write)) {
            if ($trusted -notcontains $rule.IdentityReference.Translate([Security.Principal.SecurityIdentifier]).Value) { throw 'UNTRUSTED_PARENT' }
        }
    }
}
function Assert-TrustedFile([string]$Path) {
    Assert-LocalPath $Path
    if (Test-Path -LiteralPath $Path -PathType Leaf) {
        foreach ($rule in (Get-Acl -LiteralPath $Path).Access) {
            if ($rule.AccessControlType -eq 'Allow' -and ($rule.FileSystemRights -band $write) -and
                $trusted -notcontains $rule.IdentityReference.Translate([Security.Principal.SecurityIdentifier]).Value) { throw 'UNTRUSTED_FILE' }
        }
    }
}
function New-PrivateDirectory([string]$Path) {
    New-Item -ItemType Directory -Path $Path | Out-Null
    $acl = [Security.AccessControl.DirectorySecurity]::new(); $acl.SetOwner($sid); $acl.SetAccessRuleProtection($true,$false)
    foreach ($who in $trusted) {
        $principal = [Security.Principal.SecurityIdentifier]::new($who)
        $acl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new($principal,'FullControl','ContainerInherit,ObjectInherit','None','Allow'))
    }
    Set-Acl -LiteralPath $Path -AclObject $acl
}
function Assert-Private([string]$Path) {
    Assert-LocalPath $Path
    if (-not (Test-Path -LiteralPath $Path -PathType Container)) { throw 'PRIVATE_DIRECTORY_MISSING' }
    $acl = Get-Acl -LiteralPath $Path
    if ($acl.Owner -ne $sid.Value) {
        $owner = [Security.Principal.NTAccount]::new($acl.Owner).Translate([Security.Principal.SecurityIdentifier]).Value
        if ($owner -ne $sid.Value) { throw 'WRONG_OWNER' }
    }
    if (-not $acl.AreAccessRulesProtected) { throw 'INHERITED_ACL_REJECTED' }
    foreach ($rule in $acl.Access) {
        if ($rule.AccessControlType -eq 'Allow' -and $trusted -notcontains $rule.IdentityReference.Translate([Security.Principal.SecurityIdentifier]).Value) { throw 'UNTRUSTED_ACL' }
    }
}
function Write-Atomic([string]$Path,$Value) {
    $temporary = Join-Path (Split-Path -Parent $Path) ([guid]::NewGuid().ToString('N')+'.tmp')
    try {
        $bytes = [Text.UTF8Encoding]::new($false).GetBytes(($Value|ConvertTo-Json -Compress))
        $stream = [IO.FileStream]::new($temporary,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None,4096,[IO.FileOptions]::WriteThrough)
        try { $stream.Write($bytes,0,$bytes.Length); $stream.Flush($true) } finally { $stream.Dispose() }
        if (Test-Path -LiteralPath $Path) { [IO.File]::Replace($temporary,$Path,[System.Management.Automation.Language.NullString]::Value) }
        else { [IO.File]::Move($temporary,$Path) }
    } finally { if (Test-Path -LiteralPath $temporary) { Remove-Item -LiteralPath $temporary } }
}
function Read-Record([string]$Path,[string[]]$Keys) {
    Assert-TrustedFile $Path
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { throw 'STATE_MISSING' }
    $bytes = [IO.File]::ReadAllBytes($Path)
    if ($bytes.Length -eq 0 -or $bytes.Length -gt 2048) { throw 'STATE_SIZE' }
    try { $value = [Text.Encoding]::UTF8.GetString($bytes)|ConvertFrom-Json -ErrorAction Stop } catch { throw 'STATE_INVALID' }
    if ($value -isnot [pscustomobject] -or @(Compare-Object @($value.PSObject.Properties.Name) $Keys).Count) { throw 'STATE_SCHEMA' }
    return $value
}
function Acquire-Writer {
    $path = Join-Path $target 'publisher.lock'; Assert-TrustedFile $path
    try { return [IO.FileStream]::new($path,[IO.FileMode]::OpenOrCreate,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None) }
    catch { throw 'PUBLISHER_ALREADY_RUNNING_OR_LOCK_UNAVAILABLE' }
}
function Read-Generation {
    $journal = Read-Record (Join-Path $target 'generation.json') @('version','generation')
    if (($journal.version -isnot [int] -and $journal.version -isnot [long]) -or $journal.version -ne 2 -or
        ($journal.generation -isnot [int] -and $journal.generation -isnot [long]) -or
        $journal.generation -lt 0 -or $journal.generation -ge [long]::MaxValue) { throw 'GENERATION_INVALID' }
    return [long]$journal.generation
}
Assert-LocalPath $target
Assert-TrustedFile $PSCommandPath
$managed = $PSCmdlet.ParameterSetName -ne 'Bounded'
if (-not $managed -or $Initialize) {
    if (Test-Path -LiteralPath $target) { throw 'NEW_DIRECTORY_REQUIRED' }
    Assert-Parent $target; New-PrivateDirectory $target
}
if ($Initialize) {
    New-PrivateDirectory (Join-Path $target 'observations')
    New-PrivateDirectory (Join-Path $target 'tools')
    $hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $PSCommandPath).Hash.ToLower()
    $identity = [ordered]@{version=2;publisher_session=[guid]::NewGuid().ToString('N');owner_sid=$sid.Value;publisher_sha256=$hash}
    Write-Atomic (Join-Path $target 'identity.json') $identity
    Write-Atomic (Join-Path $target 'generation.json') ([ordered]@{version=2;generation=0})
    [pscustomobject]@{status='initialized';publisher_session=$identity.publisher_session;observations=(Join-Path $target 'observations');publisher_sha256=$hash}|ConvertTo-Json -Compress
    exit 0
}
$lock = $null; $ownsSnapshot = $false; $publisherFailure = $null
try {
    if ($managed) {
        Assert-Private $target; Assert-Private (Join-Path $target 'observations'); Assert-Private (Join-Path $target 'tools')
        $identity = Read-Record (Join-Path $target 'identity.json') @('version','publisher_session','owner_sid','publisher_sha256')
        if (($identity.version -isnot [int] -and $identity.version -isnot [long]) -or $identity.version -ne 2 -or
            $identity.owner_sid -isnot [string] -or $identity.owner_sid -ne $sid.Value -or
            $identity.publisher_session -isnot [string] -or $identity.publisher_session -cnotmatch '^[0-9a-f]{32}$' -or
            $identity.publisher_sha256 -isnot [string] -or
            $identity.publisher_sha256 -cne (Get-FileHash -Algorithm SHA256 -LiteralPath $PSCommandPath).Hash.ToLower()) { throw 'IDENTITY_OR_PUBLISHER_MISMATCH' }
        $snapshot = Join-Path $target 'observations/snapshot.json'; $stopPath = Join-Path $target 'stop.request'
        Assert-TrustedFile $stopPath; Assert-TrustedFile $snapshot
        if ($Inspect) {
            $valid = $true; $current = $null
            try { $current = Read-Generation } catch { $valid = $false }
            [pscustomobject]@{publisher_session=$identity.publisher_session;publisher_sha256=$identity.publisher_sha256;
                generation=$current;state_valid=$valid;stopped=(Test-Path -LiteralPath $stopPath);observations=(Join-Path $target 'observations')}|ConvertTo-Json -Compress
            exit 0
        }
        if ($Stop) {
            Write-Atomic $stopPath ([ordered]@{version=2;publisher_session=$identity.publisher_session;action='stop'})
            Write-Output 'OWNER_STOP_REQUESTED'; exit 0
        }
        $lock = Acquire-Writer
        # Exclusive ownership of this lifecycle's observation slot, including
        # invalidating a prior crashed run's lease. Never clean after lock denial.
        $ownsSnapshot = $true
        $current = Read-Generation
        if ($Resume) {
            if (Test-Path -LiteralPath $stopPath) { Remove-Item -LiteralPath $stopPath }
            Write-Output 'OWNER_STOP_CLEARED_START_EXPLICITLY'; exit 0
        }
        if (Test-Path -LiteralPath $stopPath) { Write-Output 'OWNER_STOP_LATCHED'; exit 0 }
        $generation = $current + 1
        Write-Atomic (Join-Path $target 'generation.json') ([ordered]@{version=2;generation=$generation})
        $session = $identity.publisher_session; $run = [guid]::NewGuid().ToString('N')
    } else {
        $snapshot = Join-Path $target 'snapshot.json'; $session = [guid]::NewGuid().ToString('N')
    }
    Add-Type -TypeDefinition @'
using System;
using System.Globalization;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
public static class EchoHostMemoryNative {
 [StructLayout(LayoutKind.Sequential)] public class Memory {
  public uint length=(uint)Marshal.SizeOf(typeof(Memory)); public uint load;
  public ulong total, available, pageTotal, pageAvailable, virtualTotal, virtualAvailable, extended;
 }
 [DllImport("kernel32.dll", SetLastError=true)] public static extern bool GlobalMemoryStatusEx([In, Out] Memory memory);
 [DllImport("kernel32.dll")] public static extern ulong GetTickCount64();
 // Heartbeats need atomic visibility, not power-loss durability: stale/missing
 // observations expire closed. Durable identity/generation/Stop use Write-Atomic.
 public static bool WriteSnapshot(string path, string session, int pid, long sequence,
                                  bool managed, long generation, string run) {
  var memory = new Memory();
  if (!GlobalMemoryStatusEx(memory)) throw new IOException("TELEMETRY_UNAVAILABLE");
  string json = string.Format(CultureInfo.InvariantCulture,
   "{{\"version\":{0},\"publisher_session\":\"{1}\",\"publisher_pid\":{2},\"sequence\":{3},\"observed_unix_ms\":{4},\"uptime_ms\":{5},\"available_bytes\":{6},\"total_bytes\":{7}",
   managed ? 2 : 1, session, pid, sequence, DateTimeOffset.UtcNow.ToUnixTimeMilliseconds(),
   GetTickCount64(), memory.available, memory.total);
  if (managed) json += string.Format(CultureInfo.InvariantCulture,
   ",\"publisher_run\":\"{0}\",\"generation\":{1}", run, generation);
  json += "}";
  string temporary = Path.Combine(Path.GetDirectoryName(path), Guid.NewGuid().ToString("N") + ".tmp");
  string stage = "WRITE_TEMP";
  Exception failure = null;
  bool published = false;
  var budget = Stopwatch.StartNew();
  try {
   File.WriteAllText(temporary, json, new UTF8Encoding(false));
   bool initialAttempt = true;
   while (initialAttempt || budget.ElapsedMilliseconds < 100) {
    initialAttempt = false;
    stage = File.Exists(path) ? "REPLACE" : "MOVE";
    try {
     if (stage == "REPLACE") File.Replace(temporary, path, null); else File.Move(temporary, path);
     published = true;
     break;
    } catch (IOException error) {
     int code = error.HResult & 65535;
     if (code != 32 && code != 33) throw;
     // Bound retry waits across this entire attempt, never extend sample freshness.
     long remaining = 100 - budget.ElapsedMilliseconds;
     if (remaining <= 0) break;
     System.Threading.Thread.Sleep((int)Math.Min(5L, remaining));
    }
   }
  } catch (Exception error) {
   failure = new IOException("SNAPSHOT_" + stage + "_IO_" + (error.HResult & 65535));
  } finally {
   try { File.Delete(temporary); }
   catch (Exception error) {
    string cleanup = "SNAPSHOT_CLEANUP_IO_" + (error.HResult & 65535);
    failure = new IOException(failure == null ? cleanup : failure.Message + ";" + cleanup);
   }
  }
  if (failure != null) throw failure;
  return published;
 }
}
'@
    Write-Output "Publisher session: $session"
    $sequence = [long]0
    $snapshotBlocked = $false
    while ($Continuous -or $sequence -lt $Samples) {
        if ($Continuous -and (Test-Path -LiteralPath $stopPath)) { break }
        if ($sequence -eq [long]::MaxValue) { throw 'SEQUENCE_EXHAUSTED' }; $sequence++
        if ($Continuous) { $published = [EchoHostMemoryNative]::WriteSnapshot($snapshot,$session,$PID,$sequence,$true,$generation,$run) }
        else { $published = [EchoHostMemoryNative]::WriteSnapshot($snapshot,$session,$PID,$sequence,$false,0,'') }
        if (-not $published) {
            if (-not $Continuous) { throw 'SNAPSHOT_CONTENTION' }
            if (-not $snapshotBlocked) { Write-Warning 'SNAPSHOT_CONTENTION: observation not refreshed; freshness checks remain mandatory.' }
            $snapshotBlocked = $true
        } else {
            $ownsSnapshot=$true
            if ($snapshotBlocked) { Write-Output 'SNAPSHOT_PUBLICATION_RECOVERED' }
            $snapshotBlocked = $false
        }
        if (-not $Continuous -and $sequence -ge $Samples) { break }
        # One native wait avoids ten PowerShell timer/attribute polls per sample.
        # Stop is checked at the next tick (<=one interval), without busy waiting.
        [Threading.Thread]::Sleep(1000)
    }
} catch {
    $publisherFailure = $_
    throw
} finally {
    try {
        if ($managed -and $ownsSnapshot -and (Test-Path -LiteralPath $snapshot)) {
            try { Remove-Item -LiteralPath $snapshot }
            catch {
                if ($null -eq $publisherFailure) { throw }
                Write-Warning 'SNAPSHOT_REMOVE_FAILED: primary publisher error retained.'
            }
        }
    } finally { if ($null -ne $lock) { $lock.Dispose() } }
}
