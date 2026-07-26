# Higgsfield Video Augmentation

Use Higgsfield to add controlled, cinematic motion to a Remotion project. It is an augmentation layer, not the source of truth for product UI, copy, diagrams, logos, or any exact text.

This guide was verified against Higgsfield CLI `1.1.18` on 2026-07-26. Model schemas change, so always run `higgsfield model get <job_type> --json` immediately before a paid batch. Never commit credentials, workspace IDs, result URLs that contain private identifiers, or generated client assets.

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

4. Keep the planned batch at or below 70% of the available balance unless the owner explicitly approves a larger spend. Record the estimate, planned count, and pre-batch balance in the project plan.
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

## Remotion integration rules

- Keep animated footage muted unless its audio was explicitly approved; the project voiceover and music remain authoritative.
- Use `OffthreadVideo` and an explicit end/fade. Never let a short clip loop or freeze beneath a longer scene.
- Put deterministic text and cards above the generated visual. Reserve negative space in the still for that overlay.
- After composition, configure `qa.frames` in `project.json`, run the layout sampler, inspect every output, then mark the review. The template render gate refuses a final render if the review is absent or stale.
