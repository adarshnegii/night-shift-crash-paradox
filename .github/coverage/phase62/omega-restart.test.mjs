import test from "node:test";
import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import { once } from "node:events";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { join } from "node:path";
import { tmpdir } from "node:os";

test("Omega SIGKILL preserves investigation and resumes verification once", { timeout: 18000 }, async () => {
  const dir = await mkdtemp(join(tmpdir(), "cp-coverage-omega-"));
  const child = spawn(process.execPath, ["omega-drill.mjs", "start", dir], {
    stdio: ["ignore", "pipe", "pipe"],
  });
  const exited = once(child, "exit");
  const marker = new Promise((resolve, reject) => {
    let output = "";
    child.stdout.setEncoding("utf8").on("data", part => {
      output += part;
      if (output.includes("CHECKPOINT_READY\n")) resolve();
    });
    child.once("exit", (code, signal) => reject(new Error("coordinator stopped early: " + code + "/" + signal)));
  });
  try {
    await marker;
    const checkpoint = JSON.parse(await readFile(join(dir, "checkpoint.json"), "utf8"));
    assert.deepEqual(checkpoint.checkpoint.nextNodeIds, ["verify"]);
    const before = await readFile(join(dir, "effects.jsonl"), "utf8");
    assert.deepEqual(before.trim().split("\n").map(line => JSON.parse(line).node), ["investigate"]);
    assert.equal(child.kill("SIGKILL"), true);
    assert.deepEqual(await exited, [null, "SIGKILL"]);
    const resumed = spawnSync(process.execPath, ["omega-drill.mjs", "resume", dir], { encoding: "utf8", timeout: 8000 });
    assert.equal(resumed.status, 0, resumed.stderr);
    assert.equal(JSON.parse(resumed.stdout).status, "succeeded");
    const after = await readFile(join(dir, "effects.jsonl"), "utf8");
    assert.ok(after.startsWith(before));
    const events = after.trim().split("\n").map(JSON.parse);
    assert.deepEqual(events.map(event => event.node), ["investigate", "verify"]);
    assert.equal(events[0].evidenceId, events[1].evidenceId);
  } finally {
    if (child.exitCode === null && child.signalCode === null) child.kill("SIGKILL");
    await exited;
    await rm(dir, { recursive: true, force: true });
  }
});
