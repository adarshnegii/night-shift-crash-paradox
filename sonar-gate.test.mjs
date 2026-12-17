import assert from "node:assert/strict";
import test from "node:test";
import { decideSonarGate, fetchSonarGate } from "./sonar-gate.mjs";

const sha = "a".repeat(40);
const app = { id: 10 };
const name = "SonarCloud Code Analysis";
const check = {
  head_sha: sha, app, name, id: 14, status: "completed",
  started_at: "2026-12-17T10:00:00Z", conclusion: "success",
  details_url: "https://sonarcloud.io/dashboard?id=fixture",
};
const decide = (...runs) => decideSonarGate(runs, sha, app.id, name);
const fetchArgs = {
  owner: "sample", repo: "fixture", sha, expectedAppId: app.id, expectedName: name,
};

test("only an exact completed check allows review, not a merge", () => {
  assert.deepEqual(decide(check), {
    decision: "REVIEW", reason: "sonar check passed", matchedSha: sha,
    checkRunId: check.id, detailsUrl: check.details_url,
  });
});
for (const [reason, altered] of Object.entries({
  revision: { head_sha: "b".repeat(40) },
  app: { app: { id: 99 } },
  failed: { conclusion: "failure" },
  externalDetails: { details_url: "https://example.org/" },
  missingId: { id: undefined },
  missingDate: { started_at: null },
})) {
  test(`holds on ${reason}`, () => assert.equal(decide({ ...check, ...altered }).decision, "HOLD"));
}
test("holds a stale pass when another exact check is queued", () => {
  assert.equal(decide(check, { ...check, id: 15, status: "queued", started_at: null }).decision, "HOLD");
});
test("holds when a newer exact check fails", () => {
  assert.equal(decide(check, {
    ...check, id: 16, started_at: "2026-12-17T11:00:00Z", conclusion: "failure",
  }).decision, "HOLD");
});
test("holds ambiguous duplicate check IDs", () => {
  assert.equal(decide(check, check).decision, "HOLD");
});
test("reads only the exact GitHub commit using a no-redirect GET", async () => {
  const decision = await fetchSonarGate({
    ...fetchArgs,
    fetchImpl: async (url, init) => {
      assert.equal(url, `https://api.github.com/repos/sample/fixture/commits/${sha}/check-runs?per_page=100&filter=all`);
      assert.equal(init.redirect, "error");
      assert.equal(init.method, "GET");
      return { ok: true, json: async () => ({ total_count: 1, check_runs: [check] }) };
    },
  });
  assert.equal(decision.decision, "REVIEW");
});
test("holds if the response does not contain the complete check set", async () => {
  const decision = await fetchSonarGate({
    ...fetchArgs,
    fetchImpl: async () => ({ ok: true, json: async () => ({ total_count: 2, check_runs: [check] }) }),
  });
  assert.equal(decision.decision, "HOLD");
});
