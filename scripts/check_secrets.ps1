<#
.SYNOPSIS
    Scans git-TRACKED files (never untracked/ignored ones — those are a
    separate concern) for patterns that look like real secrets, before a
    push. Read-only — never modifies anything, never deletes history.

.DESCRIPTION
    Checks: sk-... style API keys, Bearer tokens, generic api_key/secret/
    password/token assignments with a long value, PEM private key headers.
    Deliberately excludes *.example files and this repo's own known-safe
    documentation patterns (variable NAMES with no value) to keep false
    positives low - see ECHO_LAYER_0_INFRASTRUCTURE_FOUNDATION.md's
    security section for what "safe" means here.

.EXAMPLE
    ./scripts/check_secrets.ps1
#>

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $repoRoot

$trackedFiles = git ls-files
if (-not $trackedFiles) {
    Write-Error "git ls-files returned nothing - is this a git repository?"
    exit 1
}

# (pattern, description) — checked against tracked file CONTENT, not
# filenames. Patterns look for an actual value, not just a variable name,
# to keep false positives low against this repo's own docs (which
# legitimately mention "ANTHROPIC_API_KEY" by name constantly).
$patterns = @(
    @{ Pattern = 'sk-[A-Za-z0-9_-]{20,}'; Description = "sk-... style API key" }
    @{ Pattern = 'Bearer\s+[A-Za-z0-9._-]{20,}'; Description = "Bearer token" }
    @{ Pattern = '-----BEGIN (RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----'; Description = "private key block" }
    @{ Pattern = '(?i)(api[_-]?key|secret|password|token)\s*[:=]\s*["'']([A-Za-z0-9_\-]{16,})["'']'; Description = "assigned secret-like value" }
)

# Files where a bare variable NAME (no real value) is expected and safe —
# skip these entirely rather than trying to distinguish name-only mentions
# line by line, which is what causes most false-positive noise in a repo
# this well-documented.
$skipFiles = @(
    "*.example"
    "*README*.md"
    "*DEVELOPMENT*.md"
    "*ECHO_*.md"
    "PROGRESS.md"
    "docs/*"
)

# Exact synthetic security-fixture lines that intentionally contain
# credential-shaped values. Exceptions are scoped to both the tracked path and
# the SHA-256 of the complete line: changing whitespace, code, or the fixture
# value invalidates the exception. No test directory or secret pattern is
# skipped. Hashes keep credential-shaped fixture values out of scanner output.
$approvedSyntheticFixtureLineHashes = @{
    "backend/tests/test_infrastructure_config.py" = @(
        "1728ab36cd520eb88061c952580414af41a5421baa86a510bb96fe9225ca47a9"
        "d613f2538479f738a2f70bf9998155805c613f74f51d590fb151dc8df5461e53"
    )
    "backend/tests/test_infrastructure_errors.py" = @(
        "5287904b586537c353b3c84e0726152a9cba609f13445f0a44e104ee61cc07b5"
        "b23a9665d5b571847e35a80838d53179a214e4cfa09c7eb83771c6a6ec55b061"
    )
    "backend/tests/test_infrastructure_feature_flags.py" = @(
        "775104968737e777801520ece7f3bdcccb470a5f7c543e27454ee170cf6c72a7"
        "a0d2616137a8e68ef48056b247be270c531d44729f350fa68e82fe889b738511"
    )
    "backend/tests/test_infrastructure_logging.py" = @(
        "949bc9c9e1608e6923f7ccc98b53a1f5c962cacff1b2d6b2cdfe9663c88c47cf"
        "f6d96a4a553fac315e045f2f2bf76837582753d7604bb39bfa27a8bb54e9ea9f"
        "0825427411807d1f4f550adf75de410ff633959ed7341437da272df28c0af4f0"
    )
    "backend/tests/test_infrastructure_provider_registry.py" = @(
        "17c7af12b3a891595407d3440d36ca69383ac6fd42154da1f9fc791f7e2c26b6"
        "11a7efe4c5e13d81bf30ca8272c309df2c5c9cbbca24c41ee54466892d0f05e2"
    )
    "backend/tests/test_layer1_candidates.py" = @(
        "fb23d9d8e7caaaf3078d3a36269b44b6ca6202d03c78c7f97734d8237d46cfd2"
    )
    "backend/tests/test_layer1_privacy.py" = @(
        "5a478b588776fa71c94f07f4671804f61caa78c8eadce379c4ff46e3f7d472c7"
        "4c50056bf0e6ff138e5036ffc77899c8a728a3e2eafb624dbedb102f4de42abd"
        "27e0377cbcaa0d81e7851cee7c496758731629255e61ccbdda46bc52d0f1d801"
    )
    "backend/tests/test_layer3a_identity_models.py" = @(
        "184eb425d2bfff1959cd0284e9b1c165bd4ec28d02a446de5c68c3eb1adf5207"
    )
    "backend/tests/test_layer3a_persona_engine.py" = @(
        "b6fac10171577c91c12bf1bf6a88e474872b49e8cf3108d314dab6d888b2baae"
        "957d7e0e92870c23d346ed1981898d0d273a0a2a2cf38c771eea0d845a226ec0"
    )
    "backend/tests/test_layer3a_selfmod_api.py" = @(
        "c97d0f3de447ba5094a7125c3d42c2583c442a474f82835be6257c23dfae42a3"
    )
    "backend/tests/test_layer3a_selfmod_governance.py" = @(
        "7d8c56922072e0fa10bac945d00a55508ea810568815c96125522d90b8d00b3a"
    )
    "backend/tests/test_supervised_maintenance.py" = @(
        "f22cd6a5d9f021529903c55dd168706425c3e6d4355098915f92f38f66fc7cd3"
    )
}

function Test-ShouldSkip {
    param([string]$Path)
    foreach ($pattern in $skipFiles) {
        if ($Path -like $pattern) { return $true }
    }
    return $false
}

function Get-LineHash {
    param([string]$Line)
    $bytes = [Text.Encoding]::UTF8.GetBytes($Line)
    return [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($bytes)).ToLowerInvariant()
}

function Get-MatchLineMetadata {
    param(
        [string]$Content,
        [System.Text.RegularExpressions.Match]$Match
    )
    $lineStart = if ($Match.Index -eq 0) { 0 } else { $Content.LastIndexOf("`n", $Match.Index - 1) + 1 }
    $lineEnd = $Content.IndexOf("`n", $Match.Index)
    if ($lineEnd -lt 0) { $lineEnd = $Content.Length }
    $line = $Content.Substring($lineStart, $lineEnd - $lineStart).TrimEnd("`r")
    $lineNumber = [regex]::Matches($Content.Substring(0, $lineStart), "`n").Count + 1
    return [PSCustomObject]@{ Line = $line; LineNumber = $lineNumber }
}

$findings = @()
$approvedFixtureMatches = 0
$usedSyntheticFixtureHashes = @{}

foreach ($file in $trackedFiles) {
    if (Test-ShouldSkip -Path $file) { continue }
    $fullPath = Join-Path $repoRoot $file
    if (-not (Test-Path $fullPath -PathType Leaf)) { continue }

    try {
        $content = Get-Content -Path $fullPath -Raw -ErrorAction Stop
    } catch {
        continue  # binary file or unreadable - skip rather than fail the whole scan
    }
    if (-not $content) { continue }

    foreach ($p in $patterns) {
        $matches = [regex]::Matches($content, $p.Pattern)
        foreach ($m in $matches) {
            $lineMetadata = Get-MatchLineMetadata -Content $content -Match $m
            $lineHash = Get-LineHash -Line $lineMetadata.Line
            $approvedHashes = $approvedSyntheticFixtureLineHashes[$file]
            if ($null -ne $approvedHashes -and $approvedHashes -contains $lineHash) {
                $approvedFixtureMatches += 1
                if (-not $usedSyntheticFixtureHashes.ContainsKey($file)) {
                    $usedSyntheticFixtureHashes[$file] = @()
                }
                $usedSyntheticFixtureHashes[$file] += $lineHash
                continue
            }
            $findings += [PSCustomObject]@{
                File        = $file
                Line        = $lineMetadata.LineNumber
                Description = $p.Description
            }
        }
    }
}

# Stale exceptions are configuration errors for tracked fixture files. This
# prevents a deleted/changed fixture from leaving a dormant bypass behind.
foreach ($file in $approvedSyntheticFixtureLineHashes.Keys) {
    if ($trackedFiles -notcontains $file) { continue }
    foreach ($expectedHash in $approvedSyntheticFixtureLineHashes[$file]) {
        if ($usedSyntheticFixtureHashes[$file] -notcontains $expectedHash) {
            $findings += [PSCustomObject]@{
                File        = $file
                Line        = 0
                Description = "stale synthetic fixture exception"
            }
        }
    }
}

Write-Output "=== ECHO secret scan ==="
Write-Output "Scanned $($trackedFiles.Count) tracked files."
Write-Output "Approved synthetic fixture matches: $approvedFixtureMatches."
Write-Output ""

if ($findings.Count -eq 0) {
    Write-Output "No likely secrets found in tracked files."
    exit 0
}

Write-Warning "Found $($findings.Count) potential secret(s):"
foreach ($f in $findings) {
    Write-Output "  FILE: $($f.File):$($f.Line)"
    Write-Output "  TYPE: $($f.Description)"
    Write-Output ""
}
Write-Warning "STOP - do not push until these are resolved. If real, rotate the key immediately and remove it from tracked files (a new commit is not enough if it was ever pushed - the key must be rotated)."
exit 1
