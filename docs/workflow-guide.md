# Workflow Guide — Which path to use

## Decision tree

```
What are you making?
│
├─ Marketing ad / company intro / explainer (no existing footage)
│   ├─ Need it THIS WEEK, one-off?          → Path A: OpenMontage
│   └─ Need brand consistency, reusable?     → Path B: Remotion (this repo)
│
├─ Branded motion graphics (HTML, no React)
│   └─ Scheduled / deterministic output      → Path B-alt: Hyperframes
│
└─ App guide / tutorial from screen recording
    └─ Has raw OBS/screencast footage        → Path C: video-use
```

## Path A — Fastest start (OpenMontage)

**Best for:** First video this week with almost no pipeline setup.

1. Wire GLM 5.2 into Claude Code ([setup.md](setup.md)).
2. Install OpenMontage into Claude Code.
3. Prompt once:
   > Create a 90-second company intro video for [company]. Audience: enterprise buyers. Tone: confident, not salesy. Include problem → solution → proof → CTA.

OpenMontage handles script, visuals, voiceover, and assembly.

## Path B — Professional + reusable (Remotion)

**Best for:** Branded video series, explainers, intro videos with fine control.

**This repo is set up for Path B.** Workflow:

| Phase | Action | Skill / tool |
|-------|--------|--------------|
| 1. Brief | Define audience, duration, tone, CTA | — |
| 2. Script | Per-scene narration | **stop-slop** |
| 3. Approve | Stakeholder sign-off on script | — |
| 4. Audio | Per-scene TTS → measure durations | edge-tts |
| 5. Visuals | Backdrops, logo, color arc | design-taste-frontend |
| 6. Compose | Remotion scenes synced to audio | remotion-production |
| 7. Render | Timestamped MP4 + WhatsApp version | `npm run render:whatsapp` |
| 8. Distribute | WhatsApp summary text + compressed MP4 | whatsapp-summary template |

**Scaffold a new project:**
```powershell
.\scripts\new-project.ps1 -Name "client-name-intro" -Type remotion-explainer
```

## Path B-alt — Hyperframes (HTML motion)

**Best for:** Scheduled marketing content where same input = same output, without React.

1. GLM 5.2 in Claude Code.
2. Install Hyperframes (HeyGen OSS) skill.
3. Agent writes plain HTML with GSAP / Lottie / Three.js → deterministic MP4.

## Path C — Application guides (video-use)

**Best for:** Product demos and onboarding from real screen recordings.

1. Record a rough walkthrough (OBS).
2. Drop clips in a project folder.
3. Install video-use in Claude Code (+ ElevenLabs key for transcription).
4. Prompt:
   > Cut dead air, add punchy 2-word uppercase subtitles, warm cinematic grade, 60-second target.

video-use proposes a strategy → you approve → renders with self-QA (up to 3 fix passes).

## Tool comparison

| Tool | Strength | Weakness |
|------|----------|----------|
| OpenMontage | Zero-to-video from a prompt | Less fine-grained brand control |
| Remotion | Deterministic, brand-consistent MP4s | More setup (this repo reduces it) |
| Hyperframes | HTML-based, scheduled, no React | Less ecosystem than Remotion |
| video-use | Pro editing of real footage | Needs source recordings |

## Cost routing

Use **GLM 5.2** (~1/6 cost of premium models) for:

- Script drafts and iterations
- HTML / React composition code
- Batch renders and QA passes

Reserve **Opus** only for long, complex multi-file projects where the last few quality points matter.

## Multi-agent collaboration

When splitting work across Cursor + Claude Code sessions:

1. Write `HANDOVER.md` in the project folder (template: `templates/remotion-explainer/HANDOVER.template.md`).
2. Track progress in a plan file with YAML todo frontmatter.
3. Never redo completed steps (voiceover, scaffold, etc.).
4. One agent monitors plan file; the other executes remaining todos.

This pattern was validated in production — see [learnings-remotion-production.md](learnings-remotion-production.md).
