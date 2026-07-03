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

## Environment constraints

<!-- Which tools/APIs are available vs not -->
- TTS: edge-tts (`python scripts/generate_voiceover.py`)
- No remotion-media / Suno / ElevenLabs MCP unless configured
- ffmpeg and ffprobe on PATH

## Output naming (mandatory)

All outputs timestamped via `scripts/render.ps1`:
```
out/{{OUTPUT_PREFIX}}_YYYYMMDD_HHMMSS.mp4
out/{{OUTPUT_PREFIX}}_WhatsApp_YYYYMMDD_HHMMSS.mp4
out/render_YYYYMMDD_HHMMSS.log
```

## Acceptance checklist

- [ ] Narration synced scene-by-scene; no overlapping voiceovers
- [ ] Music present but unobtrusive
- [ ] All scenes have backdrops (or graceful gradient fallback)
- [ ] Text legible; no overflow
- [ ] Logo watermark + closing lockup (if applicable)
- [ ] WhatsApp version ≤16 MB
- [ ] Plan file todos all `completed`
