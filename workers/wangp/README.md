# WanGP local worker

This directory contains a minimal, dependency-free REST worker scaffold for
WanGP. It gives the content-generation router a durable, one-at-a-time local
video queue. It does **not** install WanGP, download models, run a smoke test, or
perform generation during setup.

The first contract is deliberately text-to-video only. A caller selects a
trusted profile and can overlay a short list of scalar fields. Caller-supplied
paths, output destinations, `_api` metadata, start images, control media, LoRAs,
and model IDs are not accepted. The router downloads a completed artifact into
the project after generation.

## Runtime contract

- Python 3.11 or newer; worker code itself uses only the standard library.
- A separate WanGP checkout identified by `WANGP_ROOT` and containing
  `shared/api.py`.
- The WanGP environment supplies PyTorch and its own dependencies. The adapter
  lazily calls `shared.api.init(root=..., output_dir=..., cli_args=...)` and then
  `session.submit_task(settings)`.
- Exactly one FIFO consumer and one active WanGP task.
- SQLite metadata at `$WANGP_STATE_DIR/jobs.sqlite3`. Queued jobs survive a
  restart. A job that was in flight is marked failed on restart because its
  backend outcome is ambiguous.
- All exposed artifacts must be regular video files under
  `WANGP_OUTPUT_ROOT`. Downloads use opaque database IDs; request paths never
  become filesystem paths.

The worker defaults to `127.0.0.1:8765` and has no authentication. Keep it on
localhost or a trusted private network behind an authenticated proxy.

## Configure and run

From this directory:

```bash
cp .env.example .env
# Edit .env, then load it using your process supervisor or shell.
set -a
. ./.env
set +a

python -m wangp_worker preflight
python -m wangp_worker serve
```

No `pip install` is needed for the worker. Run it with the Python interpreter
from the prepared WanGP environment so `torch` and WanGP's dependencies are
available when the lazy backend initializes.

Preflight checks Python, architecture, direct `torch.cuda` availability,
compute capability, available system/shared memory, `shared/api.py`, the output
root, profiles, and smoke certification. It never parses `nvidia-smi` VRAM. On
ARM64, readiness specifically requires GB10, covering the DGX Spark target.

## Profiles and safe overlays

Create the desired model/settings in the matching WanGP Web UI and use **Export
Settings**. Put that settings object under `settings` in a profile wrapper such
as [profiles/simple-720p.json](profiles/simple-720p.json). Only fields listed in
the wrapper's `overrides` can be changed by callers, and that list is intersected
with a hardcoded scalar allowlist in `wangp_worker/profiles.py`.

`GET /v1/capabilities` publishes each loaded profile's SHA-256 digest. Any edit
to its settings or override policy changes that digest and invalidates the
profile's existing smoke certification.

The checked-in profile is a template, not a claim that its defaults are optimal
for every WanGP revision. Export and validate settings from the exact revision
installed on the worker before certification.

## Smoke-certification bootstrap

Readiness requires a certification by default. The worker does not certify its
own visual output.

1. On a trusted localhost-only deployment, temporarily set
   `WANGP_REQUIRE_SMOKE_CERT=false`.
2. Start the worker and submit one short, inexpensive test using each profile
   that will be enabled.
3. Inspect the generated clip for success, coherence, unintended text/logos,
   and acceptable resource headroom.
4. Copy the exact `device_name`, `compute_capability`, and profile `digest` from
   `/readyz` and `/v1/capabilities` into a record shaped like
   `smoke-certification.example.json`.
5. Stop the bootstrap worker, set `WANGP_REQUIRE_SMOKE_CERT=true`, and restart.

The record must have `schema_version: 1`, `status: "passed"`, a timezone-aware
`certified_at`, matching hardware, and at least one current entry in
`profile_digests`. `expires_at` is optional. Only matching profiles are accepted.

## REST API

Endpoints:

- `GET /healthz` — process/database liveness.
- `GET /readyz` — routing eligibility and failed-check detail.
- `GET /v1/capabilities` — queue behavior and profile contracts.
- `POST /v1/jobs` — enqueue or replay an idempotent request.
- `GET /v1/jobs/{job_id}` — status.
- `POST /v1/jobs/{job_id}/cancel` — cancel queued or active work.
- `GET /v1/jobs/{job_id}/result` — `202` while active, `200` on success,
  `409` for failed/cancelled work.
- `GET /v1/jobs/{job_id}/artifacts/{artifact_id}` — safe binary download.

Every submission requires a deterministic `Idempotency-Key` header:

```bash
curl -sS http://127.0.0.1:8765/v1/jobs \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: scene-03-prompt-revision-1' \
  --data '{
    "profile": "simple-720p",
    "overrides": {
      "prompt": "Slow controlled motion through an abstract data network",
      "seed": 42,
      "duration_seconds": 4,
      "resolution": "1280x720"
    }
  }'
```

Reusing the same key and canonical request returns the original job. Reusing it
for different content returns `409 idempotency_conflict`.

A restart marks an active job failed because WanGP does not expose enough state
to prove its outcome. Replaying the same idempotency key returns that failed
record. Review the interruption, then use a new revision/key for an intentional
retry.

A successful result contains opaque download metadata:

```json
{
  "job": {"id": "wg_...", "status": "succeeded"},
  "artifacts": [
    {
      "id": "wa_...",
      "filename": "generated.mp4",
      "media_type": "video/mp4",
      "size_bytes": 123456,
      "download_url": "/v1/jobs/wg_.../artifacts/wa_..."
    }
  ]
}
```

The `result_url` field returned by the job-status endpoint names this JSON
manifest. Fetch `artifacts[].download_url` to receive the video bytes. Do not
save the result manifest under an `.mp4` name. Callers should keep the
same-origin check and probe the downloaded media before reporting completion.

## DGX Spark runtime notes

Build [Dockerfile.dgx-spark](Dockerfile.dgx-spark) with the WanGP checkout as
the Docker context. The file records the ARM64 CUDA stack that passed a real
CUDA operation and a reviewed four-second Nexus render on 2026-07-31. The
tracked [nexus-480p profile](profiles/nexus-480p.json) uses 832×480, 24 fps, 97
frames, and six steps. Any driver, image, WanGP revision, profile, or model
change requires a new smoke certification.

Use `--gpus all` for the worker container and test CUDA from inside that
container. Some DGX Spark hosts do not expose a useful direct host GPU probe
even though the NVIDIA container runtime works. Set `HF_HUB_DISABLE_XET=1` for
the validated model-download path. Check large weight hashes before
certification if a transfer stalls or resumes.

## Tests

Tests use temporary directories, a fake preflight, and an injected fake backend;
they never import PyTorch or generate media:

```bash
python -m unittest discover -s tests -v
```

The WanGP adapter follows the official in-process API documented at
<https://github.com/deepbeepmeep/Wan2GP/blob/main/docs/API.md>. WanGP integration
and use remain subject to WanGP's terms and disclosure requirements.
