# Learnings from Remotion Explainer Production

Playbook distilled from a real 3-minute tagline explainer for a non-technical government audience. Reuse these patterns in every Remotion project.

## What a typical project looks like

- **Audience:** Non-technical stakeholders (government, enterprise buyers)
- **Goal:** Explain a tagline or map N principles to N product pillars
- **Format:** 5–7 scenes, ~3 minutes (~340 words narration)
- **Deliverables:** 1080p master + ≤16 MB WhatsApp version

## Key learnings

### 1. Script approval before anything else

Write the full per-scene narration first. Get stakeholder approval. Only then generate TTS, visuals, and code. Changing narration after composition is expensive.

Run **stop-slop** on every script draft — non-technical audiences notice AI-written phrasing instantly.

### 2. Audio drives timing

Generate voiceover **per scene** (not one long file). Measure each duration with ffprobe. Hardcode into `src/timing.ts`:

```typescript
export const SCENE_AUDIO_SECONDS = [14.088, 32.664, ...];
```

Composition length = sum of (audio frames + padding per scene). Never guess durations.

### 3. Free TTS that works

No ElevenLabs/Suno MCP required. **edge-tts** with `en-IN-PrabhatNeural` produces professional Indian-English narration:

```powershell
pip install edge-tts
python scripts/generate_voiceover.py
```

On Windows, call via `python -m edge_tts` if the CLI is not on PATH.

### 4. Color arc across scenes

For brand videos, plan an accent-color transition across scenes (not just static brand colors):

| Scene phase | Accent | Meaning |
|-------------|--------|---------|
| Opening | Brand warm tone | Heritage / context |
| Middle | Gradual blend | Transition |
| Closing | Brand primary | Logo lockup |

Define in `SCENE_ACCENTS[]` in `timing.ts`. Apply to chapter numbers, eyebrows, rules, lower-thirds.

### 5. Logo handling on dark backgrounds

Logo PNG with black background — use CSS:

```tsx
<Img src={staticFile("logos/logo-white.png")} style={{ mixBlendMode: "screen" }} />
```

Two placements: small watermark (middle scenes) + large spring-in lockup (closing scene).

### 6. Timestamped outputs

Never `final.mp4`. Pattern:

```
<OutputPrefix>_YYYYMMDD_HHMMSS.mp4
<OutputPrefix>_WhatsApp_YYYYMMDD_HHMMSS.mp4
render_YYYYMMDD_HHMMSS.log
```

Implemented in `scripts/render.ps1` reading from `project.json`.

### 7. WhatsApp companion is mandatory

Original 1080p is often ~90 MB (rejected by WhatsApp). Compress to 720p:

```
ffmpeg -i master.mp4 -vf scale=1280:720 -b:v 550k -c:a aac -b:a 96k whatsapp.mp4
```

Target ≤16 MB. Also provide a **WhatsApp text summary** (plain text, `*bold*` for emphasis).

### 8. Multi-agent handover works

Split: one agent generates backdrops + monitors plan; another builds composition + renders.

Requirements for success:
- `HANDOVER.md` with exact state (file paths, durations, what's done, what's not)
- Plan file with YAML todo frontmatter
- Explicit "do not redo" list
- Environment constraints (which MCP tools exist)

### 9. Image manifest must be rebuilt

If backdrops arrive after composition code is written, re-run:

```powershell
python scripts/build_image_manifest.py
```

Then re-render. Scenes without images fall back to gradient (acceptable for dev, not for final).

### 10. Narrative structure for non-technical audiences

What works:
- Open with a universal truth
- Explain company name / tagline visually
- Map each principle to one modern pillar with a proof point
- Close with vision statement + contact line

What to avoid:
- Technical jargon without a plain-language anchor
- More than 4–5 pillars (cognitive overload)
- Static slides — use Ken Burns on backdrops, staggered text entrances

## File checklist for a new project

- [ ] `brief.md` — audience, goal, tone, duration
- [ ] `project.json` — title, compositionId, outputPrefix, voice
- [ ] Per-scene script (approved)
- [ ] `public/audio/scene*.mp3` + `durations.json`
- [ ] `public/images/scene*.png` (one per scene)
- [ ] `public/logos/` (brand logo)
- [ ] `src/timing.ts` (hardcoded durations + color arc)
- [ ] `src/scenes/Scene*.tsx` (one per scene)
- [ ] `npm run render:whatsapp` → timestamped deliverables
