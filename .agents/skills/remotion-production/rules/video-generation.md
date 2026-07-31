# Video Generation — AI Video Clips & Workflow

## Overview

Plan custom motion assets through the repository's `hybrid-local-first-v1` router. Deterministic Remotion remains authoritative, a certified WanGP worker handles simple non-exact shots on supported NVIDIA machines, and Higgsfield is reserved for explicitly approved complex paid work.

## Provider Decision Matrix

| Need | Route | Rule | Why |
|---|---|---|---|
| Readable text, product UI, logo, source card, diagram, code, or exact branded geometry | Remotion or approved static asset | Set `exactContent: true` | Video models are not authoritative for exact content |
| Ambient background, one subject/object, restrained text-to-video motion | WanGP | Enabled; `exactContent: false`; score `0`–`7`; memory/ready/certified worker | Local-first and suitable for simpler sections |
| Multi-person interaction, hand/object contact, identity continuity, compound camera, choreography, lip sync, transformation, or difficult physics | Higgsfield | Enabled; score `8+`; `cloudPolicy: allowed`; reviewed cost; `--approve-paid` | Complex paid route with cloud and spend gates |
| Automatic route to disabled provider or cloud-denied Higgsfield | Static/Remotion | Configured deterministic fallback | Local/cloud policy stays authoritative |
| WanGP unavailable | Static/Remotion | `onLocalUnavailable: static` | Never creates a paid request silently |
| WanGP accepted job fails | Stop and diagnose | Deliberately fix/retry or choose static | Never creates a paid request silently |
| Real footage | Approved stock or supplied footage | Track license/source | Prefer reality when generation adds no value |

## Route planning and authorization

Describe shots in `video-jobs.json`, then plan before generating:

```powershell
npm run video:plan
npm run video:generate
# Only after a person approves the displayed Higgsfield routes and current costs:
npm run video:generate -- --approve-paid
```

Use `provider: auto` unless a reviewed production need justifies an explicit route. Set every job's `cloudPolicy` to `allowed` or `denied`: denied auto-complex work uses the deterministic fallback, while an explicit Higgsfield request errors. Automatic routes also fall back when their provider's `enabled` flag is false; explicit requests for disabled providers error. An explicit provider never overrides `exactContent: true`.

`--approve-paid` is valid only for that run; never persist it in `package.json`. Approved Higgsfield execution invokes cost before create and records the estimate, but the operator must compare it to the current balance because the configured 70% limit is policy rather than a universal balance-schema parser. NVIDIA detection does not make WanGP eligible: `/readyz` must report a ready, certified worker with sufficient available memory. DGX Spark requires its memory gate, certified profile, and successful smoke test.

Example manifest job:

```json
{
  "id": "scene-03-background",
  "enabled": true,
  "provider": "auto",
  "cloudPolicy": "denied",
  "exactContent": false,
  "complexityScore": 3,
  "prompt": "Slow controlled push through an abstract data network, clear negative space",
  "negativePrompt": "No text, letters, numbers, logos, watermark, UI, or geometry drift",
  "durationSeconds": 5,
  "resolution": "720p",
  "aspectRatio": "16:9",
  "output": "public/footage/scene-03-background.mp4"
}
```

## Text-to-Video Prompt Engineering

### Prompt Structure

```
[Camera Motion] + [Subject/Action] + [Setting] + [Lighting/Mood] + [Speed]
```

**Example:** "Slow dolly zoom into a modern coffee shop interior, barista pouring latte art, warm morning light through large windows, cinematic"

### Camera Motion Keywords

| Motion | Keywords | Best For |
|---|---|---|
| Static | "static shot", "locked camera", "tripod" | Product shots, interviews |
| Pan | "slow pan left to right", "panoramic pan" | Landscapes, reveals |
| Zoom | "dolly zoom in", "slow zoom out", "push in" | Drama, focus |
| Crane/Aerial | "overhead crane shot", "bird's eye view", "aerial" | Establishing shots |
| Tracking | "tracking shot following", "side tracking" | Movement, action |
| Handheld | "handheld camera", "slight shake" | Documentary, realism |

### Speed Keywords

- **Slow motion**: "slow motion", "120fps slow-mo", "graceful slow movement"
- **Normal**: (default, no keyword needed)
- **Time-lapse**: "time-lapse", "hyperlapse", "sped up"
- **Smooth**: "smooth motion", "fluid camera movement"

### Lighting Keywords

- **Golden hour**: "golden hour", "warm sunset light", "magic hour"
- **Neon/Night**: "neon city lights", "nighttime", "moody dark"
- **Studio**: "studio lighting", "clean bright", "product photography"
- **Natural**: "natural daylight", "overcast soft light"

## Image-to-Video Pipeline

The certified WanGP worker contract is text-to-video only in v0.1. A WanGP-routed job with `startImage` is rejected instead of silently ignoring the image. Use this controlled I2V workflow only after planning the shot as explicitly approved Higgsfield work:

The most controlled workflow for optional generated motion:

1. **Create and approve a text-free still** in `public/images/`.
2. **Classify exact content and complexity** in `video-jobs.json`.
3. **Plan the route** with `npm run video:plan` and verify it is Higgsfield, not WanGP.
4. **Review cost and authorize the paid run**, keeping the motion prompt focused on movement.
5. **Scrub and approve the entire clip** before importing it into Remotion.

```json
{
  "provider": "higgsfield",
  "cloudPolicy": "allowed",
  "complexityScore": 8,
  "startImage": "public/images/scene-03.png",
  "prompt": "Gentle zoom in; clouds move slowly; subtle parallax",
  "negativePrompt": "No text, logos, new objects, morphing, or camera shake"
}
```

### I2V Motion Prompts

Keep motion prompts simple — describe only what should move:
- "gentle zoom in with subtle parallax"
- "clouds moving slowly across the sky"
- "camera slowly panning right"
- "water rippling, leaves swaying in wind"
- "person turning to face camera, smiling"

## Duration & Frame Count Guidance

| Duration | Frames (24fps) | Frames (30fps) | Use Case |
|---|---|---|---|
| 3 seconds | 72 | 90 | Transition shots, B-roll |
| 5 seconds | 120 | 150 | Standard scene clip |
| 8 seconds | 192 | 240 | Extended establishing shot |
| 10 seconds | 240 | 300 | Maximum for most AI models |

**Sweet spot: 3-5 seconds.** AI video quality degrades with longer durations. Sequence multiple short clips rather than generating one long one.

Model frame counts and valid resolutions vary by the worker's certified profile. Use seconds/resolution in the manifest and let the worker map them to a supported model configuration; do not assume a frame-count formula across WanGP models.

## Remotion Integration

### Full-Scene Background Clip

```tsx
import { OffthreadVideo, staticFile } from "remotion";

<OffthreadVideo
  src={staticFile("footage/ai-city-aerial.mp4")}
  style={{ width: "100%", height: "100%", objectFit: "cover" }}
/>
```

### Trimmed Clip in a Sequence

```tsx
<Sequence from={5 * fps} durationInFrames={3 * fps}>
  <OffthreadVideo
    src={staticFile("footage/ai-clip.mp4")}
    startFrom={0}
    endAt={3 * fps}
    style={{ width: "100%", height: "100%", objectFit: "cover" }}
  />
</Sequence>
```

### Sequencing Multiple AI Clips

```tsx
const clips = [
  { src: "footage/scene1-aerial.mp4", duration: 4 },
  { src: "footage/scene2-closeup.mp4", duration: 3 },
  { src: "footage/scene3-wide.mp4", duration: 5 },
];

let offset = 0;
<>
  {clips.map((clip, i) => {
    const from = offset;
    offset += clip.duration * fps;
    return (
      <Sequence key={i} from={from} durationInFrames={clip.duration * fps}>
        <OffthreadVideo
          src={staticFile(clip.src)}
          style={{ width: "100%", height: "100%", objectFit: "cover" }}
        />
      </Sequence>
    );
  })}
</>
```

### AI Clip with Text Overlay

```tsx
<AbsoluteFill>
  <OffthreadVideo
    src={staticFile("footage/ai-background.mp4")}
    style={{ width: "100%", height: "100%", objectFit: "cover" }}
  />
  <AbsoluteFill style={{
    background: "linear-gradient(transparent 50%, rgba(0,0,0,0.7))",
  }}>
    <div style={{
      position: "absolute",
      bottom: 80,
      left: 60,
      color: "white",
      fontSize: 64,
      fontWeight: "bold",
    }}>
      Scene Title
    </div>
  </AbsoluteFill>
</AbsoluteFill>
```

## Best Practices

1. **Keep exact content deterministic** — text, UI, logos, diagrams, code, and branded geometry belong in Remotion/static assets.
2. **Start with 3–5 second clips** — the sweet spot for AI video quality.
3. **Use image-to-video for more control when justified** — in v0.1 this is the explicitly approved Higgsfield route, not local WanGP.
4. **Be specific about camera motion** — "slow dolly zoom" beats "moving camera".
5. **Sequence short clips** — three 4-second clips are safer than one 12-second clip.
6. **Use `OffthreadVideo`** — prefer it over `<Video>` for rendering performance.
7. **Write outputs only under `public/footage/`** — the router rejects escaped output paths.
8. **Never silently spend** — local unavailability, provider disablement, and cloud denial resolve according to deterministic policy; generation errors stop; Higgsfield requires cloud allowance, cost recording, manual balance review, and per-run approval.
9. **Inspect all motion** — approve start/middle/end samples and scrub between them before integration.
10. **Add subtle post-processing** — a slight zoom or color grade in Remotion can unify approved footage.
