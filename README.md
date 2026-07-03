# Content Creation Workspace

Team workspace for producing professional marketing videos, explainers, and app guides using **Claude Code / Cursor + GLM 5.2** and open-source video skills — no paid video SaaS required.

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
npm run render:whatsapp  # timestamped 1080p + WhatsApp MP4
```

## Choose your path

| Goal | Path | Tool | Setup |
|------|------|------|-------|
| Fastest first video (this week) | **A** | OpenMontage | Single prompt, local pipeline |
| Branded, repeatable series | **B** | Remotion Superpowers | This repo's `templates/remotion-explainer` |
| HTML-based motion (no React) | **B-alt** | Hyperframes (HeyGen OSS) | Agent writes HTML → MP4 |
| App guides from screen recordings | **C** | video-use | Needs ffmpeg + ElevenLabs key |

Full decision guide: [docs/workflow-guide.md](docs/workflow-guide.md)

## Folder layout

```
Content_Creation/
├── README.md                 ← you are here
├── CLAUDE.md                 ← agent instructions (read by Claude Code)
├── skills-lock.json          ← pinned skill versions
├── .agents/skills/           ← installed skills (remotion-production, stop-slop, …)
├── .claude/settings.json.example
├── docs/                     ← setup, workflows, production learnings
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

## Prerequisites

| Tool | Purpose | Install |
|------|---------|---------|
| Node.js 20+ | Remotion | nodejs.org |
| ffmpeg | Audio probe, WhatsApp compress | `winget install ffmpeg` |
| Python 3.11+ | edge-tts voiceover | python.org |
| edge-tts | Free neural TTS (incl. en-IN) | `pip install edge-tts` |

## Production playbook

See [docs/learnings-remotion-production.md](docs/learnings-remotion-production.md) for the full playbook (audio-first timing, color arcs, logo blending, WhatsApp compression, multi-agent handover).

## Skills in this workspace

| Skill | Use when |
|-------|----------|
| `remotion-production` | Building / rendering Remotion videos |
| `setup-guide` | First-time Remotion Superpowers install |
| `stop-slop` | Polishing narration scripts |
| `design-taste-frontend` | Visual quality for on-screen text and layouts |

Install or refresh: `.\scripts\setup-skills.ps1`
