# Templates

Cloneable scaffolds for new video projects. Used by `scripts/new-project.ps1`.

## Available templates

| Template | Path | Use when |
|----------|------|----------|
| **remotion-explainer** | [remotion-explainer/](remotion-explainer/) | Branded explainers, company intros, pillar narratives |

## remotion-explainer includes

- `project.json` — composition ID, output prefix, voice, brand colors
- `BRIEF.template.md` — stakeholder brief structure
- `PLAN.template.md` — script + visual direction + YAML todos
- `HANDOVER.template.md` — multi-agent session handover
- `whatsapp-summary.template.txt` — mobile-forwardable text summary
- `scripts/render.ps1` — timestamped 1080p + WhatsApp compression
- `scripts/generate_voiceover.py` — edge-tts per-scene TTS
- `scripts/build_image_manifest.py` — backdrop image registry

## Adding a new template

1. Create `templates/<template-name>/` with the files above.
2. Update `scripts/new-project.ps1` to support `-Type <template-name>`.
3. Document in this README and in `docs/workflow-guide.md`.

## Future templates (not yet built)

| Template | Tool path | Notes |
|----------|-----------|-------|
| `openmontage-prompt` | Path A | Prompt + config only, no Remotion code |
| `hyperframes-html` | Path B-alt | HTML + GSAP motion scaffold |
| `video-use-edit` | Path C | Raw footage folder + edit brief |

Contributions welcome — follow the patterns in `docs/learnings-remotion-production.md`.
