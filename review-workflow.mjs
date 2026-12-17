// Local Omega SDK review workflow for an existing candidate.
// CLI: node review-workflow.mjs (allocates a fresh private run directory)

const {
  AgentWorkflowRunner,
  OmegaRuntime,
  ToolRegistry,
  defineWorkflow,
  inputStep,
  outputStep,
  tool,
  toolStep,
} = await import(process.env.OMEGA_CORE_MODULE || "@future-agi/omega-core");

import { execFileSync } from "node:child_process";
import { writeFile, rename, stat, mkdtemp } from "node:fs/promises";
import { join, dirname } from "node:path";
import { tmpdir } from "node:os";
import { fileURLToPath } from "node:url";

import { fetchSonarGate } from "./sonar-gate.mjs";

const repoDir = dirname(fileURLToPath(import.meta.url));

function runGit(args) {
  return execFileSync("/usr/bin/git", args, {
    encoding: "utf8",
    cwd: repoDir,
    timeout: 5000,
    env: { PATH: "/usr/bin", HOME: reviewDir, TMPDIR: reviewDir },
  }).trim();
}

function repoState() {
  const sha = runGit(["rev-parse", "HEAD"]);
  const status = runGit(["status", "--porcelain", "--untracked-files=all"]);
  return { sha, clean: status === "" };
}

async function atomicWriteCheckpoint(runDir, data) {
  const target = join(runDir, "checkpoint.json");
  const tmp = join(runDir, "checkpoint.json.tmp");
  await writeFile(tmp, JSON.stringify(data, null, 2));
  await rename(tmp, target);
}

const reviewDir = await mkdtemp(join(tmpdir(), "crash-paradox-review-"));
if (!(await stat(reviewDir)).isDirectory()) throw new Error("Expected private run directory");

const registry = new ToolRegistry();

registry.register(
  tool({
    name: "replay",
    description: "Replay local behavior against a clean candidate",
    inputSchema: { type: "object", properties: {}, required: [] },
    execute: async () => {
      const before = repoState();
      if (!before.clean) return {sha: before.sha, replayPassed: false};
      try {
        execFileSync("/usr/bin/python3", ["-B", "-m", "unittest", "-q"], {
          encoding: "utf8", cwd: repoDir, timeout: 15000,
          env: { PATH: "/usr/bin", TMPDIR: reviewDir, PYTHONDONTWRITEBYTECODE: "1" },
          stdio: "pipe",
        });
      } catch {
        return {sha: before.sha, replayPassed: false};
      }
      const after = repoState();
      return {sha: before.sha, replayPassed: before.sha === after.sha && after.clean};
    },
  })
);

registry.register(
  tool({
    name: "decide",
    description: "Require behavioral proof and a trusted exact-revision Sonar check",
    inputSchema: {
      type: "object",
      properties: {
        sha: { type: "string" },
        replayPassed: { type: "boolean" },
      },
      required: ["sha", "replayPassed"],
    },
    execute: async ({ sha, replayPassed }) => {
      const after = repoState();
      if (after.sha !== sha || !after.clean) {
        return { decision: "HOLD", reason: "tree changed or SHA mismatch" };
      }
      if (replayPassed !== true) {
        return { decision: "HOLD", reason: "replay failed" };
      }
      const owner = process.env.SONAR_REPO_OWNER;
      const repo = process.env.SONAR_REPO_NAME;
      const appId = process.env.SONAR_CHECK_APP_ID;
      const name = process.env.SONAR_CHECK_NAME;
      if (!owner || !repo || !appId || !name) {
        return { decision: "HOLD", reason: "missing Sonar configuration", sha, replayPassed };
      }
      const gate = await fetchSonarGate({
        owner,
        repo,
        sha,
        expectedAppId: Number(appId),
        expectedName: name,
      });
      const final = repoState();
      if (final.sha !== sha || !final.clean) return { decision: "HOLD", reason: "tree changed during gate check" };
      return { ...gate, sha, replayPassed };
    },
  })
);

const workflow = defineWorkflow({
  id: "review-workflow",
  name: "Candidate Review Workflow",
  steps: [
    inputStep(),
    toolStep("replay", "replay", { arguments: {} }),
    toolStep(
      "decide",
      "decide",
      {
        arguments: {
          sha: "{{nodes.replay.content.sha}}",
          replayPassed: "{{nodes.replay.content.replayPassed}}",
        },
      }
    ),
    outputStep("final", { inputFrom: "nodes.decide.content" }),
  ],
}).workflow;

const runtime = new OmegaRuntime({ tools: registry });
const runner = new AgentWorkflowRunner({
  runtime, journal: false, maxConcurrency: 1,
  onEvent: async (event) => {
    if (event.kind === "workflow.checkpointed") {
      await atomicWriteCheckpoint(reviewDir, {
        workflowRunId: event.workflowRunId, checkpoint: event.checkpoint,
      });
    }
  },
});
const result = await runner.run(workflow, {input: {}});
console.log(JSON.stringify({status: result.status, output: result.output, reviewDir}));
if (result.status !== "succeeded") process.exitCode = 1;
