<# Native owner-level lifecycle registration. Plan-only by default; no OS password.
No production registration is part of source verification. Reuse Task09 pattern. #>
[CmdletBinding()]
param(
    [Parameter(Mandatory)] [string]$ControlDirectory,
    [string]$PublisherScript,
    [ValidatePattern('^Echo Host Resource Telemetry(?: Test [A-Za-z0-9-]{1,40})?$')]
    [string]$TaskName = 'Echo Host Resource Telemetry',
    [switch]$PlanOnly,
    [switch]$Register,
    [switch]$Remove,
    [switch]$Supervise
)
$ErrorActionPreference = 'Stop'
if (-not $PublisherScript) { $PublisherScript = Join-Path $PSScriptRoot 'publish_host_resources.ps1' }
if (@($Register,$Remove,$PlanOnly,$Supervise | Where-Object { $_ }).Count -gt 1) { throw 'CHOOSE_ONE_ACTION' }
$root = [IO.Path]::GetFullPath($ControlDirectory)
$publisher = [IO.Path]::GetFullPath($PublisherScript)
$execute = Join-Path $env:SystemRoot 'System32/WindowsPowerShell/v1.0/powershell.exe'
function Assert-ExecutablePath([string]$Path) {
    if ($Path.StartsWith('\\')) { throw 'LOCAL_EXECUTABLE_REQUIRED' }
    $node = $Path
    while ($node) {
        if ((Test-Path -LiteralPath $node) -and ((Get-Item -LiteralPath $node -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'EXECUTABLE_REPARSE_REJECTED' }
        $next = Split-Path -Parent $node
        if ($next -eq $node) { break }; $node = $next
    }
}
function Start-TelemetryWorker([string]$Execute,[string]$Arguments,[string]$Directory) {
    $info = [Diagnostics.ProcessStartInfo]::new($Execute,$Arguments)
    $info.UseShellExecute = $false; $info.CreateNoWindow = $true; $info.WorkingDirectory = $Directory
    return [Diagnostics.Process]::Start($info)
}
function Wait-TelemetryRestart([string]$StopPath) {
    $wait = [Diagnostics.Stopwatch]::StartNew()
    while ($wait.ElapsedMilliseconds -lt 60000) {
        if (Test-Path -LiteralPath $StopPath) { return $false }
        [Threading.Thread]::Sleep([int][Math]::Max(1,[Math]::Min(250,60000-$wait.ElapsedMilliseconds)))
    }
    return -not (Test-Path -LiteralPath $StopPath)
}
function Invoke-TelemetrySupervisor([string]$Directory,[string]$Execute,[string]$Arguments) {
    $stop = Join-Path $Directory 'stop.request'
    $supervisorPath = Join-Path $Directory 'supervisor.lock'
    Assert-ExecutablePath $supervisorPath
    try { $supervisor = [IO.FileStream]::new($supervisorPath,[IO.FileMode]::OpenOrCreate,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None) }
    catch { throw 'SUPERVISOR_ALREADY_RUNNING_OR_UNAVAILABLE' }
    try {
        # One invocation: initial worker plus at most three retries. Never reset
        # the counter after a quiet interval or wrap it in scheduler retries.
        for ($attempt = 0; $attempt -le 3; $attempt++) {
            if (Test-Path -LiteralPath $stop) { return 0 }
            $worker = $null
            try {
                $worker = Start-TelemetryWorker $Execute $Arguments $Directory
                $worker.WaitForExit()
                $exitCode = $worker.ExitCode
            } finally { if ($null -ne $worker) { $worker.Dispose() } }
            if (Test-Path -LiteralPath $stop) { return 0 }
            if ($attempt -eq 3) { Write-Warning 'PUBLISHER_RECOVERY_EXHAUSTED'; return 1 }
            Write-Warning ('PUBLISHER_RETRY_{0}_EXIT_{1}' -f ($attempt+1),$exitCode)
            if (-not (Wait-TelemetryRestart $stop)) { return 0 }
        }
    } finally { $supervisor.Dispose() }
}
Assert-ExecutablePath $publisher
foreach ($value in @($root,$publisher)) { if ($value -match '["\x60\r\n]') { throw 'UNSAFE_ACTION_PATH' } }
# Publisher Inspect validates root/children ACLs, owner, reparse path and source
# hash without publishing or silently repairing malformed durable state.
$raw = & $execute -NoProfile -NonInteractive -WindowStyle Hidden -File $publisher -OutputDirectory $root -Inspect
if ($LASTEXITCODE -ne 0) { throw 'CONTROL_IDENTITY_VALIDATION_FAILED' }
$identity = $raw | ConvertFrom-Json
if (-not $identity.state_valid -and -not $Remove) { throw 'STATE_INVALID_NO_REGISTRATION' }
$frozen = Join-Path $root 'tools/publish_host_resources.ps1'
Assert-ExecutablePath $frozen
$launcher = Join-Path $root 'tools/register_host_resources.ps1'
Assert-ExecutablePath $launcher
$hash = $identity.publisher_sha256
if ((Test-Path -LiteralPath $frozen) -and (Get-FileHash -Algorithm SHA256 -LiteralPath $frozen).Hash.ToLower() -ne $hash) { throw 'FROZEN_PUBLISHER_MISMATCH' }
$launcherHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $PSCommandPath).Hash.ToLower()
if ((Test-Path -LiteralPath $launcher) -and (Get-FileHash -Algorithm SHA256 -LiteralPath $launcher).Hash.ToLower() -ne $launcherHash) { throw 'FROZEN_LAUNCHER_MISMATCH' }
$sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$workerArguments = '-NoProfile -NonInteractive -WindowStyle Hidden -File "{0}" -OutputDirectory "{1}" -Continuous' -f $frozen,$root
$arguments = '-NoProfile -NonInteractive -WindowStyle Hidden -File "{0}" -ControlDirectory "{1}" -PublisherScript "{2}" -TaskName "{3}" -Supervise' -f $launcher,$root,$frozen,$TaskName
$description = 'Echo host telemetry v2; source=' + $root + '; hash=' + $hash + '; launcher=' + $launcherHash
$matches = @(Get-ScheduledTask -TaskPath '\' -ErrorAction Stop | Where-Object { $_.TaskName -eq $TaskName })
if ($matches.Count -gt 1) { throw 'AMBIGUOUS_TASK_QUERY' }
$existing = if ($matches.Count -eq 1) { $matches[0] } else { $null }
if ($existing) {
    try {
        $owner = $existing.Principal.UserId
        if ($owner -notmatch '^S-1-') { $owner = [Security.Principal.NTAccount]::new($owner).Translate([Security.Principal.SecurityIdentifier]).Value }
        $actions = @($existing.Actions)
        $owned = $owner -eq $sid -and $existing.Description -ceq $description -and
            $existing.Principal.LogonType -eq 'Interactive' -and $existing.Principal.RunLevel -eq 'Limited' -and
            $existing.Settings.RestartCount -eq 0 -and -not $existing.Settings.WakeToRun -and
            $actions.Count -eq 1 -and $actions[0].Execute -ieq $execute -and $actions[0].Arguments -ceq $arguments -and
            $actions[0].WorkingDirectory -ieq $root
    } catch { $owned = $false }
    if (-not $owned) { throw 'UNRELATED_OR_MODIFIED_TASK_NOT_CHANGED' }
}
if ($Supervise) {
    if (-not $existing) { throw 'OWNED_REGISTERED_TASK_REQUIRED' }
    if (-not (Test-Path -LiteralPath $frozen) -or -not (Test-Path -LiteralPath $launcher)) { throw 'FROZEN_EXECUTABLE_MISSING' }
    $result = Invoke-TelemetrySupervisor $root $execute $workerArguments
    exit $result
}
if ($Remove) {
    # Stop marker is durable before unregister; an old retry/logon cannot revive it.
    $null = & $execute -NoProfile -NonInteractive -WindowStyle Hidden -File $publisher -OutputDirectory $root -Stop
    if ($LASTEXITCODE -ne 0) { throw 'OWNER_STOP_FAILED' }
    $deadline = [DateTime]::UtcNow.AddSeconds(5); $idle = $false
    do {
        $supervisorLock = $null; $lock = $null
        try {
            $supervisorPath = Join-Path $root 'supervisor.lock'; Assert-ExecutablePath $supervisorPath
            $supervisorLock = [IO.FileStream]::new($supervisorPath,[IO.FileMode]::OpenOrCreate,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None)
            $lock = [IO.FileStream]::new((Join-Path $root 'publisher.lock'),[IO.FileMode]::OpenOrCreate,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None)
            if ($existing) { Unregister-ScheduledTask -TaskName $TaskName -TaskPath '\' -Confirm:$false }
            $idle = $true
        } catch { Start-Sleep -Milliseconds 100 }
        finally {
            if ($null -ne $lock) { $lock.Dispose() }
            if ($null -ne $supervisorLock) { $supervisorLock.Dispose() }
        }
    } while (-not $idle -and [DateTime]::UtcNow -lt $deadline)
    if (-not $idle) { throw 'PUBLISHER_NOT_STOPPED_TASK_RETAINED' }
    [pscustomobject]@{removed=[bool]$existing;stop_latched=$true;control_data_retained=$true}|ConvertTo-Json -Compress
    exit 0
}
if (-not (Test-Path -LiteralPath $frozen)) { Copy-Item -LiteralPath $publisher -Destination $frozen }
if ((Get-FileHash -Algorithm SHA256 -LiteralPath $frozen).Hash.ToLower() -ne $hash) { throw 'STAGED_HASH_MISMATCH' }
if (-not (Test-Path -LiteralPath $launcher)) { Copy-Item -LiteralPath $PSCommandPath -Destination $launcher }
if ((Get-FileHash -Algorithm SHA256 -LiteralPath $launcher).Hash.ToLower() -ne $launcherHash) { throw 'STAGED_LAUNCHER_HASH_MISMATCH' }
$action = New-ScheduledTaskAction -Execute $execute -Argument $arguments -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $sid
$principal = New-ScheduledTaskPrincipal -UserId $sid -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -DisallowHardTerminate -ExecutionTimeLimit ([timespan]::Zero)
$task = New-ScheduledTask -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Description $description
Export-ScheduledTask -InputObject $task | Set-Content -LiteralPath (Join-Path $root 'tools/scheduled-task.xml') -Encoding Unicode
if ($Register) {
    Register-ScheduledTask -TaskName $TaskName -TaskPath '\' -InputObject $task -Force | Out-Null
    $saved = Get-ScheduledTask -TaskName $TaskName -TaskPath '\'
    if ($saved.Actions.Arguments -cne $arguments -or $saved.Principal.LogonType -ne 'Interactive' -or $saved.Principal.RunLevel -ne 'Limited' -or $saved.Settings.RestartCount -ne 0) { throw 'SAVED_TASK_MISMATCH' }
}
[pscustomobject]@{task=$TaskName;registered=[bool]$Register;publisher_session=$identity.publisher_session;publisher_sha256=$hash;
    logged_on_owner_only=$true;password_stored=$false;run_level='Limited';restart_attempts=3;restart_interval_seconds=60;
    restart_mechanism='owned_supervisor';outer_scheduler_restart_count=0;launcher_sha256=$launcherHash;
    wakes_computer=$false;production_started=$false;plan=(Join-Path $root 'tools/scheduled-task.xml')}|ConvertTo-Json -Compress
