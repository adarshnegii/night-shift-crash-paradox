#!/usr/bin/env node
/*
 * omega-drill.mjs — keyless deterministic Omega SDK v1.5.0 checkpoint demo
 * Not a production agent. No extra dependencies, no shell, no network.
 */

const OMEGA_CORE_MODULE =
  process.env.OMEGA_CORE_MODULE || "@future-agi/omega-core";

const {
  AgentWorkflowRunner,
  OmegaRuntime,
  ToolRegistry,
  defineWorkflow,
  inputStep,
  outputStep,
  tool,
  toolStep,
} = await import(OMEGA_CORE_MODULE);

const MODE = process.argv[2];
const DIR = process.argv[3];

if (!DIR || !MODE || !(MODE === "start" || MODE === "resume")) {
  console.error("Usage: node omega-drill.mjs start|resume DIR");
  process.exit(2);
}

const fs = await import("node:fs");
const path = await import("node:path");

const fsPromises = fs.promises || fs;

async function ensureDir(dir) {
  if (!(await fsPromises.stat(dir)).isDirectory()) throw new Error("Expected private run directory");
}

async function readJson(file) {
  const text = await fsPromises.readFile(file, "utf8");
  return JSON.parse(text);
}

async function writeJsonAtomic(file, value) {
  const dir = path.dirname(file);
  await ensureDir(dir);
  const tmp = path.join(dir, `.${path.basename(file)}.tmp-${process.pid}`);
  await fsPromises.writeFile(tmp, JSON.stringify(value, null, 2) + "\n");
  await fsPromises.rename(tmp, file);
}

async function appendEffects(dir, receipt) {
  await ensureDir(dir);
  const file = path.join(dir, "effects.jsonl");
  const line = JSON.stringify(receipt) + "\n";
  await fsPromises.appendFile(file, line);
}

async function readCheckpoint(dir) {
  const file = path.join(dir, "checkpoint.json");
  try {
    return await readJson(file);
  } catch (err) {
    if (err.code === "ENOENT") return null;
    throw err;
  }
}

const registry = new ToolRegistry();

registry.register(
  tool({
    name: "investigate",
    description: "Open an investigation receipt for a case.",
    inputSchema: {
      type: "object",
      properties: {
        caseId: { type: "string" },
      },
      required: ["caseId"],
      additionalProperties: false,
    },
    execute: async ({ caseId }) => {
      const evidenceId = `evidence-${caseId}`;
      await appendEffects(DIR, {
        node: "investigate",
        caseId,
        evidenceId,
        receipt: "inspect",
        ts: new Date().toISOString(),
      });
      return { caseId, evidenceId };
    },
  })
);

registry.register(
  tool({
    name: "verify",
    description: "Verify an investigation's case and evidence ids.",
    inputSchema: {
      type: "object",
      properties: {
        caseId: { type: "string" },
        evidenceId: { type: "string" },
      },
      required: ["caseId", "evidenceId"],
      additionalProperties: false,
    },
    execute: async ({ caseId, evidenceId }) => {
      if (!caseId || evidenceId !== `evidence-${caseId}`) {
        throw new Error("verify requires caseId and evidenceId");
      }
      await appendEffects(DIR, {
        node: "verify",
        caseId,
        evidenceId,
        receipt: "verify",
        ts: new Date().toISOString(),
      });
      return { caseId, evidenceId };
    },
  })
);

const workflow = defineWorkflow({
  id: "omega-drill",
  name: "Omega Drill Checkpoint Demo",
  steps: [
    inputStep(),
    toolStep("investigate", "investigate", {
      arguments: { caseId: "{{input.caseId}}" },
    }),
    toolStep("verify", "verify", {
      arguments: {
        caseId: "{{nodes.investigate.content.caseId}}",
        evidenceId: "{{nodes.investigate.content.evidenceId}}",
      },
    }),
    outputStep("final", { inputFrom: "nodes.verify.content" }),
  ],
}).workflow;

const runtime = new OmegaRuntime({ tools: registry });
const runner = new AgentWorkflowRunner({
  runtime,
  maxConcurrency: 1,
  journal: false,
  onEvent: async (event) => {
    if (event.kind === "workflow.checkpointed") {
      const payload = {
        workflowRunId: event.workflowRunId,
        checkpoint: event.checkpoint,
      };
      await writeJsonAtomic(path.join(DIR, "checkpoint.json"), payload);

      if (
        MODE === "start" &&
        Array.isArray(event.checkpoint.nextNodeIds) &&
        event.checkpoint.nextNodeIds.length === 1 &&
        event.checkpoint.nextNodeIds[0] === "verify"
      ) {
        console.log("CHECKPOINT_READY");
        await new Promise((resolve) => setTimeout(resolve, 20000));
      }
    }
  },
});

async function main() {
  const caseId = "demo-A";

  if (MODE === "start") {
    const result = await runner.run(workflow, { input: { caseId } });
    if (result.status !== "succeeded") {
      console.error(
        JSON.stringify({ status: result.status, output: result.output })
      );
      process.exit(1);
    }
    console.log(JSON.stringify({ status: result.status, output: result.output }));
  } else {
    const saved = await readCheckpoint(DIR);
    if (!saved) {
      console.error("No saved checkpoint found in " + DIR);
      process.exit(1);
    }
    const result = await runner.resume(workflow, {
      input: saved.checkpoint.state.input,
    }, { checkpoint: saved.checkpoint });
    console.log(JSON.stringify({ status: result.status, output: result.output }));
    if (result.status !== "succeeded") {
      process.exit(1);
    }
  }
}

main().catch((err) => {
  console.error(err && err.stack ? err.stack : String(err));
  process.exit(1);
});
