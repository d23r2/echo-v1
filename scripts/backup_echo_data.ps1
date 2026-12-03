<# Complete private cold backup. See docs/operations/backup_recovery.md.
Choose -QuiesceDocker (owned backend only) or -WritersStopped (manual/offline).
No automatic retention deletion; credentials/configuration are included privately.
#>
param(
    [string]$SourceRoot = (Split-Path -Parent $PSScriptRoot),
    [string]$OutputPath = 'D:\EchoSecureBackups\Task09',
    [string]$PythonPath,
    [switch]$QuiesceDocker,
    [switch]$WritersStopped,
    [switch]$IncludeEnvTemplate
)
$ErrorActionPreference = 'Stop'
if (-not $PythonPath) { $PythonPath = Join-Path $SourceRoot 'backend\.venv\Scripts\python.exe' }
if (-not (Test-Path -LiteralPath $PythonPath -PathType Leaf)) { throw 'Existing Python required; provide -PythonPath. No installation is performed.' }
$arguments = @('-I', (Join-Path $PSScriptRoot 'echo_recovery.py'), 'backup', '--source', $SourceRoot, '--output', $OutputPath)
if ($QuiesceDocker) { $arguments += '--quiesce-docker' }
if ($WritersStopped) { $arguments += '--writers-stopped' }
# Legacy template switch retained for invocation compatibility; actual runtime
# configuration is always included in the protected snapshot, never printed.
& $PythonPath @arguments
exit $LASTEXITCODE
