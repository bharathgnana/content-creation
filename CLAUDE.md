# Content Creation — Agent Instructions

You are working in a team video-production workspace. Read this file and the relevant project `project.json` before starting any video task.

## Default model

Use **GLM 5.2** via z.ai (configured in `.claude/settings.json`). Reserve Opus only for complex multi-repo work. Do not send sensitive proprietary content through z.ai if compliance requires on-prem inference.

## Workflow (Path B — Remotion, most common in this repo)

1. **Brief** — Read `projects/<name>/brief.md` or create one from `templates/remotion-explainer/BRIEF.template.md`.
2. **Script** — Draft per-scene narration. Run **stop-slop** skill on the script. Get user approval before TTS.
3. **Plan** — Create a plan file with scene timings, visual direction, and todos. Update todo statuses as you work.
4. **Audio first** — Generate voiceover per scene (`scripts/generate_voiceover.py`). Hardcode durations in `src/timing.ts`.
5. **Assets** — Backdrops in `public/images/`, logo in `public/logos/`, music in `public/audio/`. For optional Higgsfield motion, read [HIGGSFIELD.md](HIGGSFIELD.md), estimate credits, calibrate one clip, and reject unintended generated text or logos before integration.
6. **Compose** — Build Remotion scenes. Audio drives all timing. Use `<Audio>` from Remotion, never HTML audio. Put all product copy, labels, diagrams, and lockups in deterministic Remotion layers, not inside generated footage.
7. **Visual QA** — Set at least three entry/middle/late `qa.frames` in `project.json`. Run `npm run qa:layout`, inspect every PNG plus generated-asset samples, then run `npm run qa:layout -- -MarkReviewed`. Re-run after source or asset changes.
8. **Render** — `npm run render` or `npm run render:whatsapp`. The render gate checks that visual QA is current; `-SkipVisualQA` is for local development only, never a handover.
9. **Handover** — If splitting across agents, write `HANDOVER.md` with exact state, constraints, and remaining todos.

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
- Use generated footage with unintended text, word fragments, logos, watermarks, product UI, or geometry drift; exclude or regenerate it instead
- Render a deliverable after a layout or asset change without refreshing visual QA

## Agent sync

Claude Code, Codex, Gemini CLI, Cursor, and VS Code Copilot share one skill library. Keep this section identical in every instruction file.

The library is `C:\Users\Bharath\globalskills`, private repo `bharathgnana/globalskills`.

- Personal skills are stored in `globalskills/shared`.
- Project skills are stored in `globalskills/projects/<project>/`. This repository's `.claude/skills`, `.codex/skills`, `.cursor/skills`, and `.agents/skills` directories point at that tree.

When this guidance changes, update all of these files together:

- `CLAUDE.md` (Claude Code)
- `AGENTS.md` (Codex)
- `GEMINI.md` (Gemini CLI)
- `.github/copilot-instructions.md` (VS Code Copilot)

Save skills only under `globalskills`.
