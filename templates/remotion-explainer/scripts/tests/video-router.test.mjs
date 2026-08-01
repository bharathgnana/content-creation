import assert from "node:assert/strict";
import { mkdtemp, mkdir, readFile, rm, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import test from "node:test";

import { parseCliArgs } from "../generate-video.mjs";
import {
  buildVideoPlan,
  resolveFootageOutput,
  routeVideoJob,
  validateManifest,
  validateVideoGenerationConfig,
  VideoJobValidationError,
} from "../video-generation/router.mjs";
import {
  PaidApprovalRequiredError,
  runVideoGeneration,
} from "../video-generation/orchestrator.mjs";
import {
  buildWanGpRequest,
  createWanGpProvider,
  DEFAULT_WANGP_DOWNLOAD_TIMEOUT_MS,
  wangpIdempotencyKey,
  WanGpJobError,
  WanGpUnavailableError,
} from "../video-generation/wangp.mjs";
import {
  buildHiggsfieldCostArgs,
  buildHiggsfieldCreateArgs,
  createHiggsfieldProvider,
} from "../video-generation/higgsfield.mjs";

const projectConfig = {
  videoGeneration: {
    complexityThreshold: 8,
    onLocalUnavailable: "static",
    wangp: { url: "http://127.0.0.1:8765", maxConcurrency: 1 },
    higgsfield: { explicitPaidApproval: true },
  },
};

function manifest(jobs) {
  return { version: 1, jobs };
}

async function temporaryProject(t) {
  const directory = await mkdtemp(path.join(os.tmpdir(), "video-router-test-"));
  await mkdir(path.join(directory, "public", "footage"), { recursive: true });
  t.after(() => rm(directory, { recursive: true, force: true }));
  return directory;
}

test("auto routing sends scores 0-7 to WanGP and 8+ to Higgsfield", () => {
  for (const complexityScore of [0, 1, 7]) {
    assert.equal(routeVideoJob({ id: `local-${complexityScore}`, complexityScore }, projectConfig).provider, "wangp");
  }
  for (const complexityScore of [8, 9, 50]) {
    const route = routeVideoJob({ id: `cloud-${complexityScore}`, complexityScore }, projectConfig);
    assert.equal(route.provider, "higgsfield");
    assert.equal(route.paidApprovalRequired, true);
  }
});

test("exact content is always deterministic", () => {
  const remotion = routeVideoJob({ id: "exact-ui", exactContent: true, provider: "higgsfield", complexityScore: 99 }, projectConfig);
  assert.equal(remotion.provider, "remotion");
  assert.equal(remotion.paidApprovalRequired, false);
  const staticRoute = routeVideoJob({ id: "exact-logo", exactContent: true, exactContentRoute: "static" }, projectConfig);
  assert.equal(staticRoute.provider, "static");
});

test("cloud policy denies auto cloud work and rejects explicit Higgsfield", () => {
  const fallbackConfig = {
    videoGeneration: {
      ...projectConfig.videoGeneration,
      onLocalUnavailable: "remotion",
    },
  };
  const route = routeVideoJob(
    { id: "private-complex", complexityScore: 12, cloudPolicy: "denied" },
    fallbackConfig,
  );
  assert.equal(route.provider, "remotion");
  assert.equal(route.cloudPolicy, "denied");
  assert.equal(route.paidApprovalRequired, false);
  assert.match(route.reason, /cloudPolicy is denied/);

  assert.throws(
    () =>
      routeVideoJob(
        {
          id: "explicit-private",
          provider: "higgsfield",
          complexityScore: 12,
          cloudPolicy: "denied",
        },
        projectConfig,
      ),
    /explicitly requests Higgsfield.*cloudPolicy is denied/,
  );
  assert.throws(
    () => validateManifest(manifest([{ id: "bad-policy", cloudPolicy: "maybe" }])),
    /cloudPolicy.*allowed or denied/,
  );
  assert.throws(
    () => validateManifest(manifest([{ id: "null-policy", cloudPolicy: null }])),
    /cloudPolicy.*allowed or denied/,
  );
});

test("disabled providers fall back only for auto routing", () => {
  const localDisabled = {
    videoGeneration: {
      ...projectConfig.videoGeneration,
      onLocalUnavailable: "remotion",
      wangp: { ...projectConfig.videoGeneration.wangp, enabled: false },
    },
  };
  assert.equal(
    routeVideoJob({ id: "auto-local", complexityScore: 2 }, localDisabled).provider,
    "remotion",
  );
  assert.throws(
    () =>
      routeVideoJob(
        { id: "explicit-local", provider: "wangp", complexityScore: 2 },
        localDisabled,
      ),
    /explicitly requests disabled provider wangp/,
  );

  const cloudDisabled = {
    videoGeneration: {
      ...projectConfig.videoGeneration,
      onLocalUnavailable: "static",
      higgsfield: { ...projectConfig.videoGeneration.higgsfield, enabled: false },
    },
  };
  assert.equal(
    routeVideoJob({ id: "auto-cloud", complexityScore: 8 }, cloudDisabled).provider,
    "static",
  );
  assert.throws(
    () =>
      routeVideoJob(
        { id: "explicit-cloud", provider: "higgsfield", complexityScore: 8 },
        cloudDisabled,
      ),
    /explicitly requests disabled provider higgsfield/,
  );

  const defaults = validateVideoGenerationConfig({ videoGeneration: {} });
  assert.equal(defaults.wangp.enabled, true);
  assert.equal(defaults.higgsfield.enabled, true);
  assert.throws(
    () =>
      validateVideoGenerationConfig({
        videoGeneration: { wangp: { enabled: "yes" } },
      }),
    /wangp.enabled must be a boolean/,
  );
  assert.throws(
    () =>
      validateVideoGenerationConfig({
        videoGeneration: { higgsfield: { enabled: null } },
      }),
    /higgsfield.enabled must be a boolean/,
  );
});

test("generated outputs cannot escape public/footage", async (t) => {
  const projectRoot = await temporaryProject(t);
  assert.equal(resolveFootageOutput(projectRoot, { id: "safe" }), path.join(projectRoot, "public", "footage", "safe.mp4"));
  assert.throws(() => resolveFootageOutput(projectRoot, { id: "escape", output: "public/footage/../../secrets.mp4" }), VideoJobValidationError);
  assert.throws(() => resolveFootageOutput(projectRoot, { id: "absolute", output: "/tmp/x.mp4" }), VideoJobValidationError);
});

test("WanGP adapter uses the trusted-profile worker contract without network access", async (t) => {
  const projectRoot = await temporaryProject(t);
  const outputPath = path.join(projectRoot, "public", "footage", "worker.mp4");
  const job = {
    id: "worker",
    prompt: "one slow push",
    negativePrompt: "no text",
    durationSeconds: 5,
    resolution: "720p",
    seed: 42,
    wangp: { profile: "simple-720p" },
  };
  const expectedBody = {
    profile: "simple-720p",
    overrides: {
      prompt: "one slow push",
      negative_prompt: "no text",
      seed: 42,
      duration_seconds: 5,
      resolution: "1280x720",
    },
  };
  assert.deepEqual(buildWanGpRequest(job), expectedBody);
  assert.equal(
    wangpIdempotencyKey(job.id, expectedBody),
    wangpIdempotencyKey(job.id, expectedBody),
  );

  const requests = [];
  const fetchImpl = async (url, options = {}) => {
    requests.push({ url, options });
    if (url.endsWith("/readyz")) {
      return Response.json({ ready: true, certified_profiles: ["simple-720p"] });
    }
    if (url.endsWith("/v1/jobs") && options.method === "POST") {
      assert.deepEqual(JSON.parse(options.body), expectedBody);
      assert.equal(
        options.headers["idempotency-key"],
        wangpIdempotencyKey(job.id, expectedBody),
      );
      return Response.json(
        { job: { id: "worker-job-1", status: "queued" }, created: true },
        { status: 202 },
      );
    }
    if (url.endsWith("/v1/jobs/worker-job-1")) {
      return Response.json({
        job: { id: "worker-job-1", status: "succeeded" },
        result_url: "/v1/jobs/worker-job-1/result",
      });
    }
    if (url.endsWith("/v1/jobs/worker-job-1/result")) {
      return Response.json({
        job: { id: "worker-job-1", status: "succeeded" },
        artifacts: [
          {
            id: "artifact-1",
            media_type: "video/mp4",
            download_url: "/v1/jobs/worker-job-1/artifacts/artifact-1",
          },
        ],
      });
    }
    if (url.endsWith("/v1/jobs/worker-job-1/artifacts/artifact-1")) {
      return new Response("offline video bytes", {
        headers: { "content-type": "video/mp4" },
      });
    }
    throw new Error(`Unexpected fake request: ${url}`);
  };
  const provider = createWanGpProvider({
    fetchImpl,
    pollIntervalMs: 0,
    requestTimeoutMs: 1_000,
  });
  const generated = await provider.generate({ job, outputPath, projectRoot });
  assert.equal(generated.externalJobId, "worker-job-1");
  assert.equal(await readFile(outputPath, "utf8"), "offline video bytes");
  assert.equal(requests.length, 5);
});

test("WanGP has a separate artifact timeout and cancels timed-out generation", async (t) => {
  assert.equal(DEFAULT_WANGP_DOWNLOAD_TIMEOUT_MS, 10 * 60_000);
  const projectRoot = await temporaryProject(t);
  const outputPath = path.join(projectRoot, "public", "footage", "timeout.mp4");
  const job = { id: "timeout", prompt: "slow shot", complexityScore: 1 };
  const generationRequests = [];
  const generationFetch = async (url, options = {}) => {
    generationRequests.push({ url, options });
    if (url.endsWith("/readyz")) return Response.json({ ready: true });
    if (url.endsWith("/v1/jobs") && options.method === "POST") {
      return Response.json(
        { job: { id: "timed-job", status: "queued" }, created: true },
        { status: 202 },
      );
    }
    if (url.endsWith("/v1/jobs/timed-job/cancel")) {
      return Response.json({ job: { id: "timed-job", status: "cancelled" } });
    }
    throw new Error(`Unexpected fake request: ${url}`);
  };
  const timedProvider = createWanGpProvider({
    fetchImpl: generationFetch,
    generationTimeoutMs: 0,
    requestTimeoutMs: 100,
  });
  await assert.rejects(
    timedProvider.generate({ job, outputPath, projectRoot }),
    (error) => error instanceof WanGpJobError && /timed-job timed out/.test(error.message),
  );
  const cancel = generationRequests.find(({ url }) => url.endsWith("/cancel"));
  assert.equal(cancel.options.method, "POST");

  const downloadFetch = async (url, options = {}) => {
    if (url.endsWith("/readyz")) return Response.json({ ready: true });
    if (url.endsWith("/v1/jobs") && options.method === "POST") {
      return Response.json({
        job: { id: "download-job", status: "succeeded" },
        artifacts: [{ download_url: "/v1/artifacts/stalled" }],
      });
    }
    if (url.endsWith("/v1/artifacts/stalled")) {
      return new Promise((resolve, reject) => {
        options.signal.addEventListener(
          "abort",
          () => reject(options.signal.reason ?? new Error("aborted")),
          { once: true },
        );
      });
    }
    throw new Error(`Unexpected fake request: ${url}`);
  };
  const downloadProvider = createWanGpProvider({
    fetchImpl: downloadFetch,
    downloadTimeoutMs: 5,
    requestTimeoutMs: 1_000,
  });
  await assert.rejects(
    downloadProvider.generate({ job, outputPath, projectRoot }),
    (error) =>
      error instanceof WanGpJobError &&
      /artifact download timed out after 5ms/.test(error.message),
  );
});

test("WanGP rejects a JSON response from an artifact URL", async (t) => {
  const projectRoot = await temporaryProject(t);
  const outputPath = path.join(projectRoot, "public", "footage", "wrong-media.mp4");
  const fetchImpl = async (url, options = {}) => {
    if (url.endsWith("/readyz")) return Response.json({ ready: true });
    if (url.endsWith("/v1/jobs") && options.method === "POST") {
      return Response.json({
        job: { id: "wrong-media-job", status: "succeeded" },
        artifacts: [{ download_url: "/v1/artifacts/wrong-media" }],
      });
    }
    if (url.endsWith("/v1/artifacts/wrong-media")) {
      return Response.json({ error: "this is a manifest, not an MP4" });
    }
    throw new Error(`Unexpected fake request: ${url}`);
  };
  const provider = createWanGpProvider({ fetchImpl, requestTimeoutMs: 1_000 });
  await assert.rejects(
    provider.generate({ job: { id: "wrong-media", prompt: "slow shot" }, outputPath }),
    (error) =>
      error instanceof WanGpJobError &&
      /artifact download returned application\/json instead of media/.test(error.message),
  );
});

test("Higgsfield estimates cost with identical generation flags before create", async (t) => {
  const projectRoot = await temporaryProject(t);
  const outputPath = path.join(projectRoot, "public", "footage", "paid.mp4");
  const job = {
    id: "paid",
    prompt: "complex interaction",
    durationSeconds: 5,
    resolution: "720p",
    aspectRatio: "16:9",
    generateAudio: false,
  };
  const calls = [];
  const estimate = { credits: 12, currency: "credits" };
  const execFileImpl = async (command, args) => {
    calls.push({ command, args });
    if (args[1] === "cost") return { stdout: JSON.stringify(estimate) };
    if (args[1] === "create") {
      return {
        stdout: JSON.stringify({
          id: "paid-job-1",
          status: "succeeded",
          outputs: [{ url: "https://offline.invalid/paid.mp4" }],
        }),
      };
    }
    throw new Error(`Unexpected CLI action: ${args[1]}`);
  };
  const provider = createHiggsfieldProvider({
    execFileImpl,
    fetchImpl: async () => new Response("offline paid video"),
  });
  const result = await provider.generate({ job, outputPath, projectRoot });
  assert.deepEqual(result.costEstimate, estimate);
  assert.deepEqual(calls.map(({ args }) => args[1]), ["cost", "create"]);
  assert.deepEqual(buildHiggsfieldCostArgs(job).slice(2), buildHiggsfieldCreateArgs(job).slice(2));
  assert.equal(await readFile(outputPath, "utf8"), "offline paid video");
});

test("plan-only calls no provider and appends planned JSONL provenance", async (t) => {
  const projectRoot = await temporaryProject(t);
  let calls = 0;
  const forbiddenProvider = { generate: async () => { calls += 1; throw new Error("provider must not run"); } };
  const result = await runVideoGeneration({
    projectRoot,
    projectConfig,
    manifest: manifest([
      {
        id: "local",
        complexityScore: 2,
        prompt: "ambient scene",
        cloudPolicy: "denied",
      },
      {
        id: "paid",
        complexityScore: 8,
        prompt: "complex scene",
        cloudPolicy: "allowed",
      },
    ]),
    planOnly: true,
    providers: { wangp: forbiddenProvider, higgsfield: forbiddenProvider },
    runId: "plan-run",
    now: () => new Date("2026-07-31T00:00:00.000Z"),
  });
  assert.equal(calls, 0);
  assert.deepEqual(result.plan.map(({ id, provider }) => ({ id, provider })), [
    { id: "local", provider: "wangp" },
    { id: "paid", provider: "higgsfield" },
  ]);
  const lines = (await readFile(path.join(projectRoot, "out", "video-jobs-state.jsonl"), "utf8")).trim().split("\n").map(JSON.parse);
  assert.deepEqual(lines.map((line) => line.state), ["planned", "planned"]);
  assert.deepEqual(result.plan.map((item) => item.cloudPolicy), ["denied", "allowed"]);
  assert.deepEqual(lines.map((line) => line.cloudPolicy), ["denied", "allowed"]);
  assert.equal(lines[0].prompt, undefined);
  assert.equal(lines[0].promptHash.length, 64);
});

test("paid approval is a batch preflight and prevents every provider call", async (t) => {
  const projectRoot = await temporaryProject(t);
  let localCalls = 0;
  let paidCalls = 0;
  await assert.rejects(runVideoGeneration({
    projectRoot,
    projectConfig,
    manifest: manifest([
      { id: "local-first", complexityScore: 2, prompt: "simple" },
      { id: "paid-second", complexityScore: 12, prompt: "complex" },
    ]),
    providers: {
      wangp: { generate: async () => (localCalls += 1) },
      higgsfield: { generate: async () => (paidCalls += 1) },
    },
  }), PaidApprovalRequiredError);
  assert.equal(localCalls, 0);
  assert.equal(paidCalls, 0);
});

test("a local outage falls back to static and never invokes Higgsfield", async (t) => {
  const projectRoot = await temporaryProject(t);
  let paidCalls = 0;
  const result = await runVideoGeneration({
    projectRoot,
    projectConfig,
    manifest: manifest([{ id: "simple", complexityScore: 4, prompt: "simple" }]),
    providers: {
      wangp: { generate: async () => { throw new WanGpUnavailableError("worker unavailable"); } },
      higgsfield: { generate: async () => (paidCalls += 1) },
    },
  });
  assert.equal(paidCalls, 0);
  assert.deepEqual(result.results[0], { id: "simple", state: "fallback", provider: "static", attemptedProvider: "wangp" });
});

test("approved providers must produce the confined output before completion", async (t) => {
  const projectRoot = await temporaryProject(t);
  let paidCalls = 0;
  const result = await runVideoGeneration({
    projectRoot,
    projectConfig,
    manifest: manifest([
      { id: "local", complexityScore: 1, prompt: "simple" },
      { id: "complex", complexityScore: 8, prompt: "complex" },
    ]),
    approvePaid: true,
    providers: {
      wangp: { generate: async ({ outputPath }) => { await writeFile(outputPath, "local video placeholder"); return { externalJobId: "local-123" }; } },
      higgsfield: { generate: async ({ outputPath }) => { paidCalls += 1; await writeFile(outputPath, "paid video placeholder"); return { externalJobId: "paid-123", costEstimate: { credits: 9 } }; } },
    },
  });
  assert.equal(paidCalls, 1);
  assert.deepEqual(result.results.map((item) => item.state), ["completed", "completed"]);
  assert.equal(await readFile(path.join(projectRoot, "public", "footage", "local.mp4"), "utf8"), "local video placeholder");
  assert.deepEqual(result.results[1].costEstimate, { credits: 9 });
  const provenance = (await readFile(path.join(projectRoot, "out", "video-jobs-state.jsonl"), "utf8")).trim().split("\n").map(JSON.parse);
  assert.deepEqual(
    provenance.find((event) => event.jobId === "complex" && event.state === "completed").costEstimate,
    { credits: 9 },
  );
});

test("CLI parsing supports plan, paid approval, selection, and path overrides", () => {
  assert.deepEqual(parseCliArgs(["--plan-only", "--approve-paid", "--job", "scene-a", "--job", "scene-b", "--manifest", "jobs/custom.json", "--config", "config/custom.json"]), {
    planOnly: true,
    approvePaid: true,
    selectedJobIds: ["scene-a", "scene-b"],
    manifestPath: "jobs/custom.json",
    configPath: "config/custom.json",
    help: false,
  });
});

test("unknown selected jobs and missing scores fail validation", async (t) => {
  const projectRoot = await temporaryProject(t);
  assert.throws(() => buildVideoPlan({ projectRoot, projectConfig, manifest: manifest([{ id: "known", complexityScore: 1 }]), selectedJobIds: ["missing"] }), /Unknown video job id/);
  assert.throws(() => routeVideoJob({ id: "unscored" }, projectConfig), /complexityScore/);
});
