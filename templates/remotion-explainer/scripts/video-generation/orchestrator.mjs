import { access, readFile } from "node:fs/promises";
import path from "node:path";
import {
  buildVideoPlan,
  validateVideoGenerationConfig,
  VideoJobValidationError,
} from "./router.mjs";
import {
  appendProvenance,
  createRunId,
  makeProvenanceEvent,
} from "./provenance.mjs";
import { createWanGpProvider, WanGpUnavailableError } from "./wangp.mjs";
import { createHiggsfieldProvider } from "./higgsfield.mjs";

export class PaidApprovalRequiredError extends Error {
  constructor(jobIds) {
    super(
      `Paid Higgsfield generation requires --approve-paid (jobs: ${jobIds.join(", ")})`,
    );
    this.name = "PaidApprovalRequiredError";
    this.jobIds = jobIds;
  }
}

async function readJsonFile(filePath, label) {
  let source;
  try {
    source = await readFile(filePath, "utf8");
  } catch (error) {
    throw new VideoJobValidationError(`Cannot read ${label}: ${filePath}`, {
      cause: error,
    });
  }
  try {
    return JSON.parse(source);
  } catch (error) {
    throw new VideoJobValidationError(`${label} is not valid JSON: ${filePath}`, {
      cause: error,
    });
  }
}

export async function loadVideoGenerationInputs({
  projectRoot,
  configPath = "project.json",
  manifestPath = "video-jobs.json",
}) {
  const absoluteConfigPath = path.resolve(projectRoot, configPath);
  const absoluteManifestPath = path.resolve(projectRoot, manifestPath);
  const [projectConfig, manifest] = await Promise.all([
    readJsonFile(absoluteConfigPath, "project config"),
    readJsonFile(absoluteManifestPath, "video jobs manifest"),
  ]);
  return {
    projectConfig,
    manifest,
    configPath: absoluteConfigPath,
    manifestPath: absoluteManifestPath,
  };
}

function publicPlanItem(item) {
  return {
    id: item.id,
    provider: item.provider,
    requestedProvider: item.requestedProvider,
    cloudPolicy: item.cloudPolicy,
    complexityScore: item.complexityScore,
    reason: item.reason,
    paidApprovalRequired: item.paidApprovalRequired,
    output: item.outputPath,
  };
}

async function appendEvent({
  appendEventImpl,
  projectRoot,
  runId,
  state,
  planItem,
  manifestPath,
  details,
  now,
}) {
  const event = makeProvenanceEvent({
    runId,
    state,
    planItem,
    manifestPath,
    projectRoot,
    details,
    now,
  });
  await appendEventImpl(projectRoot, event);
  return event;
}

export async function runVideoGeneration({
  projectRoot,
  projectConfig,
  manifest,
  manifestPath = path.join(projectRoot, "video-jobs.json"),
  selectedJobIds = [],
  planOnly = false,
  approvePaid = false,
  providers = {},
  appendEventImpl = appendProvenance,
  now = () => new Date(),
  runId = createRunId(),
}) {
  const config = validateVideoGenerationConfig(projectConfig);
  const plan = buildVideoPlan({
    projectRoot,
    projectConfig,
    manifest,
    selectedJobIds,
  });

  if (planOnly) {
    for (const item of plan) {
      await appendEvent({
        appendEventImpl,
        projectRoot,
        runId,
        state: "planned",
        planItem: item,
        manifestPath,
        details: { paidApprovalGranted: false },
        now,
      });
    }
    return { runId, plan: plan.map(publicPlanItem), results: [] };
  }

  const paidJobs = plan.filter((item) => item.provider === "higgsfield");
  if (paidJobs.length > 0 && !approvePaid) {
    throw new PaidApprovalRequiredError(paidJobs.map((item) => item.id));
  }

  const wangpProvider =
    providers.wangp ??
    createWanGpProvider({
      url: config.wangp.url,
      profile: config.wangp.profile,
      requestTimeoutMs: config.wangp.requestTimeoutMs,
      downloadTimeoutMs: config.wangp.downloadTimeoutMs,
      generationTimeoutMs: config.wangp.generationTimeoutMs,
      pollIntervalMs: config.wangp.pollIntervalMs,
    });
  const higgsfieldProvider =
    providers.higgsfield ??
    createHiggsfieldProvider({
      ...config.higgsfield,
      command: config.higgsfield.command,
    });

  const results = [];
  for (const item of plan) {
    if (item.provider === "remotion" || item.provider === "static") {
      const result = {
        id: item.id,
        state: "deterministic",
        provider: item.provider,
      };
      await appendEvent({
        appendEventImpl,
        projectRoot,
        runId,
        state: "deterministic",
        planItem: item,
        manifestPath,
        details: {},
        now,
      });
      results.push(result);
      continue;
    }

    await appendEvent({
      appendEventImpl,
      projectRoot,
      runId,
      state: "started",
      planItem: item,
      manifestPath,
      details: { paidApprovalGranted: item.provider === "higgsfield" },
      now,
    });

    try {
      const provider = item.provider === "wangp" ? wangpProvider : higgsfieldProvider;
      const providerResult = await provider.generate({
        job: item.job,
        outputPath: item.outputPath,
        projectRoot,
      });
      await access(item.outputPath);
      const result = {
        id: item.id,
        state: "completed",
        provider: item.provider,
        output: item.outputPath,
        externalJobId: providerResult?.externalJobId,
        costEstimate: providerResult?.costEstimate,
      };
      await appendEvent({
        appendEventImpl,
        projectRoot,
        runId,
        state: "completed",
        planItem: item,
        manifestPath,
        details: {
          ...(providerResult?.externalJobId
            ? { externalJobId: String(providerResult.externalJobId) }
            : {}),
          ...(providerResult?.costEstimate !== undefined
            ? { costEstimate: providerResult.costEstimate }
            : {}),
        },
        now,
      });
      results.push(result);
    } catch (error) {
      if (item.provider === "wangp" && error instanceof WanGpUnavailableError) {
        if (config.onLocalUnavailable !== "error") {
          const fallbackProvider = config.onLocalUnavailable;
          const result = {
            id: item.id,
            state: "fallback",
            provider: fallbackProvider,
            attemptedProvider: "wangp",
          };
          await appendEvent({
            appendEventImpl,
            projectRoot,
            runId,
            state: "fallback",
            planItem: item,
            manifestPath,
            details: {
              fallbackProvider,
              reason: error.message,
            },
            now,
          });
          results.push(result);
          continue;
        }
      }

      await appendEvent({
        appendEventImpl,
        projectRoot,
        runId,
        state: "failed",
        planItem: item,
        manifestPath,
        details: {
          errorName: error.name,
          error: error.message,
        },
        now,
      });
      throw error;
    }
  }

  return { runId, plan: plan.map(publicPlanItem), results };
}
