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
    [switch]$WhatsApp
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

if (-not $compositionId -or -not $outputPrefix) {
    Write-Error "project.json must define compositionId and outputPrefix"
    exit 1
}

$stamp  = Get-Date -Format "yyyyMMdd_HHmmss"
$outDir = "out"
New-Item -ItemType Directory -Force $outDir | Out-Null

$master = Join-Path $outDir "${outputPrefix}_$stamp.mp4"
$log    = Join-Path $outDir "render_$stamp.log"

Write-Host "Rendering $compositionId -> $master (log: $log)"
npx remotion render $compositionId $master --codec h264 *> $log
if ($LASTEXITCODE -ne 0) {
    Write-Error "Render failed (exit $LASTEXITCODE). See $log"
    exit $LASTEXITCODE
}
Write-Host "Master render complete: $master"

if ($WhatsApp) {
    $wa    = Join-Path $outDir "${outputPrefix}_WhatsApp_$stamp.mp4"
    $waLog = Join-Path $outDir "compress_$stamp.log"
    Write-Host "Compressing WhatsApp version -> $wa (log: $waLog)"
    ffmpeg -v warning -i $master -vf "scale=1280:720" `
        -c:v libx264 -preset slow -b:v 550k -maxrate 750k -bufsize 1200k `
        -pix_fmt yuv420p -profile:v main -level 3.1 -movflags +faststart `
        -c:a aac -b:a 96k -y $wa *> $waLog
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
