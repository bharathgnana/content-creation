#!/usr/bin/env node

import process from "node:process";
import path from "node:path";
import { pathToFileURL } from "node:url";
import {
  loadVideoGenerationInputs,
  runVideoGeneration,
} from "./video-generation/orchestrator.mjs";

const HELP = `Usage: node scripts/generate-video.mjs [options]

Options:
  --plan-only          Print routing and write planned provenance; call no provider
  --approve-paid       Explicitly authorize jobs routed to paid Higgsfield
  --job <id>           Run only one job (repeatable)
  --manifest <path>    Manifest path (default: video-jobs.json)
  --config <path>      Project config path (default: project.json)
  --help               Show this help
`;

export function parseCliArgs(argv) {
  const options = {
    planOnly: false,
    approvePaid: false,
    selectedJobIds: [],
    manifestPath: "video-jobs.json",
    configPath: "project.json",
    help: false,
  };

  for (let index = 0; index < argv.length; index += 1) {
    const argument = argv[index];
    if (argument === "--plan-only") options.planOnly = true;
    else if (argument === "--approve-paid") options.approvePaid = true;
    else if (argument === "--help" || argument === "-h") options.help = true;
    else if (["--job", "--manifest", "--config"].includes(argument)) {
      const value = argv[index + 1];
      if (!value || value.startsWith("--")) {
        throw new Error(`${argument} requires a value`);
      }
      index += 1;
      if (argument === "--job") options.selectedJobIds.push(value);
      if (argument === "--manifest") options.manifestPath = value;
      if (argument === "--config") options.configPath = value;
    } else {
      throw new Error(`Unknown argument: ${argument}`);
    }
  }
  return options;
}

export async function main(argv = process.argv.slice(2), projectRoot = process.cwd()) {
  const options = parseCliArgs(argv);
  if (options.help) {
    process.stdout.write(HELP);
    return;
  }

  const inputs = await loadVideoGenerationInputs({
    projectRoot,
    configPath: options.configPath,
    manifestPath: options.manifestPath,
  });
  const result = await runVideoGeneration({
    projectRoot: path.resolve(projectRoot),
    projectConfig: inputs.projectConfig,
    manifest: inputs.manifest,
    manifestPath: inputs.manifestPath,
    selectedJobIds: options.selectedJobIds,
    planOnly: options.planOnly,
    approvePaid: options.approvePaid,
  });
  process.stdout.write(`${JSON.stringify(result, null, 2)}\n`);
}

const invokedDirectly =
  process.argv[1] && import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href;

if (invokedDirectly) {
  main().catch((error) => {
    process.stderr.write(`${error.name}: ${error.message}\n`);
    process.exitCode = 1;
  });
}
