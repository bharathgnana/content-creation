# Render declared review frames and record a human visual-review marker.
# Run without -MarkReviewed to create frames; inspect them; then run again with -MarkReviewed.

[CmdletBinding()]
param(
    [string[]]$Frames = @(),
    [string]$EntryPoint = "src/index.ts",
    [switch]$MarkReviewed
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path $PSScriptRoot -Parent
Set-Location $projectRoot

function Get-QAInputLatestWriteUtc {
    $targets = @(
        (Join-Path $projectRoot "src"),
        (Join-Path $projectRoot "public"),
        (Join-Path $projectRoot "project.json")
    )
    $files = @()
    foreach ($target in $targets) {
        if (-not (Test-Path -LiteralPath $target)) {
            continue
        }
        $item = Get-Item -LiteralPath $target
        if ($item.PSIsContainer) {
            $files += Get-ChildItem -LiteralPath $target -File -Recurse
        } else {
            $files += $item
        }
    }
    if ($files.Count -eq 0) {
        return [DateTime]::UtcNow
    }
    return ($files | Sort-Object LastWriteTimeUtc -Descending | Select-Object -First 1).LastWriteTimeUtc
}

$configPath = Join-Path $projectRoot "project.json"
if (-not (Test-Path -LiteralPath $configPath)) {
    throw "project.json not found in $projectRoot"
}
$config = Get-Content -LiteralPath $configPath -Raw | ConvertFrom-Json
if (-not $config.compositionId) {
    throw "project.json must define compositionId"
}

if ($Frames.Count -eq 0 -and $null -ne $config.qa -and $null -ne $config.qa.frames) {
    $Frames = @($config.qa.frames | ForEach-Object { [string]$_ })
}
$Frames = @(
    $Frames |
        ForEach-Object { $_ -split ',' } |
        Where-Object { $_ -match '^\s*\d+\s*$' } |
        ForEach-Object { [int]$_.Trim() } |
        Sort-Object -Unique
)
if ($Frames.Count -lt 3) {
    throw "Visual QA requires at least three configured frames. Set project.json qa.frames to scene entry, middle, and late-state frames before final render."
}
if (($Frames | Where-Object { $_ -lt 0 }).Count -gt 0) {
    throw "QA frame values must be non-negative integers."
}

$qaRoot = Join-Path $projectRoot "out\qa"
New-Item -ItemType Directory -Force $qaRoot | Out-Null
$reviewPath = Join-Path $qaRoot "visual-qa-review.json"

if ($MarkReviewed) {
    $frameDirectories = Get-ChildItem -LiteralPath $qaRoot -Directory -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -like "layout_*" } |
        Sort-Object LastWriteTime -Descending
    if ($frameDirectories.Count -eq 0) {
        throw "No layout QA frames found. Run this script without -MarkReviewed, inspect the PNGs, then mark the review."
    }
    $samplePath = Join-Path $frameDirectories[0].FullName "qa-sample.json"
    if (-not (Test-Path -LiteralPath $samplePath)) {
        throw "The latest layout QA output has no sample manifest. Re-run the layout sampler before marking review."
    }
    $sample = Get-Content -LiteralPath $samplePath -Raw | ConvertFrom-Json
    $sampleFrames = @($sample.frames | ForEach-Object { [int]$_ } | Sort-Object -Unique)
    if ($sample.compositionId -ne $config.compositionId -or (($sampleFrames -join ",") -ne ($Frames -join ","))) {
        throw "The latest layout QA output does not match this composition and qa.frames configuration. Re-run the layout sampler."
    }
    $sampleInputTime = [DateTime]$sample.latestInputWriteUtc
    if ((Get-QAInputLatestWriteUtc) -gt $sampleInputTime) {
        throw "Source or assets changed after the layout samples were rendered. Re-run the layout sampler before marking review."
    }
    $review = [ordered]@{
        compositionId = [string]$config.compositionId
        entryPoint = $EntryPoint
        frames = $Frames
        reviewedAtUtc = [DateTime]::UtcNow.ToString("O")
        latestInputWriteUtc = $sampleInputTime.ToString("O")
        checklist = @(
            "Text is fully contained by its intended card or panel at entry, middle, and late animation states.",
            "No brand lockup, pill, label, or source card overflows or overlaps an unrelated element.",
            "Generated footage contains no unintended text, logo, watermark, or UI and does not intrude into copy-safe space.",
            "All product claims and deterministic text are legible at the target output size."
        )
    }
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [IO.File]::WriteAllText($reviewPath, ($review | ConvertTo-Json -Depth 4), $utf8NoBom)
    Write-Host "Visual QA review recorded: $reviewPath"
    exit 0
}

$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$outputDir = Join-Path $qaRoot "layout_$stamp"
New-Item -ItemType Directory -Force $outputDir | Out-Null

foreach ($frame in $Frames) {
    $output = Join-Path $outputDir ("frame_{0:D5}.png" -f $frame)
    & npx.cmd remotion still $EntryPoint $config.compositionId $output --frame=$frame --log=error
    if ($LASTEXITCODE -ne 0) {
        throw "Remotion could not render QA frame $frame"
    }
}

$sample = [ordered]@{
    compositionId = [string]$config.compositionId
    entryPoint = $EntryPoint
    frames = $Frames
    sampledAtUtc = [DateTime]::UtcNow.ToString("O")
    latestInputWriteUtc = (Get-QAInputLatestWriteUtc).ToString("O")
}
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[IO.File]::WriteAllText((Join-Path $outputDir "qa-sample.json"), ($sample | ConvertTo-Json -Depth 3), $utf8NoBom)

$manifest = @(
    "Layout visual QA",
    "Composition: $($config.compositionId)",
    "Frames: $($Frames -join ', ')",
    "",
    "Required review:",
    "- Text, logos, labels, pills, and cards remain inside their intended bounds.",
    "- Inspect scene entry, middle, and late-state frames; transforms can create overflow only during animation.",
    "- Use a compact lockup or a measured container when a brand lockup appears inside a fixed-width card.",
    "- Review generated-video sample frames separately with qa-generated-video.ps1.",
    "",
    "After visual inspection, record the review:",
    ".\\scripts\\qa-remotion-layout.ps1 -MarkReviewed"
)
[IO.File]::WriteAllText((Join-Path $outputDir "README.txt"), ($manifest -join [Environment]::NewLine), $utf8NoBom)
Write-Host "Layout QA frames: $outputDir"
Write-Host "Inspect every PNG, then run .\\scripts\\qa-remotion-layout.ps1 -MarkReviewed before the final render."
