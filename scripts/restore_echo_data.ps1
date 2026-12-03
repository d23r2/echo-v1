<# Restore a verified backup into a NEW isolated destination only.
No live overwrite or Force bypass. Restored session hashes are revoked; credential
hashes, Atlas data, identity/personality and private configuration are preserved.
#>
param(
    [Parameter(Mandatory=$true)][string]$BackupPath,
    [Parameter(Mandatory=$true)][string]$DestinationPath,
    [string]$SourceRoot = (Split-Path -Parent $PSScriptRoot),
    [string]$PythonPath,
    [switch]$Force
)
$ErrorActionPreference = 'Stop'
if ($Force) { throw '-Force cannot authorise live overwrite. Use a new isolated destination.' }
if (-not $PythonPath) { $PythonPath = Join-Path $SourceRoot 'backend\.venv\Scripts\python.exe' }
if (-not (Test-Path -LiteralPath $PythonPath -PathType Leaf)) { throw 'Existing Python required; provide -PythonPath. No installation is performed.' }
& $PythonPath '-I' (Join-Path $PSScriptRoot 'echo_recovery.py') 'restore' '--source' $SourceRoot '--backup' $BackupPath '--destination' $DestinationPath
exit $LASTEXITCODE
