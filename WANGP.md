# WanGP Local Video Worker

WanGP is the local route for simple, non-exact motion in this workspace. The Remotion project talks to a narrow HTTP worker; it does not import WanGP or its CUDA dependencies into the Node/Remotion process. Complex shots remain eligible for explicitly approved Higgsfield generation, while exact content always stays deterministic.

## Eligibility and hard boundaries

A machine is eligible only when `videoGeneration.wangp.enabled` is `true` and the worker at `http://127.0.0.1:8765` reports ready after available-memory, CUDA, profile, and smoke-certification checks. Finding an NVIDIA GPU is not enough.

- Exact UI, readable copy, logos, source cards, diagrams, code, and branded geometry use Remotion or approved static assets.
- WanGP v0.1 is for restrained text-to-video backgrounds, one subject/object, and a single slow camera move—normally complexity scores `0`–`7`.
- The v0.1 worker does not accept `startImage`; a local job containing it is rejected rather than silently losing the reference. Keep it static or plan reviewed, explicitly approved Higgsfield I2V.
- The project config limits WanGP to one job at a time.
- Worker artifacts remain inside `WANGP_OUTPUT_ROOT`; the router downloads an approved same-origin result into the project's `public/footage/` directory.
- If readiness fails or the worker cannot be reached, the configured route is `static`. If an accepted job fails, generation stops for diagnosis. The router never turns either condition into a paid request.

## Worker setup

The worker package lives in `workers/wangp/`. Run it in a dedicated Python environment whose PyTorch/CUDA build is certified for the host. Keep model files, runtime state, and generated outputs outside source-controlled directories where appropriate.

Example Linux setup after preparing the host-compatible WanGP/PyTorch environment (the worker runs directly from this repository and needs no package install):

```bash
cd workers/wangp
export WANGP_ROOT=/absolute/path/to/Wan2GP
export WANGP_STATE_DIR=/absolute/path/to/wangp-runtime
export WANGP_OUTPUT_ROOT=/absolute/path/to/wangp-runtime/outputs
export WANGP_PROFILE_DIR=/absolute/path/to/workers/wangp/profiles
export WANGP_REQUIRE_SMOKE_CERT=true
export WANGP_SMOKE_CERT_PATH=/absolute/path/to/wangp-runtime/smoke-certification.json
export WANGP_MIN_AVAILABLE_MEMORY_GIB=16
export WANGP_CLI_ARGS_JSON='["--attention","sdpa","--profile","4"]'
export HF_HUB_DISABLE_XET=1

python -m wangp_worker preflight
python -m wangp_worker serve
```

The corresponding environment variables can be set with `$env:NAME = "value"` in PowerShell. Do not commit model paths, client assets, credentials, runtime databases, or certification files.

### Validated DGX Spark container baseline

The tracked [DGX Spark Dockerfile](workers/wangp/Dockerfile.dgx-spark) records the stack that generated and passed review on 2026-07-31: Python 3.11, PyTorch 2.10 with CUDA 13.0, SDPA attention, and the `nexus-480p` profile. Build it with a WanGP checkout as the context:

```bash
docker build \
  -f /absolute/path/to/content-creation/workers/wangp/Dockerfile.dgx-spark \
  -t content-wangp-gb10:2026-07-31 \
  /absolute/path/to/Wan2GP
```

The Dockerfile-specific ignore file sends `requirements.txt` alone from that context. The build replaces the unavailable ONNX Runtime development pin with 1.26.0 and removes `torchcodec`, `decord`, and `taichi`, which had no Linux ARM64 wheels and sit outside the certified Nexus text-to-video route. Treat those substitutions as part of this profile's certification boundary.

On a host where direct GPU device checks fail, test the NVIDIA container boundary before changing WanGP:

```bash
docker run --rm --gpus all content-wangp-gb10:2026-07-31 \
  python -c 'import torch; x=torch.ones((16,16),device="cuda"); print(torch.cuda.get_device_name(), float((x@x)[0,0]))'
```

The validated PyTorch build prints a compute-capability warning because its published maximum is 12.0 while GB10 reports 12.1. A completed CUDA operation confirms access for that build. The four-second WanGP smoke render and visual review decide certification.

Run the production worker in a named container with `--gpus all`, host networking, shared IPC, mounted workspace/runtime paths, `HF_HUB_DISABLE_XET=1`, and `--restart unless-stopped`. Keep `WANGP_REQUIRE_SMOKE_CERT=true`. Use a separate bootstrap container name while the gate is off, then stop it before starting the production worker.

Important worker variables:

| Variable | Purpose | Default/requirement |
| --- | --- | --- |
| `WANGP_HOST` | Bind address | `127.0.0.1`; keep loopback unless the service is separately authenticated and isolated |
| `WANGP_PORT` | HTTP port | `8765` |
| `WANGP_ROOT` | Absolute WanGP checkout/runtime path | Required for actual generation |
| `WANGP_STATE_DIR` | Worker-owned state, including `jobs.sqlite3` | Use a dedicated non-root path |
| `WANGP_OUTPUT_ROOT` | Worker artifact boundary | Use an isolated worker-owned output root; the router copies results into the project |
| `WANGP_PROFILE_DIR` | Operator-reviewed generation profiles | Use the profiles shipped/reviewed for this worker |
| `WANGP_REQUIRE_SMOKE_CERT` | Block readiness without certification | Keep `true` in production |
| `WANGP_SMOKE_CERT_PATH` | Certification record | Worker state directory by default |
| `WANGP_MIN_AVAILABLE_MEMORY_GIB` | Minimum available system/shared memory for readiness | `16`; calibrate upward for the certified profile and co-resident workloads |
| `WANGP_CLI_ARGS_JSON` | Fixed WanGP process flags | JSON string array; start with SDPA on new platforms |
| `HF_HUB_DISABLE_XET` | Hugging Face transfer path | Set `1` for the validated DGX Spark runtime; the UMT5 Xet transfer stalled during bootstrap |

`config/wangp/` in a generated project is available for non-secret project-local configuration notes or reviewed profile material. It is not a place for credentials or an automatic authority to widen worker profiles.

## Readiness and smoke certification

Run preflight after any driver, CUDA/PyTorch, WanGP revision, model/profile, or important worker configuration change. With the certification gate enabled, `/readyz` becomes ready only when available memory meets `WANGP_MIN_AVAILABLE_MEMORY_GIB`, CUDA/preflight succeeds, and at least one installed profile matches a passing smoke record.

The worker reads `/proc/meminfo` `MemAvailable` and reports an `available_memory` readiness check. On DGX Spark this is deliberately a unified system-memory headroom gate, so active vLLM, Colibri, and other workloads reduce eligibility. The default is a conservative 16 GiB floor, not a universal guarantee: raise it to the measured peak-plus-margin for the certified profile. If the probe is unavailable or below the configured floor, readiness fails closed.

For first-time bootstrap, keep the worker bound to loopback and use this controlled sequence:

1. Review the worker profile and run `python -m wangp_worker preflight` with the certification gate enabled; all checks except the expected missing certification must pass.
2. Start a temporary isolated worker with `WANGP_REQUIRE_SMOKE_CERT=false`, generate only the four-second certification job, then stop that worker.
3. Verify frame count, frame rate, resolution, and duration with `ffprobe`. Inspect start, middle, and end frames, then scrub the complete motion. Capture the exact device identity, compute capability, and profile digest reported during that run.
4. Write the certification record to `WANGP_SMOKE_CERT_PATH`, restore `WANGP_REQUIRE_SMOKE_CERT=true`, and restart the worker.
5. Require `python -m wangp_worker preflight` and `/readyz` to pass before production routing.

Disabling the gate is a one-shot operator action for certification, not a normal service mode. Do not run unrelated project jobs during that window.

A certification record has this shape:

```json
{
  "schema_version": 1,
  "status": "passed",
  "certified_at": "2026-07-31T12:00:00Z",
  "device_name": "NVIDIA GB10",
  "compute_capability": [12, 1],
  "profile_digests": {
    "nexus-480p": "<digest reported by /v1/capabilities>"
  },
  "expires_at": "2026-08-07T12:00:00Z"
}
```

The device identity, compute capability, and profile digest must match the current worker. `expires_at` is optional, but an expired record is not valid. The JSON record alone is not evidence: create it only from a successful end-to-end generation that produced a playable, reviewed clip.

Recommended certification shot: a restrained text-to-video prompt, four seconds at the `nexus-480p` profile on DGX Spark, and a verified MP4 result. Scrub the output and record the successful profile digest before declaring the worker ready.

The DGX Spark bring-up used `nexus-480p`: Wan2.1 Nexus 1.3B, 832×480, 24 fps, 97 frames, and six inference steps. The worker produced a 4.041667-second H.264 clip. Review the installed profile digest; do not copy the prior certification digest into a new checkout.

WanGP downloads several large weights during the first task. Keep `.part` files out of profile certification. If a transfer stalls, resume it through a supported HTTP client and compare the finished file's SHA-256 with the upstream linked ETag or published checksum before restarting generation. The UMT5 encoder used in the validated run was 6,733,337,738 bytes.

## DGX Spark profile

DGX Spark uses ARM64, the GB10 GPU, compute capability 12.1, and unified memory. Treat it as a separate deployment target rather than applying a generic x86/discrete-VRAM WanGP installer.

Use the measured bring-up baseline:

- use a Spark-compatible ARM64 CUDA/PyTorch environment;
- select SDPA attention and disable optional architecture-specific acceleration kernels until each is independently verified;
- start with the tracked `nexus-480p` profile and one generation at a time;
- keep the available-memory readiness gate at a profile-calibrated value before accepting a job;
- run the four-second, 97-frame smoke certification after environment/profile changes;
- coordinate with other GPU workloads rather than relying on total unified-memory capacity.

The current DGX Spark is supported only after these checks pass. Its hardware identity alone must not make `/readyz` return ready, and a drop below the configured available-memory threshold makes it not ready until contention clears.

## Project workflow

Edit `video-jobs.json`, leaving `provider: auto` for normal routing, then:

```powershell
npm run video:plan
npm run video:generate
```

The plan command calls no provider. Review `provider`, `reason`, `cloudPolicy`, `paidApprovalRequired`, and `output` for each job. When WanGP is disabled, an automatic simple route uses the configured deterministic fallback and an explicit WanGP request errors. The generation command checks `/readyz`, submits eligible WanGP work with an idempotency key and a trusted profile plus bounded overrides, polls it, then downloads a same-origin worker artifact under `public/footage/`. The worker never writes a caller-supplied project path. Route/provenance events, including cloud policy, a prompt hash, and external job ID, are appended to `out/video-jobs-state.jsonl`.

Useful targeted commands:

```powershell
npm run video:plan -- --job scene-03-background
npm run video:generate -- --job scene-03-background
node scripts/generate-video.mjs --config project.json --manifest video-jobs.json --plan-only
```

Do not pass `--approve-paid` to recover from a WanGP problem. Diagnose or recertify the worker, or keep the static/Remotion fallback.

## Worker HTTP contract

The worker exposes:

- `GET /healthz` — process health only;
- `GET /readyz` — available-memory, CUDA, profiles, configuration, and smoke-certification readiness;
- `GET /v1/capabilities` — trusted profiles, limits, and profile digests;
- `POST /v1/jobs` — idempotent job submission using a required deterministic `Idempotency-Key` header and an operator-reviewed profile plus bounded overrides;
- `GET /v1/jobs/{id}` — asynchronous status;
- `POST /v1/jobs/{id}/cancel` — cancellation;
- `GET /v1/jobs/{id}/result` — completed result;
- `GET /v1/jobs/{id}/artifacts/{artifact_id}` — same-origin job artifact access.

Callers may vary prompts, seeds, duration, resolution, and other fields only where the selected trusted profile permits them. They may not supply arbitrary WanGP CLI flags or escape the configured input/output roots.

`result_url` in a job-status response points to the JSON result manifest. It does not point to an MP4. Fetch that manifest, select an `artifacts[].download_url`, require the worker origin, then download the binary. Check its media type or probe it before marking the job complete. The template adapter includes a regression test for this sequence.

The worker returns the original job when a caller reuses an idempotency key. This includes failed jobs. After an interrupted model load, review the failed attempt and submit the intended retry under a new job revision/key. A worker restart marks an in-flight job failed because the backend outcome remains ambiguous.

## Required asset QA

WanGP is local, not deterministic. Before integrating a result:

1. Sample the start, middle, and end with `scripts/qa-generated-video.ps1`. If the host lacks `ffmpeg`, pass the certified worker image through `-DockerImage`.
2. Scrub all motion between those samples.
3. Reject invented text, word fragments, logos, watermarks, altered UI, geometry drift, duplicated objects, abrupt motion, or copy-safe-area violations.
4. Record approval/rejection and the output path in the project plan.
5. Keep the approved still beneath a finite `OffthreadVideo`; fade back to it instead of looping or freezing a short clip.

After integration, refresh layout QA before rendering a deliverable.
