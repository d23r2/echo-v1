param(
    [Parameter(Mandatory)] [string]$OutputDirectory,
    [ValidateRange(1,600)] [int]$Samples = 60
)
$ErrorActionPreference = 'Stop'
if ($env:OS -ne 'Windows_NT') { throw 'Windows physical-memory publisher only.' }
$target = [IO.Path]::GetFullPath($OutputDirectory)
if ($target.StartsWith('\\') -or (Test-Path -LiteralPath $target)) { throw 'Choose a new local owner-controlled directory.' }
$parent = Split-Path -Parent $target
if (-not (Test-Path -LiteralPath $parent -PathType Container)) { throw 'Parent directory must already exist.' }
$sid = [Security.Principal.WindowsIdentity]::GetCurrent().User
$trusted = @($sid.Value,'S-1-5-18','S-1-5-32-544')
$write = [Security.AccessControl.FileSystemRights]::Write -bor [Security.AccessControl.FileSystemRights]::Delete -bor [Security.AccessControl.FileSystemRights]::DeleteSubdirectoriesAndFiles -bor [Security.AccessControl.FileSystemRights]::ChangePermissions -bor [Security.AccessControl.FileSystemRights]::TakeOwnership
foreach ($rule in (Get-Acl -LiteralPath $parent).Access) {
    if ($rule.AccessControlType -eq 'Allow' -and ($rule.FileSystemRights -band $write)) {
        $who = $rule.IdentityReference.Translate([Security.Principal.SecurityIdentifier]).Value
        if ($trusted -notcontains $who) { throw 'Parent grants write access to an untrusted principal.' }
    }
}
New-Item -ItemType Directory -Path $target | Out-Null
$acl = [Security.AccessControl.DirectorySecurity]::new()
$acl.SetOwner($sid)
$acl.SetAccessRuleProtection($true,$false)
foreach ($who in $trusted) {
    $principal = [Security.Principal.SecurityIdentifier]::new($who)
    $acl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new($principal,'FullControl','ContainerInherit,ObjectInherit','None','Allow'))
}
Set-Acl -LiteralPath $target -AclObject $acl
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class EchoHostMemoryNative {
 [StructLayout(LayoutKind.Sequential)] public class Memory {
  public uint length=(uint)Marshal.SizeOf(typeof(Memory)); public uint load;
  public ulong total, available, pageTotal, pageAvailable, virtualTotal, virtualAvailable, extended;
 }
 [DllImport("kernel32.dll", SetLastError=true)] public static extern bool GlobalMemoryStatusEx([In, Out] Memory memory);
 [DllImport("kernel32.dll")] public static extern ulong GetTickCount64();
}
'@
$session = [guid]::NewGuid().ToString('N')
$snapshot = Join-Path $target 'snapshot.json'
Write-Output "Publisher session: $session"
for ($sequence=1; $sequence -le $Samples; $sequence++) {
    $memory = [EchoHostMemoryNative+Memory]::new()
    if (-not [EchoHostMemoryNative]::GlobalMemoryStatusEx($memory)) { throw 'Physical memory telemetry unavailable.' }
    $value = [ordered]@{version=1;publisher_session=$session;publisher_pid=$PID;sequence=$sequence;
        observed_unix_ms=[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds();uptime_ms=[EchoHostMemoryNative]::GetTickCount64();
        available_bytes=$memory.available;total_bytes=$memory.total}
    $temporary = Join-Path $target ([guid]::NewGuid().ToString('N')+'.tmp')
    try {
        [IO.File]::WriteAllText($temporary,($value|ConvertTo-Json -Compress),[Text.UTF8Encoding]::new($false))
        if (Test-Path -LiteralPath $snapshot) { [IO.File]::Replace($temporary,$snapshot,[System.Management.Automation.Language.NullString]::Value) }
        else { [IO.File]::Move($temporary,$snapshot) }
    } finally {
        if (Test-Path -LiteralPath $temporary) { Remove-Item -LiteralPath $temporary }
    }
    if ($sequence -lt $Samples) { Start-Sleep -Seconds 1 }
}
# Exiting leaves a stale observation, never a persistent admission grant.
