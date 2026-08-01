# Content Creation Workspace

Team workspace for producing professional marketing videos, explainers, and app guides using **Claude Code / Cursor + GLM 5.2**, deterministic Remotion, local-first WanGP motion, and explicitly approved Higgsfield motion for complex shots.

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
npm run video:plan       # dry-run routes in video-jobs.json; spends nothing
npm run video:generate -- --job scene-01-background  # run a selected local job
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
| Simple generated motion on supported NVIDIA hardware | **B local add-on** | WanGP | Certified local worker; no per-clip API spend |
| Complex cinematic AI motion | **B paid add-on** | Higgsfield | Explicit approval, credit calibration, and visual QA required |
| HTML-based motion (no React) | **B-alt** | Hyperframes (HeyGen OSS) | Agent writes HTML → MP4 |
| App guides from screen recordings | **C** | video-use | Needs ffmpeg + ElevenLabs key |

Full workflow paths are documented in [CLAUDE.md](CLAUDE.md) and [templates/README.md](templates/README.md).
For local-worker requirements, read [WANGP.md](WANGP.md). For paid capabilities, safe credit use, and the required generated-asset review gate, read [HIGGSFIELD.md](HIGGSFIELD.md).

## Hybrid video-generation policy

The default `hybrid-local-first-v1` policy routes each entry in `video-jobs.json` before generation:

1. Exact product UI, readable text, logos, source cards, diagrams, and branded geometry stay in deterministic Remotion layers or approved static assets.
2. A non-exact shot with `complexityScore` below `8` routes to enabled, certified local WanGP at `http://127.0.0.1:8765`.
3. A non-exact shot scoring `8` or above may route to enabled Higgsfield only when its per-job `cloudPolicy` is `allowed`. With `cloudPolicy: denied`, an automatic complex route uses the configured deterministic fallback; an explicit Higgsfield request is rejected.
4. No paid request is created unless a person reviews the plan and runs `npm run video:generate -- --approve-paid`. Paid execution estimates cost before create and records the returned estimate. The 70% balance fraction remains an operator-reviewed policy because provider balance schemas can vary.
5. If a provider is disabled, an automatic route uses the configured deterministic fallback while an explicit request for that provider errors. If WanGP is unavailable, the default route is `static`. A generation error stops for diagnosis. None of these conditions silently falls through to a paid provider.

`npm run video:plan` is always the first command. Check the selected route, `cloudPolicy`, output path, provider enable state, local readiness, and any paid intent before generation. NVIDIA detection alone is not readiness: a DGX Spark, including the current Spark environment, must pass the certified-worker checks, memory-headroom gate, and smoke test described in [WANGP.md](WANGP.md).

## Folder layout

```
Content_Creation/
├── README.md                 ← you are here
├── CLAUDE.md                 ← agent instructions (read by Claude Code)
├── WANGP.md                  ← certified local-worker setup and operations
├── HIGGSFIELD.md             ← explicit paid-generation workflow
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
9. **Generated video is never trusted blindly** — plan the route first, sample and scrub every generated clip, and exclude invented text or unstable visuals. Follow [WANGP.md](WANGP.md) or [HIGGSFIELD.md](HIGGSFIELD.md) for the selected provider.
10. **Paid fallback is never implicit** — local unavailability resolves to a static/Remotion treatment; only `--approve-paid` authorizes planned Higgsfield work for that run.
11. **Verify the finished container:** Set `expectedDurationSeconds`, use `renderMuted: true` for silent work, and require `ffprobe` to confirm duration, frame count, dimensions, fps, and audio-stream intent.

## Prerequisites

| Tool | Purpose | Install |
|------|---------|---------|
| Node.js 20+ | Remotion | nodejs.org |
| ffmpeg | Audio probe, WhatsApp compress | `winget install ffmpeg` |
| Python 3.11+ | edge-tts voiceover | python.org |
| edge-tts | Free neural TTS (incl. en-IN) | `pip install edge-tts` |
| Certified WanGP worker (optional) | Local simple-shot generation on supported NVIDIA machines | See [WANGP.md](WANGP.md) |
| Higgsfield CLI/account (optional) | Explicitly approved complex-shot generation | See [HIGGSFIELD.md](HIGGSFIELD.md) |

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
