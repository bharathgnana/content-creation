# HANDOVER — {{PROJECT_TITLE}}

You are taking over a partially completed Remotion video production. Read this entire file, then complete the remaining work. Do not re-do completed steps.

## Goal

{{GOAL_DESCRIPTION}}

Full brief: `brief.md`
Plan file: `plans/{{PLAN_FILENAME}}`

## Progress tracking (REQUIRED)

Update todo `status:` fields in the plan file YAML frontmatter as you work (`pending` → `in_progress` → `completed`). Do not change other plan content.

## Current state

### DONE — do not redo
<!-- List completed steps with exact file paths and measured values -->
- [ ] Example: Voiceover in `public/audio/scene*.mp3`, total XX.X s, see `durations.json`

### IN PROGRESS
<!-- What the previous agent was doing -->

### REMAINING
<!-- Ordered list of what's left -->

## Video-generation state

- Manifest: `video-jobs.json`
- Last `npm run video:plan`: `[timestamp / not run]`
- Exact-content routes verified as Remotion/static: `[yes/no]`
- Provider enable state (WanGP/Higgsfield): `[true/false]` / `[true/false]`
- Cloud-denied jobs and deterministic routes: `[none or IDs + routes]`
- WanGP URL: `http://127.0.0.1:8765`
- WanGP worker ready and certified: `[yes/no/not checked]`
- Worker image/profile/digest: `[image tag + profile name + digest]`
- Worker memory/certification/smoke-test evidence: `[available memory + certificate path + smoke job ID + probed media values + visual result]`
- Interrupted/failed WanGP jobs and retry revision keys: `[none or job IDs + disposition]`
- Planned Higgsfield jobs and current estimate: `[none or IDs + estimate]`
- Execution-time Higgsfield cost estimates: `[none or IDs + recorded estimates]`
- 70% operator balance comparison: `[not applicable or balance + calculation]`
- Paid generation approved for a specific run: `[no, or approver + time + scope]`
- Generated assets approved/rejected: `[IDs, output paths, QA result]`

Do not interpret a prior run's paid approval as current authority. If the local worker is unavailable, retain the static/Remotion treatment. If a local job fails, stop and diagnose it. Do not hand either case to a paid provider automatically.

## Environment constraints

<!-- Which tools/APIs are available vs not -->
- TTS: edge-tts (`python scripts/generate_voiceover.py`)
- No remotion-media / Suno / ElevenLabs MCP unless configured
- ffmpeg and ffprobe on PATH
- If the host lacks ffmpeg, use `scripts/qa-generated-video.ps1 -DockerImage <certified-worker-image>`
- WanGP is usable only when `/readyz` reports ready and certified; NVIDIA detection alone is not sufficient
- DGX Spark requires the available-memory gate, certified worker, and successful smoke test in `WANGP.md`
- Higgsfield is paid and blocked unless a person approves the reviewed routes and costs for that run

## Output naming (mandatory)

All outputs timestamped via `scripts/render.ps1`:
```
out/{{OUTPUT_PREFIX}}_YYYYMMDD_HHMMSS.mp4
out/{{OUTPUT_PREFIX}}_WhatsApp_YYYYMMDD_HHMMSS.mp4
out/render_YYYYMMDD_HHMMSS.log
```

- Intended audio: `[voice/music/silent]`
- `renderMuted`: `[true for silent / false for intended audio]`
- Expected duration, frame count, dimensions, and fps: `[values from project.json/composition]`
- Final `ffprobe` result: `[duration + streams + frame count + dimensions + fps]`

## Acceptance checklist

- [ ] Narration synced scene-by-scene; no overlapping voiceovers
- [ ] Music present but unobtrusive
- [ ] All scenes have backdrops (or graceful gradient fallback)
- [ ] Text legible; no overflow
- [ ] Logo watermark + closing lockup (if applicable)
- [ ] Exact UI, text, logos, diagrams, code, and branded geometry remain deterministic Remotion/static layers
- [ ] `npm run video:plan` routes recorded; no local failure silently became a paid request
- [ ] Every job's `cloudPolicy` and provider enable state were respected
- [ ] Every generated clip scrubbed and its start/middle/end plus intervening motion approved
- [ ] Paid jobs, if any, have explicit approval, manual 70% balance review, execution-time cost estimate, and job IDs recorded without private result URLs
- [ ] WhatsApp version ≤16 MB
- [ ] Final metadata matches duration, frame count, dimensions, fps, and intended audio-stream state
- [ ] Plan file todos all `completed`
