# Project Memory

## Current state

- `master` contains the reusable Higgsfield augmentation and visual-QA workflow in commit `6f1512b` — `HIGGSFIELD.md`, `CLAUDE.md`, and `templates/remotion-explainer/`.
- The primary production path is deterministic Remotion; Higgsfield is optional motion augmentation, never the source of product UI, copy, logos, diagrams, or exact text — `README.md`, `CLAUDE.md`, `HIGGSFIELD.md`.
- Client projects, generated assets, rendered media, and local documentation are intentionally gitignored; reusable templates and workspace scripts are the shipped artefacts — `.gitignore`, `README.md`.

## Decisions and constraints

- Audio-first Remotion workflow: approve narration, generate per-scene voiceover, measure durations, then compose and render timestamped master plus a WhatsApp companion at or below 16 MB — `CLAUDE.md`, `templates/remotion-explainer/PLAN.template.md`.
- Future scaffolded projects expose `qa:layout` and `qa:assets`. A final render requires at least three configured `qa.frames` and a current human review marker; changing `src`, `public`, or `project.json` invalidates the marker — `scripts/new-project.ps1`, `templates/remotion-explainer/scripts/qa-remotion-layout.ps1`, `templates/remotion-explainer/scripts/render.ps1`.
- Generated video must be calibrated one clip at a time, cost-estimated before a batch, sampled and scrubbed before integration, and excluded when it invents text, logos, watermarks, UI, or unstable geometry. Default planned Higgsfield spend is capped at 70% of the available balance absent explicit approval — `HIGGSFIELD.md`.
- Verified Higgsfield CLI baseline is 1.1.18 (2026-07-26): `gpt_image_2`, `seedance_2_0_mini`, and `seedance_2_0` were inspected. Model schemas are volatile, so query the live CLI before paid work — `HIGGSFIELD.md`.
- Generated-video QA supports local `ffmpeg`/`ffprobe` or a caller-provided Docker image containing those tools — `templates/remotion-explainer/scripts/qa-generated-video.ps1`.

## Open items

- Each project owner must choose entry, middle, and late-state `qa.frames` after audio timing is finalized; the template intentionally leaves this list empty because scene timing is project-specific — `templates/remotion-explainer/project.json`.
- Host ffmpeg remains a documented prerequisite; Docker QA is an explicit fallback when an image with `ffmpeg` and `ffprobe` is available — `README.md`, `HIGGSFIELD.md`.

## Next actions

- For a new explainer, scaffold with `scripts/new-project.ps1`, complete the plan’s Higgsfield and `visual_qa` todos when applicable, then run the QA commands before final render — `README.md`, `templates/remotion-explainer/PLAN.template.md`.
- Refresh `HIGGSFIELD.md` only after re-checking the installed CLI and live model schemas; do not preserve stale model capabilities by memory alone — `HIGGSFIELD.md`.
