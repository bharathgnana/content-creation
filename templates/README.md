# Templates

Cloneable scaffolds for new video projects. Used by `scripts/new-project.ps1`.

## Available templates

| Template | Path | Use when |
|----------|------|----------|
| **remotion-explainer** | [remotion-explainer/](remotion-explainer/) | Branded explainers, company intros, pillar narratives |

## remotion-explainer includes

- `project.json` — composition, voice, brand, QA, and `hybrid-local-first-v1` routing policy
- `VIDEO_JOBS.template.json` — per-shot routing manifest, copied to `video-jobs.json`
- `BRIEF.template.md` — stakeholder brief structure
- `PLAN.template.md` — script + visual direction + YAML todos
- `HANDOVER.template.md` — multi-agent session handover
- `whatsapp-summary.template.txt` — mobile-forwardable text summary
- `scripts/render.ps1` — timestamped 1080p + WhatsApp compression
- `scripts/generate_voiceover.py` — edge-tts per-scene TTS
- `scripts/build_image_manifest.py` — backdrop image registry
- `scripts/generate-video.mjs` — plan and execute deterministic, local, or explicitly paid video routes
- `scripts/tests/video-router.test.mjs` — routing and safety-policy tests

The scaffold also creates `public/footage/` for approved clips and `config/wangp/` for project-local worker configuration. Its generated `package.json` exposes:

```powershell
npm run video:plan
npm run video:generate
npm run test:video-router
```

Always run `video:plan` first. Exact UI/text/logo/diagram work remains Remotion or static. Simple non-exact shots can use enabled, certified WanGP. Scores at or above `8` can use enabled Higgsfield only when the job has `cloudPolicy: allowed` and the run has `--approve-paid`; `denied` routes automatic complex work to the deterministic fallback and rejects explicit Higgsfield. Automatic routes to disabled providers also use the deterministic fallback, while explicit disabled-provider requests error. Approved paid execution estimates cost before create and records it, but the 70% balance fraction is operator-reviewed because provider schemas vary. Local unavailability resolves to `static`; a generation error stops for diagnosis; neither becomes a silent paid fallback. A DGX Spark is eligible only after its worker passes memory, certification, and smoke checks; see [WANGP.md](../WANGP.md).

For fixed-length work, set `expectedDurationSeconds`. Set `renderMuted: true` when the deliverable should contain no audio. The render script checks the finished MP4 with `ffprobe`, including frame count and audio-stream intent. Place components that call `useCurrentFrame()` inside their `<Sequence>` so fades use sequence-relative frames.

## Adding a new template

1. Create `templates/<template-name>/` with the files above.
2. Update `scripts/new-project.ps1` to support `-Type <template-name>`.
3. Document in this README and in `CLAUDE.md`.

## Future templates (not yet built)

| Template | Tool path | Notes |
|----------|-----------|-------|
| `openmontage-prompt` | Path A | Prompt + config only, no Remotion code |
| `hyperframes-html` | Path B-alt | HTML + GSAP motion scaffold |
| `video-use-edit` | Path C | Raw footage folder + edit brief |

Contributions welcome — follow the patterns in `CLAUDE.md`.
