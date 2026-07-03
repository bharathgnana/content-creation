# Content Creation — Agent Instructions

You are working in a team video-production workspace. Read this file and the relevant project `project.json` before starting any video task.

## Default model

Use **GLM 5.2** via z.ai (configured in `.claude/settings.json`). Reserve Opus only for complex multi-repo work. Do not send sensitive proprietary content through z.ai if compliance requires on-prem inference.

## Workflow (Path B — Remotion, most common in this repo)

1. **Brief** — Read `projects/<name>/brief.md` or create one from `templates/remotion-explainer/BRIEF.template.md`.
2. **Script** — Draft per-scene narration. Run **stop-slop** skill on the script. Get user approval before TTS.
3. **Plan** — Create a plan file with scene timings, visual direction, and todos. Update todo statuses as you work.
4. **Audio first** — Generate voiceover per scene (`scripts/generate_voiceover.py`). Hardcode durations in `src/timing.ts`.
5. **Assets** — Backdrops in `public/images/`, logo in `public/logos/`, music in `public/audio/`.
6. **Compose** — Build Remotion scenes. Audio drives all timing. Use `<Audio>` from Remotion, never HTML audio.
7. **Render** — `npm run render` or `npm run render:whatsapp`. Outputs are timestamped automatically.
8. **Handover** — If splitting across agents, write `HANDOVER.md` with exact state, constraints, and remaining todos.

## Output naming (mandatory)

Never write `final.mp4`, `render_final.log`, or similar. All outputs use timestamps:

```
out/<ProjectTitle>_YYYYMMDD_HHMMSS.mp4
out/<ProjectTitle>_WhatsApp_YYYYMMDD_HHMMSS.mp4
out/render_YYYYMMDD_HHMMSS.log
out/compress_YYYYMMDD_HHMMSS.log
```

Use `scripts/render.ps1` — it reads names from `project.json`.

## Project config

Each project has a `project.json`:

```json
{
  "title": "Acme Intro",
  "compositionId": "AcmeIntro",
  "outputPrefix": "Acme_Intro",
  "voice": "en-IN-PrabhatNeural",
  "voiceRate": "-4%"
}
```

## Skills to invoke

| Task | Skill |
|------|-------|
| Full Remotion pipeline | `remotion-production` |
| Script polish | `stop-slop` |
| Visual / motion quality | `design-taste-frontend` |
| First-time setup | `setup-guide` |

## WhatsApp deliverable

Always produce a companion file ≤16 MB (720p, ~550k video bitrate). Warn if over 15.8 MB.

## Multi-agent handover

When handing off to another agent session, write `HANDOVER.md` with:

- Goal and audience
- Completed steps (do not redo)
- Exact file paths and audio durations
- Environment constraints (available MCP tools, API keys)
- Remaining todos with acceptance checklist

## Do not

- Commit `node_modules/`, `out/*.mp4`, or `out/*.log`
- Commit `.claude/settings.json` (contains API keys)
- Regenerate voiceover unless the script changed
- Use remotion-media MCP unless it is configured in the workspace
