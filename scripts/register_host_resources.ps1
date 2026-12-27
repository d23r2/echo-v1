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
    [switch]$Remove
)
$ErrorActionPreference = 'Stop'
if (-not $PublisherScript) { $PublisherScript = Join-Path $PSScriptRoot 'publish_host_resources.ps1' }
if (($Register -and $Remove) -or ($PlanOnly -and ($Register -or $Remove))) { throw 'CHOOSE_ONE_ACTION' }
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
$hash = $identity.publisher_sha256
if ((Test-Path -LiteralPath $frozen) -and (Get-FileHash -Algorithm SHA256 -LiteralPath $frozen).Hash.ToLower() -ne $hash) { throw 'FROZEN_PUBLISHER_MISMATCH' }
$sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$arguments = '-NoProfile -NonInteractive -WindowStyle Hidden -File "{0}" -OutputDirectory "{1}" -Continuous' -f $frozen,$root
$description = 'Echo host telemetry v2; source=' + $root + '; hash=' + $hash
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
            $actions.Count -eq 1 -and $actions[0].Execute -ieq $execute -and $actions[0].Arguments -ceq $arguments -and
            $actions[0].WorkingDirectory -ieq $root
    } catch { $owned = $false }
    if (-not $owned) { throw 'UNRELATED_OR_MODIFIED_TASK_NOT_CHANGED' }
}
if ($Remove) {
    # Stop marker is durable before unregister; an old retry/logon cannot revive it.
    $null = & $execute -NoProfile -NonInteractive -WindowStyle Hidden -File $publisher -OutputDirectory $root -Stop
    if ($LASTEXITCODE -ne 0) { throw 'OWNER_STOP_FAILED' }
    $deadline = [DateTime]::UtcNow.AddSeconds(5); $idle = $false
    do {
        try {
            $lock = [IO.FileStream]::new((Join-Path $root 'publisher.lock'),[IO.FileMode]::OpenOrCreate,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None)
            $lock.Dispose(); $idle = $true
        } catch { Start-Sleep -Milliseconds 100 }
    } while (-not $idle -and [DateTime]::UtcNow -lt $deadline)
    if (-not $idle) { throw 'PUBLISHER_NOT_STOPPED_TASK_RETAINED' }
    if ($existing) { Unregister-ScheduledTask -TaskName $TaskName -TaskPath '\' -Confirm:$false }
    [pscustomobject]@{removed=[bool]$existing;stop_latched=$true;control_data_retained=$true}|ConvertTo-Json -Compress
    exit 0
}
if (-not (Test-Path -LiteralPath $frozen)) { Copy-Item -LiteralPath $publisher -Destination $frozen }
if ((Get-FileHash -Algorithm SHA256 -LiteralPath $frozen).Hash.ToLower() -ne $hash) { throw 'STAGED_HASH_MISMATCH' }
$action = New-ScheduledTaskAction -Execute $execute -Argument $arguments -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $sid
$principal = New-ScheduledTaskPrincipal -UserId $sid -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -DisallowHardTerminate -ExecutionTimeLimit ([timespan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
$task = New-ScheduledTask -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Description $description
Export-ScheduledTask -InputObject $task | Set-Content -LiteralPath (Join-Path $root 'tools/scheduled-task.xml') -Encoding Unicode
if ($Register) {
    Register-ScheduledTask -TaskName $TaskName -TaskPath '\' -InputObject $task -Force | Out-Null
    $saved = Get-ScheduledTask -TaskName $TaskName -TaskPath '\'
    if ($saved.Actions.Arguments -cne $arguments -or $saved.Principal.LogonType -ne 'Interactive' -or $saved.Principal.RunLevel -ne 'Limited') { throw 'SAVED_TASK_MISMATCH' }
}
[pscustomobject]@{task=$TaskName;registered=[bool]$Register;publisher_session=$identity.publisher_session;publisher_sha256=$hash;
    logged_on_owner_only=$true;password_stored=$false;run_level='Limited';restart_attempts=3;restart_interval_seconds=60;
    wakes_computer=$false;production_started=$false;plan=(Join-Path $root 'tools/scheduled-task.xml')}|ConvertTo-Json -Compress
