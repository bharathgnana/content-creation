# Content Creation Workspace

Team workspace for producing professional marketing videos, explainers, and app guides using **Claude Code / Cursor + GLM 5.2**, deterministic Remotion, and optional Higgsfield motion augmentation.

## Quick start (30 minutes)

```powershell
# 1. Clone and enter
git clone <repo-url> Content_Creation
cd Content_Creation

# 2. Install agent skills (Remotion, stop-slop, design-taste)
.\scripts\setup-skills.ps1

# 3. Configure GLM 5.2 (copy example, add your z.ai key)
copy .claude\settings.json.example .claude\settings.json
# Edit .claude\settings.json → restart Claude Code → /model → GLM 5.2

# 4. Scaffold a new video project
.\scripts\new-project.ps1 -Name "acme-intro" -Type remotion-explainer
cd projects\acme-intro
npm install
npm run dev              # preview in browser
# After composition: set qa.frames in project.json, then render and inspect QA PNGs
npm run qa:layout
npm run qa:layout -- -MarkReviewed
npm run render:whatsapp  # timestamped 1080p + WhatsApp MP4
```

## Choose your path

| Goal | Path | Tool | Setup |
|------|------|------|-------|
| Fastest first video (this week) | **A** | OpenMontage | Single prompt, local pipeline |
| Branded, repeatable series | **B** | Remotion Superpowers | This repo's `templates/remotion-explainer` |
| Optional cinematic AI motion | **B add-on** | Higgsfield | Start-image video augmentation with credit calibration and visual QA |
| HTML-based motion (no React) | **B-alt** | Hyperframes (HeyGen OSS) | Agent writes HTML → MP4 |
| App guides from screen recordings | **C** | video-use | Needs ffmpeg + ElevenLabs key |

Full workflow paths are documented in [CLAUDE.md](CLAUDE.md) and [templates/README.md](templates/README.md).
For Higgsfield capabilities, safe credit use, and the required generated-asset review gate, read [HIGGSFIELD.md](HIGGSFIELD.md).

## Folder layout

```
Content_Creation/
├── README.md                 ← you are here
├── CLAUDE.md                 ← agent instructions (read by Claude Code)
├── skills-lock.json          ← pinned skill versions
├── .agents/skills/           ← installed skills (remotion-production, stop-slop, …)
├── .claude/settings.json.example
├── docs/                     ← local notes, drafts (gitignored)
├── templates/                ← cloneable project scaffolds
│   └── remotion-explainer/   ← generic Remotion explainer template
├── projects/                 ← local project folders (gitignored — create per engagement)
└── scripts/                  ← workspace-level automation
    ├── setup-skills.ps1
    └── new-project.ps1
```

## Conventions

1. **Script approval first** — write narration + scene plan; get stakeholder sign-off before rendering.
2. **Audio drives timing** — generate per-scene voiceover, measure durations, then set composition length.
3. **Timestamped outputs** — never `final.mp4`; use `Title_YYYYMMDD_HHMMSS.mp4` and matching logs.
4. **WhatsApp companion** — always produce a ≤16 MB 720p version for mobile forwarding.
5. **Multi-agent handover** — use `HANDOVER.md` + plan-file todo tracking when splitting work across agents.
6. **stop-slop on narration** — run the stop-slop skill on every script before TTS.
7. **Company projects stay local** — everything under `projects/<name>/` is gitignored; only templates ship in the repo.
8. **Visual QA is a gate** — configure `qa.frames`, inspect `npm run qa:layout` outputs, and mark the review before a timestamped deliverable render.
9. **Generated video is never trusted blindly** — follow [HIGGSFIELD.md](HIGGSFIELD.md): calibrate one clip, sample and scrub it, and exclude invented text or unstable visuals.

## Prerequisites

| Tool | Purpose | Install |
|------|---------|---------|
| Node.js 20+ | Remotion | nodejs.org |
| ffmpeg | Audio probe, WhatsApp compress | `winget install ffmpeg` |
| Python 3.11+ | edge-tts voiceover | python.org |
| edge-tts | Free neural TTS (incl. en-IN) | `pip install edge-tts` |

## Production playbook

Conventions and production patterns are in [CLAUDE.md](CLAUDE.md).

## Skills in this workspace

| Skill | Use when |
|-------|----------|
| `remotion-production` | Building / rendering Remotion videos |
| `setup-guide` | First-time Remotion Superpowers install |
| `stop-slop` | Polishing narration scripts |
| `design-taste-frontend` | Visual quality for on-screen text and layouts |

Install or refresh: `.\scripts\setup-skills.ps1`
