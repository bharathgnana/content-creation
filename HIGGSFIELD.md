# Higgsfield Video Augmentation

Use Higgsfield for complex, controlled cinematic shots that exceed the local WanGP route. It is an explicitly paid augmentation layer, not a fallback for an unavailable local worker and not the source of truth for product UI, copy, diagrams, logos, or any exact text.

This guide was verified against Higgsfield CLI `1.1.18` on 2026-07-26. Model schemas change, so always run `higgsfield model get <job_type> --json` immediately before a paid batch. Never commit credentials, workspace IDs, result URLs that contain private identifiers, or generated client assets.

## Role in the hybrid router

The template policy uses `complexityThreshold: 8`. A `provider: auto` job with `exactContent: false`, `complexityScore` of `8` or more, and `cloudPolicy: allowed` plans as Higgsfield while `videoGeneration.higgsfield.enabled` is `true`. Use that route for shots such as multi-person interaction, difficult hand/object contact, fast or compound camera movement, identity continuity, choreography, lip sync, transformations, or demanding physics.

`cloudPolicy: denied` is a hard per-job boundary: an automatic complex route becomes the configured deterministic fallback, and an explicit `provider: higgsfield` request is rejected. Likewise, disabling Higgsfield makes automatic routes deterministic and explicit Higgsfield requests invalid.

Planning never grants spending authority:

```powershell
npm run video:plan
npm run video:generate
# After a person reviews the paid routes, current cost estimates, and balance:
npm run video:generate -- --approve-paid
```

The ordinary generation command leaves every paid route blocked. When a manifest mixes routes, select a simple local job with `npm run video:generate -- --job <job-id>` or leave paid jobs disabled until approval. `--approve-paid` authorizes only the reviewed run; do not add it to `package.json`, persist it in configuration, or infer it from an earlier approval.

Before approval, run the manual cost command below and compare it with the current workspace balance. During every approved Higgsfield execution, the adapter repeats `higgsfield generate cost ... --json` immediately before `generate create` and records that returned estimate in the result and `out/video-jobs-state.jsonl`; verify it against the approved plan afterward. The configured `maxBalanceFraction: 0.70` remains an operator-reviewed policy because Higgsfield balance and estimate schemas may vary; the router does not pause between those execution commands, guess how to parse every schema, or claim automatic balance enforcement.

If WanGP is unavailable, keep the configured static/Remotion treatment; if a local job fails, stop and diagnose it. Never convert either condition into a Higgsfield request automatically.

Regardless of score or an explicit `provider` value, exact UI, text, logos, source cards, diagrams, code, and branded geometry remain deterministic Remotion layers or approved static assets.

## Verified capabilities

| Model | Best use | Verified controls |
| --- | --- | --- |
| `gpt_image_2` | Cohesive scene stills and edits | 1:1, 4:3, 3:4, 16:9, 9:16, 3:2, 2:3; 1k, 2k, 4k; low, medium, high quality; image references |
| `seedance_2_0_mini` | Credit-efficient image-to-video calibration and short background motion | Start/end image, image/video/audio references, 480p or 720p, standard/high bitrate, optional generated audio, 16:9 through 21:9 aspect ratios |
| `seedance_2_0` | Higher-resolution image-to-video work | The Mini controls plus `std` or `fast` mode and 480p, 720p, 1080p, or 4k. `fast` is limited to 480p/720p. |

For the verified Seedance models, a job can contain at most nine image references when counting start/end images, at most three video references, and at most twelve references total across media types. Local file paths supplied to a media flag are uploaded automatically by the CLI.

## Credit-safe workflow

1. Generate or approve one text-free still in the target aspect ratio. Leave copy-safe negative space where Remotion will place title text.
2. Inspect the current schema and balance:

   ```powershell
   higgsfield workspace list --json
   higgsfield model get seedance_2_0_mini --json
   ```

3. Estimate every unique clip before creating it. Do not batch by assumption.

   ```powershell
   higgsfield generate cost seedance_2_0_mini `
     --prompt "Slow, controlled push-in. Preserve the exact composition. No text or logos." `
     --start-image .\public\images\scene-01.png `
     --duration 8 --resolution 720p --aspect-ratio 16:9 `
     --bitrate-mode standard --generate-audio false --json
   ```

4. Keep the planned batch at or below 70% of the available balance unless the owner explicitly approves a larger spend. This is an operator-reviewed limit because balance schemas vary: record the returned estimate, planned count, pre-batch balance, and your comparison in the project plan.
5. Create exactly one calibration clip first. Use `generate get <job-id> --json` to poll; do not block the main production session with a long `--wait` call.
6. Run `scripts/qa-generated-video.ps1` on the completed file, scrub the clip, and approve it before launching related clips. Re-check balance after the batch.
7. Use only the approved clip in Remotion. Keep the still beneath the video so a longer narration can fade back to a clean still instead of freezing.

When the CLI runs in Docker, use `docker exec <container> higgsfield ...`. Copy a local input into that container only when the project directory is not mounted, for example `docker cp .\public\images\scene-01.png <container>:/tmp/scene-01.png`.

## Production prompts

Use an explicit negative prompt in every image-to-video job:

```text
Preserve the exact composition, object shapes, palette, and copy-safe area.
Stable geometry, no new objects, no text, no letters, no numbers, no logos,
no watermark, no UI labels, no camera shake.
```

Prompting is a preference, not a guarantee. Do not put generated readable text, labels, code, brand names, or product screenshots in a Higgsfield asset. Build those deterministically in Remotion instead.

## Non-negotiable generated-asset gate

Before a generated video is integrated, inspect its start, middle, end, and the intervening motion. Reject the asset when it contains any of the following unless the item was deliberately requested and verified:

- readable or near-readable text, word fragments, labels, logos, or watermarks;
- altered brand marks, product UI, source cards, or diagrams;
- object morphing, geometry drift, duplicated objects, or abrupt camera motion;
- a subject entering the copy-safe area or clipping a scene-defining object.

Do not hide a failed generated asset under a dark overlay and call it approved. Exclude it or regenerate it. In the ForgeKB production, two otherwise attractive clips were excluded because they invented irrelevant text; the clean stills and approved motion clips were used instead.

## Required commands

```powershell
# Plan first. This performs no paid generation.
npm run video:plan

# Inspect the installed CLI and authoritative current model fields.
higgsfield --version
higgsfield model get seedance_2_0_mini --json

# Estimate, create, and poll a job.
higgsfield generate cost seedance_2_0_mini --prompt "..." --start-image .\start.png --duration 8 --resolution 720p --aspect-ratio 16:9 --generate-audio false --json
higgsfield generate create seedance_2_0_mini --prompt "..." --start-image .\start.png --duration 8 --resolution 720p --aspect-ratio 16:9 --generate-audio false --json
higgsfield generate get <job-id> --json

# Produce review frames before integration.
.\scripts\qa-generated-video.ps1 -InputFile .\public\footage\scene-01.mp4

# Or use a Docker image that already contains ffmpeg and ffprobe.
.\scripts\qa-generated-video.ps1 -InputFile .\public\footage\scene-01.mp4 -DockerImage <image-containing-ffmpeg>
```

Record the route, cost estimate, approval owner/time, provider job ID, output path, and generated-asset QA result in the project plan. Do not commit credentials or private result URLs while doing so.

## Remotion integration rules

- Keep animated footage muted unless its audio was explicitly approved; the project voiceover and music remain authoritative.
- Use `OffthreadVideo` and an explicit end/fade. Never let a short clip loop or freeze beneath a longer scene.
- Put deterministic text and cards above the generated visual. Reserve negative space in the still for that overlay.
- After composition, configure `qa.frames` in `project.json`, run the layout sampler, inspect every output, then mark the review. The template render gate refuses a final render if the review is absent or stale.
