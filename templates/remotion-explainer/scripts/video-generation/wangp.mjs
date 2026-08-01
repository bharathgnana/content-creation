import { createWriteStream } from "node:fs";
import { mkdir, rename, rm, stat } from "node:fs/promises";
import { createHash } from "node:crypto";
import path from "node:path";
import { pipeline } from "node:stream/promises";

export const DEFAULT_WANGP_URL = "http://127.0.0.1:8765";
export const DEFAULT_WANGP_DOWNLOAD_TIMEOUT_MS = 10 * 60_000;

export class WanGpUnavailableError extends Error {
  constructor(message, options = {}) {
    super(message, options);
    this.name = "WanGpUnavailableError";
  }
}

export class WanGpJobError extends Error {
  constructor(message, options = {}) {
    super(message, options);
    this.name = "WanGpJobError";
  }
}

function normalizedBaseUrl(value) {
  const url = new URL(value ?? DEFAULT_WANGP_URL);
  if (!["http:", "https:"].includes(url.protocol)) {
    throw new WanGpUnavailableError("WanGP worker URL must use http or https");
  }
  return url.href.replace(/\/$/, "");
}

async function fetchWithTimeout(fetchImpl, url, options, timeoutMs) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetchImpl(url, { ...options, signal: controller.signal });
  } finally {
    clearTimeout(timeout);
  }
}

async function readJson(response, label) {
  let value;
  try {
    value = await response.json();
  } catch (error) {
    throw new WanGpJobError(`${label} returned invalid JSON`, { cause: error });
  }
  return value;
}

function jobStatus(value) {
  return String(value?.job?.status ?? value?.status ?? value?.state ?? "").toLowerCase();
}

function externalJobId(value) {
  return value?.job?.id ?? value?.jobId ?? value?.job_id ?? value?.id;
}

function artifactUrl(value) {
  return (
    value?.downloadUrl ??
    value?.download_url ??
    value?.result?.url ??
    value?.output?.url ??
    value?.artifacts?.[0]?.download_url ??
    value?.artifacts?.[0]?.downloadUrl
  );
}

function removeUndefined(value) {
  return Object.fromEntries(
    Object.entries(value).filter(([, item]) => item !== undefined),
  );
}

function normalizeResolution(value) {
  return (
    {
      "480p": "854x480",
      "720p": "1280x720",
      "1080p": "1920x1080",
    }[value] ?? value
  );
}

export function buildWanGpRequest(job, options = {}) {
  const profile = job.wangp?.profile ?? job.profile ?? options.profile ?? "simple-720p";
  const overrides = removeUndefined({
    prompt: job.prompt,
    negative_prompt: job.negativePrompt,
    seed: job.seed,
    duration_seconds: job.durationSeconds,
    video_length: job.videoLength,
    force_fps: job.forceFps,
    num_inference_steps: job.numInferenceSteps,
    resolution: normalizeResolution(job.resolution),
    ...(job.wangp?.overrides ?? {}),
  });
  return { profile, overrides };
}

export function wangpIdempotencyKey(jobId, requestBody) {
  const digest = createHash("sha256")
    .update(String(jobId))
    .update("\0")
    .update(JSON.stringify(requestBody))
    .digest("hex");
  return `content-generation-${digest}`;
}

async function atomicDownload(response, outputPath, label) {
  if (!response.ok || !response.body) {
    throw new WanGpJobError(`WanGP result download failed with HTTP ${response.status}`);
  }
  const contentType = (response.headers.get("content-type") ?? "").toLowerCase();
  if (contentType.includes("json") || contentType.startsWith("text/")) {
    throw new WanGpJobError(
      `${label} returned ${contentType || "a non-video response"} instead of media`,
    );
  }
  await mkdir(path.dirname(outputPath), { recursive: true });
  const partialPath = `${outputPath}.part-${process.pid}`;
  try {
    await pipeline(response.body, createWriteStream(partialPath, { flags: "wx" }));
    await rm(outputPath, { force: true });
    await rename(partialPath, outputPath);
  } catch (error) {
    await rm(partialPath, { force: true });
    throw error;
  }
}

export function createWanGpProvider(options = {}) {
  const baseUrl = normalizedBaseUrl(options.url);
  const fetchImpl = options.fetchImpl ?? globalThis.fetch;
  const requestTimeoutMs = options.requestTimeoutMs ?? 30_000;
  const downloadTimeoutMs =
    options.downloadTimeoutMs ?? DEFAULT_WANGP_DOWNLOAD_TIMEOUT_MS;
  const generationTimeoutMs = options.generationTimeoutMs ?? 30 * 60_000;
  const pollIntervalMs = options.pollIntervalMs ?? 2_000;
  let readyPromise;

  async function request(url, requestOptions = {}) {
    try {
      return await fetchWithTimeout(
        fetchImpl,
        url,
        { redirect: "error", ...requestOptions },
        requestTimeoutMs,
      );
    } catch (error) {
      if (error instanceof WanGpJobError) throw error;
      throw new WanGpUnavailableError(
        `WanGP worker is unavailable at ${baseUrl}: ${error.message}`,
        { cause: error },
      );
    }
  }

  async function checkReady() {
    const response = await request(`${baseUrl}/readyz`);
    if (!response.ok) {
      throw new WanGpUnavailableError(
        `WanGP readiness check failed with HTTP ${response.status}`,
      );
    }
    const contentType = response.headers.get("content-type") ?? "";
    if (contentType.includes("json")) {
      const body = await readJson(response, "WanGP readiness check");
      if (body.ready === false || body.status === "not_ready") {
        throw new WanGpUnavailableError(
          body.reason ? `WanGP is not ready: ${body.reason}` : "WanGP is not ready",
        );
      }
    }
    return true;
  }

  async function ensureReady() {
    readyPromise ??= checkReady().catch((error) => {
      readyPromise = undefined;
      throw error;
    });
    return readyPromise;
  }

  async function download(url, outputPath, label) {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), downloadTimeoutMs);
    try {
      const response = await fetchImpl(url, {
        redirect: "error",
        signal: controller.signal,
      });
      await atomicDownload(response, outputPath, label);
    } catch (error) {
      if (controller.signal.aborted) {
        throw new WanGpJobError(
          `${label} timed out after ${downloadTimeoutMs}ms`,
          { cause: error },
        );
      }
      if (error instanceof WanGpJobError) throw error;
      throw new WanGpJobError(`${label} failed: ${error.message}`, { cause: error });
    } finally {
      clearTimeout(timeout);
    }
  }

  async function fetchResult(externalId, outputPath) {
    const url = `${baseUrl}/v1/jobs/${encodeURIComponent(externalId)}/result`;
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), downloadTimeoutMs);
    let body;
    try {
      const response = await fetchImpl(url, {
        redirect: "error",
        signal: controller.signal,
      });
      if (!response.ok) {
        throw new WanGpJobError(
          `WanGP result request failed with HTTP ${response.status}`,
        );
      }
      const contentType = response.headers.get("content-type") ?? "";
      if (contentType.includes("json")) {
        body = await readJson(response, "WanGP result endpoint");
      } else {
        await atomicDownload(response, outputPath, "WanGP result endpoint");
      }
    } catch (error) {
      if (controller.signal.aborted) {
        throw new WanGpJobError(
          `WanGP result request timed out after ${downloadTimeoutMs}ms`,
          { cause: error },
        );
      }
      if (error instanceof WanGpJobError) throw error;
      throw new WanGpJobError(`WanGP result request failed: ${error.message}`, {
        cause: error,
      });
    } finally {
      clearTimeout(timeout);
    }
    if (body !== undefined) {
      return downloadResult(body, externalId, outputPath);
    }
  }

  async function cancelJob(externalId) {
    try {
      await fetchWithTimeout(
        fetchImpl,
        `${baseUrl}/v1/jobs/${encodeURIComponent(externalId)}/cancel`,
        { method: "POST", redirect: "error" },
        requestTimeoutMs,
      );
    } catch {
      // Generation has already timed out; cancellation is deliberately best effort.
    }
  }

  async function downloadResult(value, externalId, outputPath) {
    if (value?.outputPath || value?.output_path) {
      const workerPath = path.resolve(value.outputPath ?? value.output_path);
      if (workerPath !== path.resolve(outputPath)) {
        throw new WanGpJobError(
          "WanGP returned an unexpected output path; the worker must write the requested path",
        );
      }
      await stat(outputPath);
      return;
    }

    const candidate = artifactUrl(value);
    if (candidate) {
      const url = new URL(candidate, `${baseUrl}/`);
      if (url.origin !== new URL(baseUrl).origin) {
        throw new WanGpJobError("WanGP result URL must use the worker origin");
      }
      await download(url.href, outputPath, "WanGP artifact download");
      return;
    }

    return fetchResult(externalId, outputPath);
  }

  async function generate({ job, outputPath }) {
    await ensureReady();
    if (job.startImage) {
      throw new WanGpJobError(
        `Job "${job.id}" uses startImage, which the trusted-profile WanGP worker does not support yet`,
      );
    }
    await mkdir(path.dirname(outputPath), { recursive: true });
    const body = buildWanGpRequest(job, options);

    const createResponse = await request(`${baseUrl}/v1/jobs`, {
      method: "POST",
      headers: {
        "content-type": "application/json",
        "idempotency-key": wangpIdempotencyKey(job.id, body),
      },
      body: JSON.stringify(body),
    });
    if (!createResponse.ok) {
      throw new WanGpJobError(
        `WanGP job submission failed with HTTP ${createResponse.status}`,
      );
    }
    let state = await readJson(createResponse, "WanGP job submission");
    const externalId = externalJobId(state);
    if (!externalId) {
      throw new WanGpJobError("WanGP job submission did not return a job id");
    }

    const deadline = Date.now() + generationTimeoutMs;
    while (!["completed", "succeeded", "success"].includes(jobStatus(state))) {
      if (["failed", "error", "cancelled", "canceled"].includes(jobStatus(state))) {
        throw new WanGpJobError(
          `WanGP job ${externalId} ${jobStatus(state)}: ${state.error ?? state.message ?? "unknown error"}`,
        );
      }
      if (Date.now() >= deadline) {
        await cancelJob(externalId);
        throw new WanGpJobError(`WanGP job ${externalId} timed out`);
      }
      await new Promise((resolve) => setTimeout(resolve, pollIntervalMs));
      const statusResponse = await request(
        `${baseUrl}/v1/jobs/${encodeURIComponent(externalId)}`,
      );
      if (!statusResponse.ok) {
        throw new WanGpJobError(
          `WanGP status request failed with HTTP ${statusResponse.status}`,
        );
      }
      state = await readJson(statusResponse, "WanGP job status");
    }

    await downloadResult(state, externalId, outputPath);
    return { externalJobId: String(externalId) };
  }

  return { checkReady: ensureReady, generate };
}
