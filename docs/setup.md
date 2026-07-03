# Setup Guide

## Prerequisites

Install once per machine:

| Tool | Check | Install (Windows) |
|------|-------|-------------------|
| Node.js 20+ | `node --version` | [nodejs.org](https://nodejs.org) |
| ffmpeg | `ffmpeg -version` | `winget install Gyan.FFmpeg` |
| Python 3.11+ | `python --version` | [python.org](https://python.org) |
| edge-tts | `python -c "import edge_tts"` | `pip install edge-tts` |
| Git | `git --version` | `winget install Git.Git` |

## Step 1 — Clone the workspace

```powershell
git clone <repo-url> Content_Creation
cd Content_Creation
```

## Step 2 — Install agent skills

```powershell
.\scripts\setup-skills.ps1
```

This installs skills listed in `skills-lock.json` into `.agents/skills/`:

- **remotion-production** — full Remotion video pipeline
- **setup-guide** — Remotion Superpowers first-time setup
- **stop-slop** — narration polish (removes AI writing tells)
- **design-taste-frontend** — visual quality for on-screen layouts

## Step 3 — Configure GLM 5.2 in Claude Code

1. Copy the example config:
   ```powershell
   copy .claude\settings.json.example .claude\settings.json
   ```
2. Edit `.claude/settings.json` — replace `YOUR_ZAI_API_KEY_HERE` with your z.ai API key.
3. Restart Claude Code.
4. Run `/model` and select **GLM 5.2**.

**Compliance note:** z.ai cloud API traffic may route through China-hosted servers. Do not send sensitive proprietary content if your org's policy forbids it.

Alternative one-line installer: [sungmanch/claude-glm-agent](https://github.com/sungmanch/claude-glm-agent)

## Step 4 — Create or open a project

**New project:**
```powershell
.\scripts\new-project.ps1 -Name "acme-intro" -Type remotion-explainer
cd projects\acme-intro
npm install
```

**Local project (after scaffolding):**
```powershell
cd projects\<your-project-name>
npm install
npm run dev
```

## Step 5 — Produce a test video

In Claude Code, with the project folder open:

```
Read CLAUDE.md and projects/<name>/brief.md.
Draft a 60-second explainer script (3 scenes). Run stop-slop on the narration.
Get my approval, then generate voiceover and build the Remotion composition.
Render with npm run render:whatsapp.
```

## Optional — Other video paths

| Path | Additional install | When |
|------|-------------------|------|
| OpenMontage | Install into Claude Code | Fastest zero-to-video from one prompt |
| Hyperframes | HeyGen OSS skill | HTML-based motion, scheduled content |
| video-use | ffmpeg + ElevenLabs API key | Editing screen recordings |

See [workflow-guide.md](workflow-guide.md) for the full decision tree.

## Troubleshooting

| Problem | Fix |
|---------|-----|
| `edge-tts` not found | Use `python -m edge_tts` or add Python Scripts to PATH |
| Render fails on Windows | Ensure no stale `node.exe` holds log files; kill orphaned processes |
| WhatsApp file >16 MB | Lower `-b:v` in `scripts/render.ps1` (try 450k) |
| Skills not loading | Re-run `setup-skills.ps1`; verify `.agents/skills/` exists |
