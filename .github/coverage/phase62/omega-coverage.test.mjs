import test from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { tmpdir } from "node:os";
const repo = process.cwd();
const sha = process.env.CP_TEST_SHA;
assert.match(sha, /^[a-f0-9]{40}$/);
const env = { PATH: process.env.PATH, HOME: process.env.HOME, LANG: "C.UTF-8", NODE_V8_COVERAGE: process.env.NODE_V8_COVERAGE || "" };
test("clean exact revision replays, then holds without Sonar credentials", () => {
  const scratch = mkdtempSync(join(tmpdir(), "review-"));
  try {
    const p = spawnSync(process.execPath, [join(repo,"review-workflow.mjs")], {cwd: repo, env: {...env,TMPDIR:scratch}, encoding:"utf8",timeout:23000});
    assert.equal(p.status, 0, p.stderr);
    const body=JSON.parse(p.stdout);
    assert.equal(body.status,"succeeded");
    assert.deepEqual(body.output, {decision:"HOLD",reason:"missing Sonar configuration",sha,replayPassed:true});
    assert.ok(JSON.parse(readFileSync(join(body.reviewDir,"checkpoint.json"),"utf8")).checkpoint);
  } finally { rmSync(scratch,{recursive:true,force:true}); }
});
test("completed offline dispatch produces a HOLD report and never reserves a proposal", () => {
  const scratch = mkdtempSync(join(tmpdir(),"dispatch-control-"));
  try {
    const dest = join(scratch,"run");
    const p = spawnSync(process.execPath, [join(repo,"docs/judges/reliability-expansion/dispatch-replay/run.mjs"),"start",dest,"/bin/false"], {cwd:repo,env,encoding:"utf8",timeout:25000});
    assert.equal(p.status,0,p.stderr);
    const report=JSON.parse(p.stdout);
    assert.equal(report.decision,"HOLD");
    assert.equal(report.transport,"offline, no model");
    assert.equal(report.reserved,0);
    assert.equal(report.completed,0);
    assert.equal(report.mergeAuthority,false);
    assert.equal(JSON.parse(readFileSync(join(dest,"investigate.json"),"utf8")).out.reproduced,true);
    assert.match(readFileSync(join(dest,"Morning-Report.md"),"utf8"),/Durable reservations: 0/);
  } finally {rmSync(scratch,{recursive:true,force:true});}
});

const { fetchSonarGate } = await import(new URL("file://" + join(repo,"sonar-gate.mjs")));
const context = {owner:"sample",repo:"fixture",sha,expectedAppId:12526,expectedName:"SonarCloud Code Analysis"};
for(const [name,fn,reason] of [
  ["provider connection fails",async()=>{throw new Error("offline fixture");},/^network error:/],
  ["provider temporarily unavailable",async()=>({ok:false,status:503,statusText:"Unavailable"}),/^HTTP 503/],
  ["provider returns unreadable content",async()=>({ok:true,json:async()=>{throw new SyntaxError("invalid JSON fixture");}}),/^malformed JSON:/],
  ["provider returns a JSON shape that cannot establish completeness",async()=>({ok:true,json:async()=>({check_runs:[]})}),/^malformed check-runs response/],
]) {
  test(name,async () => {
    const r=await fetchSonarGate({...context,fetchImpl:fn});
    assert.equal(r.decision,"HOLD");
    assert.match(r.reason,reason);
  });
}
test("Omega resume with a missing checkpoint does not start investigation",()=>{
  const scratch=mkdtempSync(join(tmpdir(),"restart-missing-"));
  try {
    const p=spawnSync(process.execPath,[join(repo,"omega-drill.mjs"),"resume",scratch],{cwd:repo,env,encoding:"utf8",timeout:8000});
    assert.equal(p.status,1);
    assert.match(p.stderr,/No saved checkpoint/);
    assert.throws(()=>readFileSync(join(scratch,"effects.jsonl")), {code:"ENOENT"});
  } finally {rmSync(scratch,{recursive:true,force:true});}
});
test("unfinished offline dispatch holds and successful readout never becomes a proposal",()=>{
  const scratch=mkdtempSync(join(tmpdir(),"dispatch-recovery-"));
  try {
    const dest=join(scratch,"run");
    const p=spawnSync("/usr/bin/python3",["-IB",join(repo,"docs/judges/reliability-expansion/dispatch-replay/rehearse_dispatch.py"),dest],{cwd:repo,env,encoding:"utf8",timeout:23000});
    assert.equal(p.status,0,p.stderr);
    const r=JSON.parse(p.stdout);
    assert.equal(r.coordinatorReturnCode,-9);
    assert.equal(r.realModelCalls,0);
    assert.equal(r.localTestReservations,1);
    assert.deepEqual(r.resumeDecisions.map(x=>x.decision),["HOLD","HOLD","HOLD"]);
  } finally {rmSync(scratch,{recursive:true,force:true});}
});

test("a synthetic exact quality check permits review only through the real Omega workflow",()=>{
  const scratch=mkdtempSync(join(tmpdir(),"review-fixture-"));
  try {
    const prelude=join(scratch,"offline-fetch.mjs");
    const expected="https://api.github.com/repos/sample/fixture/commits/"+sha+"/check-runs?per_page=100&filter=all";
    const check={head_sha:sha,app:{id:12526},name:"SonarCloud Code Analysis",id:14,status:"completed",started_at:"2026-12-17T10:00:00Z",conclusion:"success",details_url:"https://sonarcloud.io/dashboard?id=fixture"};
    writeFileSync(prelude,`globalThis.fetch = async (url, options) => {
      if (url !== ${JSON.stringify(expected)} || options.method !== 'GET' || options.redirect !== 'error') throw new Error('unexpected fixture request');
      return {ok:true,json:async()=>({total_count:1,check_runs:[${JSON.stringify(check)}]})};
    };`,{mode:0o600});
    const p=spawnSync(process.execPath,["--import",prelude,join(repo,"review-workflow.mjs")],{
      cwd:repo,env:{...env,TMPDIR:scratch,SONAR_REPO_OWNER:"sample",SONAR_REPO_NAME:"fixture",SONAR_CHECK_APP_ID:"12526",SONAR_CHECK_NAME:"SonarCloud Code Analysis"},
      encoding:"utf8",timeout:23000});
    assert.equal(p.status,0,p.stderr);
    const r=JSON.parse(p.stdout);
    assert.equal(r.status,"succeeded");
    assert.equal(r.output.decision,"REVIEW");
    assert.equal(r.output.matchedSha,sha);
    assert.equal(r.output.checkRunId,14);
    assert.equal(r.output.replayPassed,true);
  } finally {rmSync(scratch,{recursive:true,force:true});}
});
