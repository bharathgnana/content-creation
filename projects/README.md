# Projects

Local video production folders — **not committed to git**. Each teammate scaffolds their own under `projects/<name>/`.

## Create a new project

```powershell
cd Content_Creation
.\scripts\new-project.ps1 -Name "client-name-intro" -Title "Client Name Intro"
cd projects\client-name-intro
npm install
```

Then open in Claude Code:

```
Read ../../CLAUDE.md and brief.md. Draft a 60-second explainer script.
Run stop-slop on the narration. Get my approval, then build and render.
```

## Project structure (every local project)

```
projects/<name>/          ← gitignored
├── brief.md              # Audience, goal, tone, structure
├── project.json          # compositionId, outputPrefix, voice, brand colors
├── plans/                # Plan files with YAML todo tracking
├── whatsapp-summary.txt  # Forwardable text summary
├── package.json
├── scripts/
│   ├── render.ps1        # Timestamped render + WhatsApp compress
│   ├── generate_voiceover.py
│   └── build_image_manifest.py
├── public/
│   ├── audio/            # Per-scene MP3s + durations.json
│   ├── images/           # Scene backdrops
│   └── logos/
├── src/                  # Remotion composition
└── out/                  # Timestamped renders
```

## Why projects are gitignored

Project folders contain client-specific scripts, brand assets, voiceover audio, rendered MP4s, and handover notes. The repo ships only **templates** and **tooling** so any team can clone once and produce videos for any client locally.
