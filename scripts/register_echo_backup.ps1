<# Native owner-level Echo backup automation. No administrator token or stored OS
password. Run -PlanOnly first; -Remove removes only this owned task, never backups.
#>
param(
    [string]$SourceRoot = (Split-Path -Parent $PSScriptRoot),
    [string]$OutputPath = 'D:\EchoSecureBackups\Task09',
    [string]$PythonPath,
    [ValidatePattern('^(?:[01][0-9]|2[0-3]):[0-5][0-9]$')][string]$DailyAt = '02:00',
    [switch]$PlanOnly,
    [switch]$Remove
)
$ErrorActionPreference = 'Stop'
$name = 'Echo Secure Backup'
$signature = 'Echo Task 09 secure backup; '
$sid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
function Test-EchoTaskOwnership {
    param($Task, [string]$ExpectedSid)
    if (-not $Task -or [string]::IsNullOrEmpty($Task.Description) -or
        -not $Task.Description.StartsWith('Echo Task 09 secure backup; ') -or
        [string]::IsNullOrWhiteSpace($Task.Principal.UserId)) { return $false }
    try {
        $identity = $Task.Principal.UserId
        if ($identity -match '^S-1-') {
            $owner = New-Object System.Security.Principal.SecurityIdentifier($identity)
        } else {
            $account = New-Object System.Security.Principal.NTAccount($identity)
            $owner = $account.Translate([System.Security.Principal.SecurityIdentifier])
        }
        return $owner.Value -eq $ExpectedSid
    } catch { return $false }
}
$existing = Get-ScheduledTask -TaskName $name -TaskPath '\' -ErrorAction SilentlyContinue
if ($existing) {
    if (-not (Test-EchoTaskOwnership $existing $sid)) {
        throw 'An unrelated or differently owned task uses this name. Nothing changed.'
    }
}
if ($Remove) {
    if ($PlanOnly) { throw 'Choose either -Remove or -PlanOnly.' }
    if ($existing) { Unregister-ScheduledTask -TaskName $name -TaskPath '\' -Confirm:$false }
    Write-Output 'Owned Echo schedule removed; backup data and frozen tools retained.'
    exit 0
}
if (-not $PythonPath) { $PythonPath = Join-Path $SourceRoot 'backend\.venv\Scripts\python.exe' }
if (-not (Test-Path -LiteralPath $PythonPath -PathType Leaf)) { throw 'Existing Python required; specify -PythonPath.' }
$raw = & $PythonPath '-I' (Join-Path $PSScriptRoot 'echo_recovery.py') 'stage-tools' '--source' $SourceRoot '--output' $OutputPath
if ($LASTEXITCODE -ne 0) { throw 'Automation artifact preparation failed.' }
$artifact = $raw | ConvertFrom-Json
$backupScript = Join-Path $artifact.tools_path 'backup_echo_data.ps1'
$execute = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
# Only literal paths are accepted in the action; no expression interpolation.
foreach ($value in @($backupScript,$SourceRoot,$OutputPath,$PythonPath)) {
    if ($value -match '["`\r\n]') { throw 'Unsupported character in action path.' }
}
$arguments = '-NoProfile -NonInteractive -File "{0}" -SourceRoot "{1}" -OutputPath "{2}" -PythonPath "{3}" -QuiesceDocker' -f $backupScript,$SourceRoot,$OutputPath,$PythonPath
$action = New-ScheduledTaskAction -Execute $execute -Argument $arguments -WorkingDirectory $SourceRoot
$at = [datetime]::ParseExact($DailyAt,'HH:mm',[System.Globalization.CultureInfo]::InvariantCulture)
$trigger = New-ScheduledTaskTrigger -Daily -At $at
$principal = New-ScheduledTaskPrincipal -UserId $sid -LogonType Interactive -RunLevel Limited
# Start on AC power only; finish an already-running backup if power is unplugged.
# No forced time limit/termination can strand a deliberately stopped backend.
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -DontStopIfGoingOnBatteries -DisallowHardTerminate -ExecutionTimeLimit ([timespan]::Zero)
$description = $signature + 'source=' + $SourceRoot + '; artifact=' + $artifact.version
$task = New-ScheduledTask -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Description $description
$xml = Export-ScheduledTask -InputObject $task
$plan = Join-Path $artifact.tools_path 'scheduled-task.xml'
Set-Content -LiteralPath $plan -Value $xml -Encoding unicode
if (-not $PlanOnly) {
    Register-ScheduledTask -TaskName $name -TaskPath '\' -InputObject $task -Force | Out-Null
    $saved = Get-ScheduledTask -TaskName $name -TaskPath '\'
    if ($saved.Principal.LogonType -ne 'Interactive' -or $saved.Principal.RunLevel -ne 'Limited' -or $saved.Actions.Arguments -ne $arguments) {
        throw 'Saved task differs from the prepared owner-only action.'
    }
}
[pscustomobject]@{TaskName=$name; DailyLocalTime=$DailyAt; Registered=(-not $PlanOnly); ToolsPath=$artifact.tools_path; WindowsPasswordStored=$false; RunLevel='Limited'; LoggedOnUserOnly=$true; StartOnACOnly=$true} | ConvertTo-Json -Compress
