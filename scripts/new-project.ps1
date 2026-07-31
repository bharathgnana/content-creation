# Scaffold a new video project from a template.
#
# Usage:
#   .\scripts\new-project.ps1 -Name "acme-intro" -Type remotion-explainer
#   .\scripts\new-project.ps1 -Name "acme-intro" -Title "Acme Corp Intro" -CompositionId "AcmeIntro"

param(
    [Parameter(Mandatory = $true)]
    [string]$Name,

    [string]$Type = "remotion-explainer",
    [string]$Title = "",
    [string]$CompositionId = "",
    [string]$OutputPrefix = ""
)

$ErrorActionPreference = "Stop"
$workspaceRoot = Split-Path $PSScriptRoot -Parent
$templateDir   = Join-Path $workspaceRoot "templates\$Type"
$projectDir    = Join-Path $workspaceRoot "projects\$Name"

if (-not (Test-Path $templateDir)) {
    Write-Error "Template not found: templates\$Type"
    exit 1
}
if (Test-Path $projectDir) {
    Write-Error "Project already exists: projects\$Name"
    exit 1
}

# Derive defaults from name
if (-not $Title) {
    $Title = ($Name -replace '-', ' ' -replace '\b(\w)', { $_.Value.ToUpper() })
}
if (-not $CompositionId) {
    $parts = ($Name -split '-') | ForEach-Object { $_.Substring(0,1).ToUpper() + $_.Substring(1) }
    $CompositionId = ($parts -join '') + "Video"
}
if (-not $OutputPrefix) {
    $OutputPrefix = ($Name -split '-' | ForEach-Object { $_.Substring(0,1).ToUpper() + $_.Substring(1) }) -join '_'
}

Write-Host "Creating project: projects\$Name"
Write-Host "  Title:         $Title"
Write-Host "  CompositionId: $CompositionId"
Write-Host "  OutputPrefix:  $OutputPrefix"

New-Item -ItemType Directory -Force $projectDir | Out-Null
New-Item -ItemType Directory -Force (Join-Path $projectDir "plans") | Out-Null
New-Item -ItemType Directory -Force (Join-Path $projectDir "config\wangp") | Out-Null
New-Item -ItemType Directory -Force (Join-Path $projectDir "public\audio") | Out-Null
New-Item -ItemType Directory -Force (Join-Path $projectDir "public\footage") | Out-Null
New-Item -ItemType Directory -Force (Join-Path $projectDir "public\images") | Out-Null
New-Item -ItemType Directory -Force (Join-Path $projectDir "public\logos") | Out-Null
New-Item -ItemType Directory -Force (Join-Path $projectDir "out") | Out-Null
New-Item -ItemType Directory -Force (Join-Path $projectDir "src\scenes") | Out-Null
New-Item -ItemType Directory -Force (Join-Path $projectDir "src\components") | Out-Null
New-Item -ItemType Directory -Force (Join-Path $projectDir "scripts") | Out-Null

# Copy template scripts
Copy-Item "$templateDir\scripts\*" (Join-Path $projectDir "scripts\") -Recurse

# Copy and substitute templates
$subs = @{
    "{{PROJECT_TITLE}}"  = $Title
    "{{COMPOSITION_ID}}" = $CompositionId
    "{{OUTPUT_PREFIX}}"  = $OutputPrefix
    "{{ONE_LINE_SUMMARY}}" = "$Title - video production"
    "{{PLAN_FILENAME}}"  = "$Name-plan.md"
    "{{GOAL_DESCRIPTION}}" = "Produce a professional explainer video for $Title."
}

function Apply-Substitutions([string]$text) {
    foreach ($key in $subs.Keys) {
        $text = $text -replace [regex]::Escape($key), $subs[$key]
    }
    return $text
}

function Write-Utf8NoBom([string]$path, [string]$text) {
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($path, $text, $utf8NoBom)
}

# brief.md
$brief = Apply-Substitutions (Get-Content "$templateDir\BRIEF.template.md" -Raw)
Write-Utf8NoBom (Join-Path $projectDir "brief.md") $brief

# plan
$plan = Apply-Substitutions (Get-Content "$templateDir\PLAN.template.md" -Raw)
Write-Utf8NoBom (Join-Path $projectDir "plans\$Name-plan.md") $plan

# project.json
$projJson = Apply-Substitutions (Get-Content "$templateDir\project.json" -Raw)
Write-Utf8NoBom (Join-Path $projectDir "project.json") $projJson

# video generation job manifest
$videoJobs = Apply-Substitutions (Get-Content "$templateDir\VIDEO_JOBS.template.json" -Raw)
Write-Utf8NoBom (Join-Path $projectDir "video-jobs.json") $videoJobs

# whatsapp summary template (keep as reference)
Copy-Item "$templateDir\whatsapp-summary.template.txt" (Join-Path $projectDir "whatsapp-summary.template.txt")

# Minimal package.json for Remotion
$pkg = @{
    name = $Name
    version = "1.0.0"
    private = $true
    description = "$Title (Remotion)"
    scripts = @{
        dev = "remotion studio"
        "video:plan" = "node scripts/generate-video.mjs --plan-only"
        "video:generate" = "node scripts/generate-video.mjs"
        "test:video-router" = "node --test scripts/tests/video-router.test.mjs"
        "qa:layout" = "powershell -ExecutionPolicy Bypass -File scripts/qa-remotion-layout.ps1"
        "qa:assets" = "powershell -ExecutionPolicy Bypass -File scripts/qa-generated-video.ps1"
        render = "powershell -ExecutionPolicy Bypass -File scripts/render.ps1"
        "render:whatsapp" = "powershell -ExecutionPolicy Bypass -File scripts/render.ps1 -WhatsApp"
    }
    dependencies = @{
        react = "^19.0.0"
        "react-dom" = "^19.0.0"
        remotion = "^4.0.0"
        "@remotion/cli" = "^4.0.0"
    }
    devDependencies = @{
        "@types/react" = "^19.0.0"
        typescript = "^5.5.0"
    }
} | ConvertTo-Json -Depth 4
Write-Utf8NoBom (Join-Path $projectDir "package.json") $pkg

# Minimal tsconfig + remotion config
$tsconfig = @'
{
  "compilerOptions": {
    "target": "ES2022",
    "module": "ESNext",
    "moduleResolution": "Bundler",
    "jsx": "react-jsx",
    "strict": true,
    "skipLibCheck": true,
    "esModuleInterop": true,
    "forceConsistentCasingInFileNames": true,
    "noEmit": true,
    "lib": ["ES2022", "DOM"]
  },
  "include": ["src"]
}
'@
Write-Utf8NoBom (Join-Path $projectDir "tsconfig.json") $tsconfig

$remotionConfig = @'
import { Config } from "@remotion/cli/config";
Config.setVideoImageFormat("jpeg");
Config.setOverwriteOutput(true);
Config.setCodec("h264");
'@
Write-Utf8NoBom (Join-Path $projectDir "remotion.config.ts") $remotionConfig

Write-Host ""
Write-Host "Project created at: projects\$Name"
Write-Host ""
Write-Host "Next steps:"
Write-Host "  cd projects\$Name"
Write-Host "  npm install"
Write-Host "  Edit brief.md and plans\$Name-plan.md"
Write-Host "  Edit video-jobs.json, then run npm run video:plan before generating footage"
Write-Host "  Open in Claude Code and prompt: Read CLAUDE.md and brief.md, then build the video."
