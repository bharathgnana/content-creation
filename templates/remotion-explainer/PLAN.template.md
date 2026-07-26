---
name: {{PROJECT_TITLE}}
overview: {{ONE_LINE_SUMMARY}}
todos:
  - id: scaffold
    content: Scaffold Remotion project from template
    status: pending
  - id: script
    content: Draft and approve per-scene narration (run stop-slop)
    status: pending
  - id: tts
    content: Generate voiceover TTS and measure durations
    status: pending
  - id: music
    content: Generate or source background music
    status: pending
  - id: images
    content: Generate or source scene backdrop images
    status: pending
  - id: higgsfield
    content: If using Higgsfield, estimate credits, inspect one calibration clip, and approve generated-asset QA frames
    status: pending
  - id: compose
    content: Build Remotion composition with synced text and transitions
    status: pending
  - id: visual_qa
    content: Configure qa.frames, inspect layout samples and generated-asset samples, then mark visual QA reviewed
    status: pending
  - id: render
    content: Render timestamped MP4 + WhatsApp version and verify
    status: pending
isProject: false
---

# {{PROJECT_TITLE}}

## Voiceover Script (for approval)

**Scene 1 — Opening (0:00–0:XX)**
"[Narration text]"

**Scene 2 — [Title] (0:XX–0:XX)**
"[Narration text]"

<!-- Add scenes as needed -->

**Scene N — Close (0:XX–0:XX)**
"[Narration text]"

## Visual Direction

- 1920×1080, 30 fps
- Color arc: [accent start] in early scenes → [accent end] in closing scenes
- One backdrop per scene in `public/images/`
- Logo watermark from Scene 2; full lockup in close

## Production Steps

1. Approve script above
2. Generate voiceover → hardcode durations in `src/timing.ts`
3. Source/generate backdrops → `python scripts/build_image_manifest.py`
4. Build composition scene by scene
5. Configure `qa.frames` in `project.json`, run `npm run qa:layout`, inspect the frames, then run `npm run qa:layout -- -MarkReviewed`
6. `npm run render:whatsapp`
