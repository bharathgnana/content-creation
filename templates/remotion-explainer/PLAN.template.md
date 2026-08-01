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
  - id: video_plan
    content: Classify exact content, score optional motion jobs, and review npm run video:plan routes
    status: pending
  - id: video_assets
    content: Generate approved local/paid assets, record job metadata, and complete generated-asset QA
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
- Expected duration: `[seconds or driven by approved audio]`
- Intended audio: `[voice/music/silent]`; set `project.json` `renderMuted: true` for silent work
- Color arc: [accent start] in early scenes → [accent end] in closing scenes
- One backdrop per scene in `public/images/`
- Logo watermark from Scene 2; full lockup in close
- Exact UI, readable copy, logos, source cards, diagrams, code, and branded geometry are deterministic Remotion/static layers

## Video Generation Plan

Default policy: `hybrid-local-first-v1`; complexity threshold: `8`; local-unavailable treatment: `static`; WanGP/Higgsfield enabled: `true`/`true`.

| Job ID | Exact content? | Complexity | Requested provider | Cloud policy | Planned route | Output | Paid approval | Cost estimate | Provider job ID | Asset QA |
| --- | --- | ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| `[scene-id]` | `true/false` | `0` | `auto` | `allowed/denied` | `[run video:plan]` | `public/footage/[scene-id].mp4` | `not required/pending/approved by + time` | `[manual estimate + execution estimate]` | `[after submit]` | `pending/approved/rejected` |

For each generated job, also record the final prompt/negative prompt or their hash, model/profile, duration, resolution, start-image path (if any), cost estimate for paid work, and fallback used. Do not store credentials or private provider result URLs.

Routing rules:

- `exactContent: true` always stays Remotion or an approved static asset.
- Non-exact scores `0`–`7` may use WanGP only while it is enabled and its worker passes memory, readiness, and certification checks.
- Non-exact scores `8+` may use Higgsfield only while it is enabled, `cloudPolicy` is `allowed`, and cost review plus explicit per-run approval are recorded.
- `cloudPolicy: denied` or a disabled provider sends an automatic route to the configured deterministic fallback; an explicit forbidden/disabled provider request is invalid.
- Approved Higgsfield execution runs cost before create and records the returned estimate. Compare it with the current balance manually; the 70% fraction is an operator-reviewed policy because balance schemas vary.
- Local unavailability remains static/Remotion. A local generation error stops for diagnosis. Neither silently becomes a paid request.
- DGX Spark availability counts only after its available-memory gate and certified-worker smoke test pass.

## Production Steps

1. Approve script above
2. Generate voiceover → hardcode durations in `src/timing.ts`
3. Source/generate backdrops → `python scripts/build_image_manifest.py`
4. Fill `video-jobs.json`, run `npm run video:plan`, and record every route in the table above
5. Run selected local work with `npm run video:generate -- --job <job-id>`; use `npm run video:generate -- --approve-paid` only after a person approves the allowed Higgsfield routes, manual cost/balance comparison, and scope
6. Record the execution-time Higgsfield cost estimate emitted before create and verify it against the approved plan
7. Scrub generated clips and approve/reject their start, middle, end, and intervening motion
8. Build composition scene by scene
9. Keep every `useCurrentFrame()` consumer inside the `<Sequence>` whose local timing it uses; inspect both sides of each crossfade
10. Configure `qa.frames` in `project.json`, run `npm run qa:layout`, inspect the frames, then run `npm run qa:layout -- -MarkReviewed`
11. Set `expectedDurationSeconds`, run `npm run render:whatsapp`, and record the render script's `ffprobe` verification
