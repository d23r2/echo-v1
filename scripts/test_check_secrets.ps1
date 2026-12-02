<# Targeted regression checks for scripts/check_secrets.ps1. #>

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
$scanner = Join-Path $PSScriptRoot "check_secrets.ps1"

function Assert-True {
    param([bool]$Condition, [string]$Message)
    if (-not $Condition) { throw $Message }
}

function Invoke-Scanner {
    param([string]$ScannerPath)
    $output = & pwsh -NoProfile -File $ScannerPath 2>&1
    return [PSCustomObject]@{
        ExitCode = $LASTEXITCODE
        Text = ($output | ForEach-Object { [string]$_ }) -join "`n"
    }
}

# The real repository proves all approved fixture fingerprints are current.
$repoResult = Invoke-Scanner -ScannerPath $scanner
Assert-True ($repoResult.ExitCode -eq 0) "Repository scan should accept approved synthetic fixtures."
Assert-True ($repoResult.Text -match "Approved synthetic fixture matches: 24") `
    "Repository scan should account for all 24 approved synthetic matches."

$tempRoot = Join-Path ([IO.Path]::GetTempPath()) ("echo_secret_scanner_test_" + [guid]::NewGuid())
$resolvedTempRoot = [IO.Path]::GetFullPath($tempRoot)
$resolvedSystemTemp = [IO.Path]::GetFullPath([IO.Path]::GetTempPath())
Assert-True ($resolvedTempRoot.StartsWith($resolvedSystemTemp, [StringComparison]::OrdinalIgnoreCase)) `
    "Temporary scanner test path must remain under the system temp directory."

try {
    $tempScripts = Join-Path $tempRoot "scripts"
    $approvedFixtureRelative = "backend/tests/test_infrastructure_logging.py"
    $approvedFixturePath = Join-Path $tempRoot $approvedFixtureRelative
    New-Item -ItemType Directory -Path $tempScripts -Force | Out-Null
    New-Item -ItemType Directory -Path (Split-Path -Parent $approvedFixturePath) -Force | Out-Null
    Copy-Item -LiteralPath $scanner -Destination (Join-Path $tempScripts "check_secrets.ps1")
    Copy-Item -LiteralPath $PSCommandPath -Destination (Join-Path $tempScripts "test_check_secrets.ps1")
    Copy-Item -LiteralPath (Join-Path $repoRoot $approvedFixtureRelative) -Destination $approvedFixturePath

    git -C $tempRoot init -q
    git -C $tempRoot add .

    # Replacing an approved synthetic value changes the line hash and must be detected,
    # even inside the exact allowlisted test file.
    $unexpectedTestCredential = "sk-" + ("z" * 32)
    $fixtureContent = Get-Content -LiteralPath $approvedFixturePath -Raw
    $fixtureContent = [regex]::new('sk-[A-Za-z0-9_-]{20,}').Replace(
        $fixtureContent,
        $unexpectedTestCredential,
        1
    )
    Set-Content -LiteralPath $approvedFixturePath -Value $fixtureContent -NoNewline -Encoding utf8
    git -C $tempRoot add $approvedFixtureRelative

    $changedFixtureResult = Invoke-Scanner -ScannerPath (Join-Path $tempScripts "check_secrets.ps1")
    Assert-True ($changedFixtureResult.ExitCode -eq 1) `
        "A changed credential-shaped value in an approved test fixture must fail the scan."
    Assert-True ($changedFixtureResult.Text -match [regex]::Escape($approvedFixtureRelative)) `
        "The changed test fixture path should be reported."
    Assert-True (-not $changedFixtureResult.Text.Contains($unexpectedTestCredential)) `
        "Scanner output must not reproduce credential values."

    # Restore approved fixtures, then prove every genuine detection rule still fires
    # for an unapproved tracked test file.
    Copy-Item -LiteralPath (Join-Path $repoRoot $approvedFixtureRelative) -Destination $approvedFixturePath -Force
    $unexpectedFile = Join-Path $tempRoot "backend/tests/test_unexpected_credentials.py"
    $skValue = "sk-" + ("q" * 32)
    $bearerValue = "Bearer " + ("b" * 28)
    $assignedValue = "password = `"" + ("p" * 24) + "`""
    $privateKeyHeader = "-----BEGIN PRIVATE " + "KEY-----"
    Set-Content -LiteralPath $unexpectedFile -Encoding utf8 -Value @(
        $skValue
        $bearerValue
        $assignedValue
        $privateKeyHeader
    )
    git -C $tempRoot add .

    $unexpectedResult = Invoke-Scanner -ScannerPath (Join-Path $tempScripts "check_secrets.ps1")
    Assert-True ($unexpectedResult.ExitCode -eq 1) "Unexpected credential patterns must fail the scan."
    foreach ($description in @(
        "sk-... style API key",
        "Bearer token",
        "assigned secret-like value",
        "private key block"
    )) {
        Assert-True ($unexpectedResult.Text.Contains($description)) `
            "Expected scanner rule was not enforced: $description"
    }
    foreach ($value in @($skValue, $bearerValue, $assignedValue, $privateKeyHeader)) {
        Assert-True (-not $unexpectedResult.Text.Contains($value)) `
            "Scanner output must not reproduce credential-shaped test values."
    }

    Write-Output "Secret scanner regression checks passed."
} finally {
    if (Test-Path -LiteralPath $resolvedTempRoot) {
        Assert-True (
            ([IO.Path]::GetFileName($resolvedTempRoot) -like "echo_secret_scanner_test_*")
        ) "Refusing to remove an unexpected temporary path."
        Remove-Item -LiteralPath $resolvedTempRoot -Recurse -Force
    }
}

# Expected failing scanner probes leave LASTEXITCODE=1 in the parent shell.
# A successful harness must report its own result to the CI PowerShell wrapper.
exit 0
