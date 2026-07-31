import path from "node:path";

export const DEFAULT_COMPLEXITY_THRESHOLD = 8;
export const GENERATED_PROVIDERS = new Set(["wangp", "higgsfield"]);
export const DETERMINISTIC_PROVIDERS = new Set(["remotion", "static"]);
export const ALL_PROVIDERS = new Set([
  "auto",
  ...GENERATED_PROVIDERS,
  ...DETERMINISTIC_PROVIDERS,
]);

export class VideoJobValidationError extends Error {
  constructor(message, options = {}) {
    super(message, options);
    this.name = "VideoJobValidationError";
  }
}

function assertPlainObject(value, label) {
  if (value === null || typeof value !== "object" || Array.isArray(value)) {
    throw new VideoJobValidationError(`${label} must be an object`);
  }
}

function normalizeProvider(value, label = "provider") {
  const provider = String(value ?? "auto").trim().toLowerCase();
  if (!ALL_PROVIDERS.has(provider)) {
    throw new VideoJobValidationError(
      `${label} must be one of: ${[...ALL_PROVIDERS].join(", ")}`,
    );
  }
  return provider;
}

function normalizeCloudPolicy(value, label = "cloudPolicy") {
  if (value !== undefined && typeof value !== "string") {
    throw new VideoJobValidationError(`${label} must be allowed or denied`);
  }
  const cloudPolicy = String(value ?? "allowed").trim().toLowerCase();
  if (!["allowed", "denied"].includes(cloudPolicy)) {
    throw new VideoJobValidationError(`${label} must be allowed or denied`);
  }
  return cloudPolicy;
}

function providerConfig(value, label, defaults) {
  assertPlainObject(value, label);
  const enabled = value.enabled === undefined ? true : value.enabled;
  if (typeof enabled !== "boolean") {
    throw new VideoJobValidationError(`${label}.enabled must be a boolean`);
  }
  return { ...defaults, ...value, enabled };
}

function readComplexityScore(job, deterministic) {
  const score = job.complexityScore ?? job.complexity?.score;
  if (score === undefined && deterministic) {
    return null;
  }
  if (!Number.isInteger(score) || score < 0) {
    throw new VideoJobValidationError(
      `Job "${job.id}" must define complexityScore as an integer greater than or equal to 0`,
    );
  }
  return score;
}

export function validateVideoGenerationConfig(projectConfig = {}) {
  assertPlainObject(projectConfig, "project.json");
  const config = projectConfig.videoGeneration ?? {};
  assertPlainObject(config, "project.json videoGeneration");

  const complexityThreshold =
    config.complexityThreshold ?? DEFAULT_COMPLEXITY_THRESHOLD;
  if (!Number.isInteger(complexityThreshold) || complexityThreshold < 1) {
    throw new VideoJobValidationError(
      "videoGeneration.complexityThreshold must be a positive integer",
    );
  }

  const onLocalUnavailable = config.onLocalUnavailable ?? "static";
  if (!["static", "remotion", "error"].includes(onLocalUnavailable)) {
    throw new VideoJobValidationError(
      "videoGeneration.onLocalUnavailable must be static, remotion, or error",
    );
  }

  const wangp = providerConfig(
    config.wangp ?? {},
    "videoGeneration.wangp",
    { url: "http://127.0.0.1:8765", maxConcurrency: 1 },
  );
  const higgsfield = providerConfig(
    config.higgsfield ?? {},
    "videoGeneration.higgsfield",
    { explicitPaidApproval: true },
  );

  return {
    ...config,
    complexityThreshold,
    onLocalUnavailable,
    wangp,
    higgsfield,
  };
}

export function validateManifest(manifest) {
  assertPlainObject(manifest, "video-jobs.json");
  if (manifest.version !== 1) {
    throw new VideoJobValidationError("video-jobs.json version must be 1");
  }
  if (!Array.isArray(manifest.jobs)) {
    throw new VideoJobValidationError("video-jobs.json jobs must be an array");
  }

  const ids = new Set();
  for (const [index, job] of manifest.jobs.entries()) {
    assertPlainObject(job, `jobs[${index}]`);
    if (typeof job.id !== "string" || !/^[A-Za-z0-9][A-Za-z0-9._-]*$/.test(job.id)) {
      throw new VideoJobValidationError(
        `jobs[${index}].id must use only letters, numbers, dot, underscore, or hyphen`,
      );
    }
    if (ids.has(job.id)) {
      throw new VideoJobValidationError(`Duplicate video job id: ${job.id}`);
    }
    ids.add(job.id);
    normalizeProvider(job.provider, `Job "${job.id}" provider`);
    normalizeCloudPolicy(job.cloudPolicy, `Job "${job.id}" cloudPolicy`);
    if (job.exactContentRoute !== undefined) {
      const exactRoute = normalizeProvider(
        job.exactContentRoute,
        `Job "${job.id}" exactContentRoute`,
      );
      if (!DETERMINISTIC_PROVIDERS.has(exactRoute)) {
        throw new VideoJobValidationError(
          `Job "${job.id}" exactContentRoute must be remotion or static`,
        );
      }
    }
  }
  return manifest;
}

export function routeVideoJob(job, projectConfig = {}) {
  const config = validateVideoGenerationConfig(projectConfig);
  const requestedProvider = normalizeProvider(job.provider);
  const cloudPolicy = normalizeCloudPolicy(
    job.cloudPolicy,
    `Job "${job.id}" cloudPolicy`,
  );
  const exactContent = job.exactContent === true;

  if (exactContent) {
    const provider = normalizeProvider(job.exactContentRoute ?? "remotion");
    if (!DETERMINISTIC_PROVIDERS.has(provider)) {
      throw new VideoJobValidationError(
        `Job "${job.id}" contains exact content and must route to remotion or static`,
      );
    }
    return {
      provider,
      requestedProvider,
      cloudPolicy,
      complexityScore: readComplexityScore(job, true),
      reason: `exact content is kept deterministic in ${provider}`,
      paidApprovalRequired: false,
    };
  }

  if (DETERMINISTIC_PROVIDERS.has(requestedProvider)) {
    return {
      provider: requestedProvider,
      requestedProvider,
      cloudPolicy,
      complexityScore: readComplexityScore(job, true),
      reason: `provider explicitly set to ${requestedProvider}`,
      paidApprovalRequired: false,
    };
  }

  const complexityScore = readComplexityScore(job, false);
  const selectedProvider =
    requestedProvider === "auto"
      ? complexityScore < config.complexityThreshold
        ? "wangp"
        : "higgsfield"
      : requestedProvider;

  if (requestedProvider !== "auto") {
    if (selectedProvider === "higgsfield" && cloudPolicy === "denied") {
      throw new VideoJobValidationError(
        `Job "${job.id}" explicitly requests Higgsfield but cloudPolicy is denied`,
      );
    }
    if (!config[selectedProvider].enabled) {
      throw new VideoJobValidationError(
        `Job "${job.id}" explicitly requests disabled provider ${selectedProvider}`,
      );
    }
  }

  const unavailableReason =
    requestedProvider === "auto" &&
    selectedProvider === "higgsfield" &&
    cloudPolicy === "denied"
      ? "cloudPolicy is denied"
      : requestedProvider === "auto" && !config[selectedProvider].enabled
        ? `${selectedProvider} is disabled`
        : null;

  if (unavailableReason) {
    const fallbackProvider = config.onLocalUnavailable;
    if (!DETERMINISTIC_PROVIDERS.has(fallbackProvider)) {
      throw new VideoJobValidationError(
        `Job "${job.id}" cannot use ${selectedProvider} because ${unavailableReason}; configure videoGeneration.onLocalUnavailable as static or remotion`,
      );
    }
    return {
      provider: fallbackProvider,
      requestedProvider,
      cloudPolicy,
      complexityScore,
      reason: `${unavailableReason}; using configured ${fallbackProvider} fallback`,
      paidApprovalRequired: false,
    };
  }

  return {
    provider: selectedProvider,
    requestedProvider,
    cloudPolicy,
    complexityScore,
    reason:
      requestedProvider === "auto"
        ? complexityScore < config.complexityThreshold
          ? `complexity ${complexityScore} is below ${config.complexityThreshold}`
          : `complexity ${complexityScore} is at least ${config.complexityThreshold}`
        : `provider explicitly set to ${selectedProvider}`,
    paidApprovalRequired: selectedProvider === "higgsfield",
  };
}

export function resolveFootageOutput(projectRoot, job) {
  const output = job.output ?? `public/footage/${job.id}.mp4`;
  if (typeof output !== "string" || output.trim() === "") {
    throw new VideoJobValidationError(`Job "${job.id}" output must be a path`);
  }

  const portableOutput = output.replaceAll("\\", path.sep);
  if (path.isAbsolute(portableOutput)) {
    throw new VideoJobValidationError(
      `Job "${job.id}" output must be relative to the project`,
    );
  }

  const footageRoot = path.resolve(projectRoot, "public", "footage");
  const outputPath = path.resolve(projectRoot, portableOutput);
  const relative = path.relative(footageRoot, outputPath);
  if (
    relative === "" ||
    relative === ".." ||
    relative.startsWith(`..${path.sep}`) ||
    path.isAbsolute(relative)
  ) {
    throw new VideoJobValidationError(
      `Job "${job.id}" output must be a file under public/footage`,
    );
  }
  return outputPath;
}

export function buildVideoPlan({
  projectRoot,
  projectConfig,
  manifest,
  selectedJobIds = [],
}) {
  validateManifest(manifest);
  const selected = new Set(selectedJobIds);
  const knownIds = new Set(manifest.jobs.map((job) => job.id));
  for (const id of selected) {
    if (!knownIds.has(id)) {
      throw new VideoJobValidationError(`Unknown video job id: ${id}`);
    }
  }

  return manifest.jobs
    .filter((job) => job.enabled !== false)
    .filter((job) => selected.size === 0 || selected.has(job.id))
    .map((job) => {
      const route = routeVideoJob(job, projectConfig);
      if (
        GENERATED_PROVIDERS.has(route.provider) &&
        (typeof job.prompt !== "string" || job.prompt.trim() === "")
      ) {
        throw new VideoJobValidationError(
          `Job "${job.id}" requires a non-empty prompt for ${route.provider}`,
        );
      }
      return {
        id: job.id,
        ...route,
        outputPath: GENERATED_PROVIDERS.has(route.provider)
          ? resolveFootageOutput(projectRoot, job)
          : null,
        job,
      };
    });
}
