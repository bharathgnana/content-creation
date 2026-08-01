# Content Creation — Agent Instructions

You are working in a team video-production workspace. Read this file and the relevant project `project.json` before starting any video task.

## Default model

Use **GLM 5.2** via z.ai (configured in `.claude/settings.json`). Reserve Opus only for complex multi-repo work. Do not send sensitive proprietary content through z.ai if compliance requires on-prem inference.

## Workflow (Path B — Remotion, most common in this repo)

1. **Brief** — Read `projects/<name>/brief.md` or create one from `templates/remotion-explainer/BRIEF.template.md`.
2. **Script** — Draft per-scene narration. Run **stop-slop** skill on the script. Get user approval before TTS.
3. **Plan** — Create a plan file with scene timings, visual direction, and todos. Update todo statuses as you work.
4. **Audio first** — Generate voiceover per scene (`scripts/generate_voiceover.py`). Hardcode durations in `src/timing.ts`.
5. **Assets** — Backdrops in `public/images/`, generated clips in `public/footage/`, logo in `public/logos/`, and music in `public/audio/`. Describe optional motion in `video-jobs.json`, then run `npm run video:plan`. Simple non-exact shots may use a certified local WanGP worker; complex paid shots require explicit Higgsfield approval. Reject unintended generated text or logos before integration.
6. **Compose** — Build Remotion scenes. Audio drives all timing. Use `<Audio>` from Remotion, never HTML audio. Put all product copy, labels, diagrams, and lockups in deterministic Remotion layers, not inside generated footage.
7. **Visual QA** — Set at least three entry/middle/late `qa.frames` in `project.json`. Run `npm run qa:layout`, inspect every PNG plus the start, middle, end, and intervening motion of each generated asset, then run `npm run qa:layout -- -MarkReviewed`. Re-run after source or asset changes.
8. **Render** — `npm run render` or `npm run render:whatsapp`. The render gate checks that visual QA is current; `-SkipVisualQA` is for local development only, never a handover.
9. **Handover** — If splitting across agents, write `HANDOVER.md` with exact state, constraints, and remaining todos.

## Generated-video routing (mandatory)

The default policy is `hybrid-local-first-v1`. Apply it to every job in `video-jobs.json`:

- Mark shots containing exact UI, readable copy, logos, source cards, diagrams, code, or branded geometry with `exactContent: true`. Route them to `remotion` or `static`; never ask a video model to reproduce exact content.
- For non-exact shots, use `provider: auto` and assign an integer `complexityScore`. Scores `0`–`7` route to WanGP; scores `8` and above route to Higgsfield under the template's threshold.
- Set `cloudPolicy` on every job. `allowed` permits an otherwise eligible Higgsfield route; `denied` forces an automatic complex route to the configured deterministic fallback and makes an explicit Higgsfield request invalid.
- Respect `videoGeneration.wangp.enabled` and `videoGeneration.higgsfield.enabled`. An automatic route to a disabled provider uses the configured deterministic fallback; an explicit request for a disabled provider is invalid.
- WanGP is eligible only when `GET /readyz` reports a ready, certified worker. GPU vendor detection is insufficient. A DGX Spark must pass the worker certification, available-memory gate, and smoke test in [WANGP.md](WANGP.md).
- Run `npm run video:plan` and record the chosen route before generation. `npm run video:generate` does not authorize paid jobs.
- A reviewed paid plan may be run with `npm run video:generate -- --approve-paid`. This flag is per run; never add it to the package script or assume approval from a previous run. The adapter runs a Higgsfield cost command before create and records the estimate. Manually compare the estimate with the current balance: `maxBalanceFraction: 0.70` is an operator-reviewed policy, not an automatic balance-schema parser.
- If the local worker is unavailable, use the configured `static`/Remotion treatment. If an accepted job fails, stop and diagnose it or deliberately choose the static treatment. Never retry either condition on Higgsfield or another paid provider automatically.

Provider choice does not waive generated-asset QA. Follow [WANGP.md](WANGP.md) for local operations and [HIGGSFIELD.md](HIGGSFIELD.md) for cost estimation and paid authorization.

## Remotion timing and media checks

- Mount a component that calls `useCurrentFrame()` inside its `<Sequence>`. A component that calls the hook before returning a `<Sequence>` reads composition frames, which shifts fades and can create black gaps.
- Give generated footage a finite `durationInFrames`. Use reviewed first and last stills for bookends, then overlap the still and video opacity ramps for crossfades.
- Set `project.json` `renderMuted: true` for a silent deliverable. Remotion can add an empty AAC track when a media component appears in the composition; AAC padding changed a 300-frame, 30 fps test from a 10.000-second picture to a 10.048-second MP4 container.
- Set `expectedDurationSeconds` for fixed-length deliverables. The render script probes duration, dimensions, frame rate, frame count, and audio-stream intent before it reports success.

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
  "voiceRate": "-4%",
  "renderMuted": false,
  "expectedDurationSeconds": null,
  "durationToleranceSeconds": 0.05,
  "videoGeneration": {
    "policyVersion": "hybrid-local-first-v1",
    "complexityThreshold": 8,
    "onLocalUnavailable": "static",
    "wangp": {
      "enabled": true,
      "url": "http://127.0.0.1:8765",
      "maxConcurrency": 1
    },
    "higgsfield": {
      "enabled": true,
      "explicitPaidApproval": true,
      "maxBalanceFraction": 0.70
    }
  }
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
- Planned video routes, WanGP certification/readiness, and whether paid generation was explicitly approved
- Remaining todos with acceptance checklist

## Do not

- Commit `node_modules/`, `out/*.mp4`, or `out/*.log`
- Commit `.claude/settings.json` (contains API keys)
- Regenerate voiceover unless the script changed
- Use remotion-media MCP unless it is configured in the workspace
- Use generated footage with unintended text, word fragments, logos, watermarks, product UI, or geometry drift; exclude or regenerate it instead
- Put `--approve-paid` in an npm script, treat old approval as current approval, or convert a local failure into a paid request
- Render a deliverable after a layout or asset change without refreshing visual QA
