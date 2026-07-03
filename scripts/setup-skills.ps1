# Verify agent skills listed in skills-lock.json are present in .agents/skills/.
# Usage: .\scripts\setup-skills.ps1

$ErrorActionPreference = "Stop"
$workspaceRoot = Split-Path $PSScriptRoot -Parent
$lockPath = Join-Path $workspaceRoot "skills-lock.json"
$skillsDir = Join-Path $workspaceRoot ".agents\skills"

if (-not (Test-Path $lockPath)) {
    Write-Error "skills-lock.json not found"
    exit 1
}

$lock = Get-Content $lockPath -Raw | ConvertFrom-Json
$missing = @()
$found = @()

foreach ($skillName in $lock.skills.PSObject.Properties.Name) {
    $skillPath = Join-Path $skillsDir "$skillName\SKILL.md"
    if (Test-Path $skillPath) {
        $found += $skillName
    } else {
        $missing += $skillName
    }
}

Write-Host "Skills check (.agents/skills/):"
foreach ($s in $found) { Write-Host "  [OK]   $s" }
foreach ($s in $missing) { Write-Host "  [MISS] $s" }

if ($missing.Count -gt 0) {
    Write-Host ""
    Write-Host "Missing skills - see skills-lock.json for sources."
    exit 1
}

Write-Host ""
Write-Host "All $($found.Count) skills present."

Write-Host ""
Write-Host "Prerequisites:"
if (Get-Command node -ErrorAction SilentlyContinue) {
    Write-Host "  [OK]   node: $(node --version)"
} else { Write-Host "  [MISS] node" }

if (Get-Command ffmpeg -ErrorAction SilentlyContinue) {
    Write-Host "  [OK]   ffmpeg"
} else { Write-Host "  [MISS] ffmpeg" }

if (Get-Command python -ErrorAction SilentlyContinue) {
    Write-Host "  [OK]   python: $(python --version)"
} else { Write-Host "  [MISS] python" }

$edgeCheck = python -c "import edge_tts" 2>&1
if ($LASTEXITCODE -eq 0) {
    Write-Host "  [OK]   edge-tts"
} else {
    Write-Host "  [MISS] edge-tts (pip install edge-tts)"
}

$glmConfig = Join-Path $workspaceRoot ".claude\settings.json"
if (-not (Test-Path $glmConfig)) {
    Write-Host ""
    Write-Host "GLM 5.2 not configured. Copy .claude/settings.json.example to .claude/settings.json"
}

Write-Host ""
Write-Host "Setup check complete. See README.md and CLAUDE.md for onboarding."
