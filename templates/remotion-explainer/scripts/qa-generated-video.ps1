# Extract review frames from generated video assets before they are used in a composition.
# This is a visual gate: inspect every output and scrub the clip. It does not claim OCR-level validation.

[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string[]]$InputFile,

    [ValidateRange(3, 20)]
    [int]$Samples = 5,

    [string]$DockerImage = ""
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path $PSScriptRoot -Parent
Set-Location $projectRoot

$ffmpeg = Get-Command ffmpeg -ErrorAction SilentlyContinue
$ffprobe = Get-Command ffprobe -ErrorAction SilentlyContinue
$docker = Get-Command docker -ErrorAction SilentlyContinue
$useDocker = $false
if (-not $ffmpeg -or -not $ffprobe) {
    if (-not $DockerImage) {
        throw "ffmpeg and ffprobe are required for generated-video QA. Install ffmpeg, or rerun with -DockerImage <image-containing-ffmpeg>."
    }
    if (-not $docker) {
        throw "Docker is required when -DockerImage is supplied. Install Docker or install ffmpeg locally."
    }
    $useDocker = $true
}

function Get-ProjectRelativeUnixPath([string]$path) {
    $relative = $path.Substring($projectRoot.Length).TrimStart([char[]]@('\', '/'))
    if ($relative.StartsWith("..")) {
        throw "Docker QA assets must be inside the project directory: $path"
    }
    return "/project/" + $relative.Replace('\', '/')
}

$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$qaRoot = Join-Path $projectRoot "out\qa\generated_$stamp"
New-Item -ItemType Directory -Force $qaRoot | Out-Null

$reviewNotes = @(
    "Generated-video review gate",
    "Inspect every PNG and scrub the full clip before integration.",
    "Reject unintended readable text, word fragments, labels, logos, watermarks, geometry drift, duplicate objects, camera jumps, or copy-safe-area intrusions.",
    "Do not mask a failed generated asset with an overlay. Exclude or regenerate it.",
    ""
)

foreach ($input in $InputFile) {
    $resolved = (Resolve-Path -LiteralPath $input -ErrorAction Stop).Path
    if ($useDocker) {
        $mount = "${projectRoot}:/project"
        $dockerInput = Get-ProjectRelativeUnixPath $resolved
        $durationText = & $docker.Source run --rm -v $mount $DockerImage ffprobe -v error -show_entries format=duration -of default=nokey=1:noprint_wrappers=1 $dockerInput
    } else {
        $durationText = & $ffprobe.Source -v error -show_entries format=duration -of default=nokey=1:noprint_wrappers=1 $resolved
    }
    $duration = [double]::Parse($durationText, [Globalization.CultureInfo]::InvariantCulture)
    if ($duration -le 0) {
        throw "Unable to read a positive duration from $resolved"
    }

    $assetName = [IO.Path]::GetFileNameWithoutExtension($resolved) -replace '[^a-zA-Z0-9._-]', '_'
    $assetDir = Join-Path $qaRoot $assetName
    New-Item -ItemType Directory -Force $assetDir | Out-Null
    $reviewNotes += "Asset: $resolved ($([math]::Round($duration, 3))s)"

    for ($index = 0; $index -lt $Samples; $index++) {
        $ratio = if ($Samples -eq 1) { 0 } else { $index / ($Samples - 1) }
        $seconds = [math]::Min($duration - 0.05, [math]::Max(0, $duration * $ratio))
        $secondsText = $seconds.ToString("0.###", [Globalization.CultureInfo]::InvariantCulture)
        $output = Join-Path $assetDir ("frame_{0:D2}_{1}s.png" -f $index, $secondsText.Replace('.', '_'))
        if ($useDocker) {
            $mount = "${projectRoot}:/project"
            $dockerOutput = Get-ProjectRelativeUnixPath $output
            & $docker.Source run --rm -v $mount $DockerImage ffmpeg -hide_banner -loglevel error -ss $secondsText -i $dockerInput -frames:v 1 -y $dockerOutput
        } else {
            & $ffmpeg.Source -hide_banner -loglevel error -ss $secondsText -i $resolved -frames:v 1 -y $output
        }
        if ($LASTEXITCODE -ne 0) {
            throw "ffmpeg could not extract $output"
        }
        $reviewNotes += "  $output"
    }
    $reviewNotes += ""
}

$notesPath = Join-Path $qaRoot "README.txt"
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[IO.File]::WriteAllText($notesPath, ($reviewNotes -join [Environment]::NewLine), $utf8NoBom)
Write-Host "Generated-asset review frames: $qaRoot"
Write-Host "Inspect the PNGs and scrub each clip. Reject any unintended generated text or unstable visual."
