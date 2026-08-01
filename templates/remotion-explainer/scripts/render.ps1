# Renders a Remotion project with timestamped output and log names.
# Reads project.json for compositionId and outputPrefix.
#
# Usage (from project root):
#   .\scripts\render.ps1
#   .\scripts\render.ps1 -WhatsApp
#
# Outputs:
#   out/<outputPrefix>_YYYYMMDD_HHMMSS.mp4
#   out/<outputPrefix>_WhatsApp_YYYYMMDD_HHMMSS.mp4  (with -WhatsApp)
#   out/render_YYYYMMDD_HHMMSS.log

param(
    [switch]$WhatsApp,
    [switch]$SkipVisualQA
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path $PSScriptRoot -Parent
Set-Location $projectRoot

$configPath = Join-Path $projectRoot "project.json"
if (-not (Test-Path $configPath)) {
    Write-Error "project.json not found in $projectRoot"
    exit 1
}

$config = Get-Content $configPath -Raw | ConvertFrom-Json
$compositionId = $config.compositionId
$outputPrefix  = $config.outputPrefix
$renderConcurrency = if ($config.renderConcurrency) { [int]$config.renderConcurrency } else { 2 }
$renderMuted = if ($null -ne $config.renderMuted) { [bool]$config.renderMuted } else { $false }

if (-not $compositionId -or -not $outputPrefix) {
    Write-Error "project.json must define compositionId and outputPrefix"
    exit 1
}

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

if (-not $SkipVisualQA) {
    $qaFrames = if ($null -ne $config.qa -and $null -ne $config.qa.frames) { @($config.qa.frames) } else { @() }
    if ($qaFrames.Count -lt 3) {
        throw "Final render blocked: set at least three project.json qa.frames, render and inspect them with npm run qa:layout, then mark the review."
    }
    $reviewPath = Join-Path $projectRoot "out\qa\visual-qa-review.json"
    if (-not (Test-Path -LiteralPath $reviewPath)) {
        throw "Final render blocked: visual QA is not recorded. Run npm run qa:layout, inspect the PNGs, then run npm run qa:layout -- -MarkReviewed."
    }
    $review = Get-Content -LiteralPath $reviewPath -Raw | ConvertFrom-Json
    $reviewFrames = @($review.frames | ForEach-Object { [int]$_ } | Sort-Object -Unique)
    $expectedFrames = @($qaFrames | ForEach-Object { [int]$_ } | Sort-Object -Unique)
    if ($review.compositionId -ne $compositionId -or (($reviewFrames -join ",") -ne ($expectedFrames -join ","))) {
        throw "Final render blocked: the visual-QA marker does not match this composition and qa.frames configuration. Re-run and review the layout samples."
    }
    $reviewedInputTime = [DateTime]$review.latestInputWriteUtc
    if ((Get-QAInputLatestWriteUtc) -gt $reviewedInputTime) {
        throw "Final render blocked: source or assets changed after the visual review. Re-run layout QA and mark it reviewed again."
    }
}

$stamp  = Get-Date -Format "yyyyMMdd_HHmmss"
$outDir = "out"
New-Item -ItemType Directory -Force $outDir | Out-Null

$master = Join-Path $outDir "${outputPrefix}_$stamp.mp4"
$log    = Join-Path $outDir "render_$stamp.log"

Write-Host "Rendering $compositionId -> $master (log: $log)"
$previousErrorAction = $ErrorActionPreference
$ErrorActionPreference = "Continue"
$renderArgs = @(
    "remotion", "render", "src/index.ts", $compositionId, $master,
    "--codec", "h264",
    "--concurrency", $renderConcurrency,
    "--pixel-format", "yuv420p",
    "--log=error"
)
if ($renderMuted) {
    $renderArgs += "--muted"
}
& npx.cmd @renderArgs
$renderExitCode = $LASTEXITCODE
$ErrorActionPreference = $previousErrorAction
"Render command completed with exit code $renderExitCode" | Set-Content -LiteralPath $log -Encoding utf8
if ($renderExitCode -ne 0) {
    Write-Error "Render failed (exit $renderExitCode). See $log"
    exit $renderExitCode
}
Write-Host "Master render complete: $master"

$ffprobe = Get-Command ffprobe -ErrorAction SilentlyContinue
if (-not $ffprobe) {
    throw "Final verification requires ffprobe on PATH. The MP4 exists but has not passed metadata QA."
}
$probeText = (& $ffprobe.Source -v error `
    -show_entries "format=duration:stream=codec_type,width,height,avg_frame_rate,nb_frames" `
    -of json $master) -join [Environment]::NewLine
if ($LASTEXITCODE -ne 0) {
    throw "ffprobe could not inspect the rendered master: $master"
}
$probe = $probeText | ConvertFrom-Json
$streams = @($probe.streams)
$videoStream = @($streams | Where-Object { $_.codec_type -eq "video" }) | Select-Object -First 1
$audioStreams = @($streams | Where-Object { $_.codec_type -eq "audio" })
if (-not $videoStream) {
    throw "Rendered master has no video stream: $master"
}
if ([int]$videoStream.width -ne [int]$config.width -or [int]$videoStream.height -ne [int]$config.height) {
    throw "Rendered dimensions $($videoStream.width)x$($videoStream.height) do not match project.json $($config.width)x$($config.height)."
}
$rateParts = ([string]$videoStream.avg_frame_rate).Split('/')
$actualFps = if ($rateParts.Count -eq 2 -and [double]$rateParts[1] -ne 0) {
    [double]$rateParts[0] / [double]$rateParts[1]
} else {
    [double]$videoStream.avg_frame_rate
}
if ([math]::Abs($actualFps - [double]$config.fps) -gt 0.001) {
    throw "Rendered frame rate $actualFps does not match project.json $($config.fps)."
}
if ($renderMuted -and $audioStreams.Count -gt 0) {
    throw "renderMuted is true but the master contains an audio stream."
}

$duration = [double]::Parse([string]$probe.format.duration, [Globalization.CultureInfo]::InvariantCulture)
if ($null -ne $config.expectedDurationSeconds) {
    $expectedDuration = [double]$config.expectedDurationSeconds
    $durationTolerance = if ($null -ne $config.durationToleranceSeconds) { [double]$config.durationToleranceSeconds } else { 0.05 }
    if ([math]::Abs($duration - $expectedDuration) -gt $durationTolerance) {
        throw "Rendered duration $duration s is outside the expected $expectedDuration s ± $durationTolerance s."
    }
    if ($videoStream.nb_frames) {
        $expectedFrames = [int][math]::Round($expectedDuration * [double]$config.fps)
        if ([int]$videoStream.nb_frames -ne $expectedFrames) {
            throw "Rendered frame count $($videoStream.nb_frames) does not match expected $expectedFrames."
        }
    }
}
Write-Host "Verified master: $duration s, $($videoStream.width)x$($videoStream.height), $actualFps fps, $($audioStreams.Count) audio stream(s)"

if ($WhatsApp) {
    $wa    = Join-Path $outDir "${outputPrefix}_WhatsApp_$stamp.mp4"
    $waLog = Join-Path $outDir "compress_$stamp.log"
    Write-Host "Compressing WhatsApp version -> $wa (log: $waLog)"
    $compressionArgs = @(
        "-v", "warning", "-i", $master,
        "-vf", "scale=1280:720",
        "-c:v", "libx264", "-preset", "slow",
        "-b:v", "550k", "-maxrate", "750k", "-bufsize", "1200k",
        "-pix_fmt", "yuv420p", "-profile:v", "main", "-level", "3.1",
        "-movflags", "+faststart"
    )
    if ($renderMuted) {
        $compressionArgs += "-an"
    } else {
        $compressionArgs += @("-c:a", "aac", "-b:a", "96k")
    }
    $compressionArgs += @("-y", $wa)
    & ffmpeg @compressionArgs *> $waLog
    if ($LASTEXITCODE -ne 0) {
        Write-Error "Compression failed (exit $LASTEXITCODE). See $waLog"
        exit $LASTEXITCODE
    }
    $sizeMB = [math]::Round((Get-Item $wa).Length / 1MB, 1)
    Write-Host "WhatsApp version complete: $wa ($sizeMB MB)"
    if ($sizeMB -gt 15.8) {
        Write-Warning "File exceeds the 16 MB WhatsApp media limit - lower -b:v in render.ps1 and retry."
    }
}
