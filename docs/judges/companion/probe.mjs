#!/usr/bin/env node
// Standalone companion, from the exact public candidate checkout after npm ci.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {join, dirname, resolve} from 'node:path';
import {fileURLToPath, pathToFileURL} from 'node:url';
import {execFileSync} from 'node:child_process';

const checkout=process.cwd(), here=dirname(fileURLToPath(import.meta.url));
const sha='d4d2b6c76d1d05893df0375686a74ccb2b8f8ba1';
const git=(...args)=>execFileSync('git',args,{encoding:'utf8'}).trim();
assert.equal(git('rev-parse','HEAD'),sha);
for(const name of ['candidate.py','database.py','fixture.py','omega-drill.mjs','package-lock.json','package.json']){
 assert.deepEqual(readFileSync(name),execFileSync('git',['show',sha+':'+name]));
}
const digest=createHash('sha256').update(readFileSync('candidate.py')).digest('hex');
assert.equal(digest,'3ef174f80d0e120e6f024f3fb73ce391b8bc706569cdc0e6a1bd9fec4fd616dc');
const pkg='@future-agi/omega-core';
const installed=JSON.parse(readFileSync(join(checkout,'node_modules',pkg,'package.json')));
assert.equal(installed.version,'1.5.0');
const omega=await import(pathToFileURL(join(checkout,'node_modules',pkg,installed.exports['.'].import)).href);
const exportChecks=Object.fromEntries(['runVerifiedTaskTree','approvalStep','makeVerifiedHandoff','createOmega','FileOmegaDurableTaskJournalStore','workflowRunStoreToolJournal','AgentWorkflowRunner','createWorkflowCheckpointer','toolStep'].map(k=>[k,typeof omega[k]==='function']));
async function probe(policy){
 const options={maxDepth:0,maxAttemptsPerNode:2,concurrency:1,deadRouteThreshold:2};
 const history=[], feedbackSeen=[];
 const result=await omega.runVerifiedTaskTree('A retry preserves exactly one A; a distinct B is retained.',{...options,
  solve:async(_node,ctx)=>{feedbackSeen.push(ctx.feedback??null);
   // This selection is scripted, NOT a new Tirion correction.
   return {output:policy==='correct-once'&&feedbackSeen.length===2?'candidate':'baseline'};},
  certify:async(node)=>{
   assert.ok(['candidate','baseline'].includes(node.output));
   const obs=JSON.parse(execFileSync('python3',['-B',resolve(here,'probe.py'),'certificate',node.output],{encoding:'utf8',timeout:30000}));
   const pass=obs.A===1 && obs.B===1 && obs.exits.join(',')==='75,0,0' && obs.acks.join(',')==='false,true,true';
   history.push({worker:node.output,...obs,verdict:pass?'pass':'fail'});
   return {verdict:pass?'pass':'fail',certificateKind:'execute',evidence:JSON.stringify(obs)};},
  decompose:async()=>({subgoals:[]})});
 assert.equal(history.length,2); assert.equal(feedbackSeen[0],null);
 assert.deepEqual(JSON.parse(feedbackSeen[1]),{A:2,B:1,exits:[75,0,0],acks:[false,true,true]});
 assert.equal(history[0].verdict,'fail'); assert.equal(result.verified,policy==='correct-once');
 return {verified:result.verified,attempts:history,previousFailureReachedNextAttempt:true};
}
const corrected=await probe('correct-once'),negative=await probe('always-duplicate');
const recovery=JSON.parse(execFileSync('python3',['-B',resolve(here,'probe.py'),'restart'],{encoding:'utf8',timeout:120000}));
const out={schema:'omega-cloud-independent-proof/v1',scope:'Public keyless restart and independent verified-tree prototype only; not qualification, a new repair, production or integrated sponsor execution.',candidate:sha,candidateSha256:digest,omegaCore:installed.version,node:process.version,exportChecks,corrected,negative,recovery};
console.log(JSON.stringify(out,null,2));
