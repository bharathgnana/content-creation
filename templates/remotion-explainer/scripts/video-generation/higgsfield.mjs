import { execFile as execFileCallback } from "node:child_process";
import { createWriteStream } from "node:fs";
import { mkdir, rename, rm } from "node:fs/promises";
import path from "node:path";
import { promisify } from "node:util";
import { pipeline } from "node:stream/promises";

const execFileDefault = promisify(execFileCallback);

export class HiggsfieldJobError extends Error {
  constructor(message, options = {}) {
    super(message, options);
    this.name = "HiggsfieldJobError";
  }
}

function parseJson(stdout, label) {
  try {
    return JSON.parse(stdout);
  } catch (error) {
    throw new HiggsfieldJobError(`${label} returned invalid JSON`, { cause: error });
  }
}

function externalJobId(value) {
  return value?.jobId ?? value?.job_id ?? value?.id ?? value?.data?.id;
}

function statusOf(value) {
  return String(value?.status ?? value?.state ?? value?.data?.status ?? "").toLowerCase();
}

function findResultUrl(value) {
  return (
    value?.downloadUrl ??
    value?.download_url ??
    value?.resultUrl ??
    value?.result_url ??
    value?.url ??
    value?.output?.url ??
    value?.outputs?.[0]?.url ??
    value?.data?.outputs?.[0]?.url
  );
}

function addFlag(args, flag, value) {
  if (value !== undefined && value !== null && value !== "") {
    args.push(flag, String(value));
  }
}

function buildHiggsfieldGenerationArgs(action, job, config = {}) {
  const model = job.model ?? config.model ?? "seedance_2_0_mini";
  const args = ["generate", action, model];
  addFlag(args, "--prompt", job.prompt);
  addFlag(args, "--start-image", job.startImage);
  addFlag(args, "--duration", job.durationSeconds);
  addFlag(args, "--resolution", job.resolution);
  addFlag(args, "--aspect-ratio", job.aspectRatio);
  addFlag(args, "--bitrate-mode", job.bitrateMode);
  addFlag(args, "--seed", job.seed);
  addFlag(args, "--negative-prompt", job.negativePrompt);
  args.push("--generate-audio", String(job.generateAudio === true), "--json");
  return args;
}

export function buildHiggsfieldCreateArgs(job, config = {}) {
  return buildHiggsfieldGenerationArgs("create", job, config);
}

export function buildHiggsfieldCostArgs(job, config = {}) {
  return buildHiggsfieldGenerationArgs("cost", job, config);
}

export function createHiggsfieldProvider(options = {}) {
  const command = options.command ?? "higgsfield";
  const execFileImpl = options.execFileImpl ?? execFileDefault;
  const fetchImpl = options.fetchImpl ?? globalThis.fetch;
  const pollIntervalMs = options.pollIntervalMs ?? 3_000;
  const generationTimeoutMs = options.generationTimeoutMs ?? 30 * 60_000;

  async function run(args) {
    try {
      const result = await execFileImpl(command, args, {
        encoding: "utf8",
        maxBuffer: 10 * 1024 * 1024,
      });
      return parseJson(typeof result === "string" ? result : result.stdout, command);
    } catch (error) {
      if (error instanceof HiggsfieldJobError) throw error;
      throw new HiggsfieldJobError(`Higgsfield CLI failed: ${error.message}`, {
        cause: error,
      });
    }
  }

  async function generate({ job, outputPath }) {
    if (typeof job.prompt !== "string" || job.prompt.trim() === "") {
      throw new HiggsfieldJobError(`Job "${job.id}" requires a prompt`);
    }
    const costEstimate = await run(buildHiggsfieldCostArgs(job, options));
    const created = await run(buildHiggsfieldCreateArgs(job, options));
    const externalId = externalJobId(created);
    if (!externalId) {
      throw new HiggsfieldJobError("Higgsfield did not return a job id");
    }

    let state = created;
    const deadline = Date.now() + generationTimeoutMs;
    while (!["completed", "succeeded", "success"].includes(statusOf(state))) {
      if (["failed", "error", "cancelled", "canceled"].includes(statusOf(state))) {
        throw new HiggsfieldJobError(
          `Higgsfield job ${externalId} ${statusOf(state)}: ${state.error ?? state.message ?? "unknown error"}`,
        );
      }
      if (Date.now() >= deadline) {
        throw new HiggsfieldJobError(`Higgsfield job ${externalId} timed out`);
      }
      await new Promise((resolve) => setTimeout(resolve, pollIntervalMs));
      state = await run(["generate", "get", String(externalId), "--json"]);
    }

    const url = findResultUrl(state);
    if (!url) {
      throw new HiggsfieldJobError(
        `Higgsfield job ${externalId} completed without a result URL`,
      );
    }
    const response = await fetchImpl(url, { redirect: "error" });
    if (!response.ok || !response.body) {
      throw new HiggsfieldJobError(
        `Higgsfield result download failed with HTTP ${response.status}`,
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
    return { externalJobId: String(externalId), costEstimate };
  }

  return { generate };
}
