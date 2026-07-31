import { createHash, randomUUID } from "node:crypto";
import { mkdir, appendFile } from "node:fs/promises";
import path from "node:path";

export function createRunId() {
  return randomUUID();
}

export function hashPrompt(prompt) {
  return createHash("sha256").update(String(prompt ?? "")).digest("hex");
}

export function provenancePath(projectRoot) {
  return path.join(projectRoot, "out", "video-jobs-state.jsonl");
}

export async function appendProvenance(projectRoot, event) {
  const destination = provenancePath(projectRoot);
  await mkdir(path.dirname(destination), { recursive: true });
  await appendFile(destination, `${JSON.stringify(event)}\n`, "utf8");
}

export function makeProvenanceEvent({
  runId,
  state,
  planItem,
  manifestPath,
  projectRoot,
  details = {},
  now = () => new Date(),
}) {
  return {
    timestamp: now().toISOString(),
    runId,
    state,
    jobId: planItem.id,
    provider: planItem.provider,
    requestedProvider: planItem.requestedProvider,
    cloudPolicy: planItem.cloudPolicy,
    complexityScore: planItem.complexityScore,
    promptHash: hashPrompt(planItem.job.prompt),
    manifest: path.relative(projectRoot, manifestPath).replaceAll(path.sep, "/"),
    output: planItem.outputPath
      ? path.relative(projectRoot, planItem.outputPath).replaceAll(path.sep, "/")
      : null,
    ...details,
  };
}
