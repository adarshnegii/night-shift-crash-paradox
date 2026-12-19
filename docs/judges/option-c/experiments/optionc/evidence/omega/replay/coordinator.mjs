import {AgentWorkflowRunner,OmegaRuntime,ToolRegistry,defineWorkflow,inputStep,tool,toolStep,outputStep} from '@future-agi/omega-core';
import {resolve,join} from 'node:path';
import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {decideSonarGate} from './sonar-gate.mjs';

const [mode, dir]=process.argv.slice(2);
if(!['start','resume'].includes(mode)||!dir) throw Error('Expected start|resume and run dir');
process.umask(0o077);
const run=resolve(dir), source=resolve(import.meta.dirname,'../fixtures');
const sha='93eec8959b138e0bf636b2d41e2de6e770d1052a', digest='75f2a578f624c4b4b052eec7aa261e2a44ef9e76198d8791f2194d32e332eccd';
const app=12526,name='SonarCloud Code Analysis', checkId=155897612633;
const hash=b=>createHash('sha256').update(b).digest('hex');
const instant=()=>new Date().toISOString();
const p=n=>join(run,n);
function atomic(n,b) {
  fs.writeFileSync(p(n+'.'+process.pid+'.tmp'),b,{flag:'wx',flush:true});
  fs.renameSync(p(n+'.'+process.pid+'.tmp'),p(n));
  const fd=fs.openSync(run,'r');try{fs.fsyncSync(fd);}finally{fs.closeSync(fd);}
}
const save=(n,obj)=>atomic(n,JSON.stringify(obj,null,2)+'\n');
const read=n=>JSON.parse(fs.readFileSync(p(n),'utf8'));
function log(stage,details={}) {fs.appendFileSync(p('coordinator.jsonl'),JSON.stringify({at:instant(),pid:process.pid,stage,...details})+'\n',{flush:true});}
const schema={type:'object',properties:{},additionalProperties:false};
const registry=new ToolRegistry();
function register(n,execute) {
  registry.register(tool({name:n,description:n,inputSchema:schema,execute:async()=>{
    log(n+':started');
    const outcome=await execute();
    save(n+'.json',outcome);
    log(n+':completed',outcome);
    return outcome;
  }}));
}
register('capture',async()=>{
  const proposal=fs.readFileSync(join(source,'verified-candidate.py'));
  const v=JSON.parse(fs.readFileSync(join(source,'verify2.json'),'utf8'));
  if(hash(proposal)!==digest || v.proposal_sha256!==digest || v.ok!==true || v.exit!==0 || v.completed.length!==36) throw Error('Unverified captured proposal');
  atomic('saved-proposal.py',proposal);
  save('prior-verification.json',{outcome:'PASS',origin:'previous genuine independent verifier',labels:v.completed,proposal_sha256:digest});
  return {source_sha256:digest,revision:sha,previously_completed_invocations:36,model_calls:0};
});
register('quality',async()=>{
  const hold=(reason)=>({decision:'HOLD',reason});
  if(hash(fs.readFileSync(p('saved-proposal.py')))!==digest || read('prior-verification.json').proposal_sha256!==digest) return hold('Saved proposal integrity mismatch');
  // This no-network replay consumes the archived projection, not a live verdict.
  const observation=JSON.parse(fs.readFileSync(resolve(import.meta.dirname,'../evidence/native-gate-observation.json'),'utf8'));
  const pass=decideSonarGate(observation.github.runs,sha,app,name);
  if(pass.decision!=='REVIEW' || pass.checkRunId!==checkId ||
     observation.github.totalCount!==observation.github.runs.length ||
     observation.sonar.prRevision!==sha || observation.sonar.status!=='OK' ||
     observation.sonar.conditions.length!==5 ||
     !observation.sonar.conditions.every(c=>c.status==='OK') ||
     observation.remoteCandidateSha256!==digest) return hold('Archived evidence rejected');
  return {...pass,source_sha256:digest,authority:'Replay only; no merge or publish',source:'ARCHIVED LIVE OBSERVATION REPLAY, NOT A LIVE READ'};
});
const step=n=>toolStep(n,n,{arguments:{}});
const workflow=defineWorkflow({id:'terra-captured-recovery',name:'Private post-capture Terra recovery demonstration',steps:[inputStep(),step('capture'),step('quality'),outputStep('final',{inputFrom:'nodes.quality.content'})]}).workflow;
let held;
const runner=new AgentWorkflowRunner({runtime:new OmegaRuntime({tools:registry}),journal:false,maxConcurrency:1,onEvent:async e=>{
  if(e.kind!=='workflow.checkpointed') return;
  save('latest.checkpoint.json',e.checkpoint);
  log('omega:checkpoint',{next:e.checkpoint.nextNodeIds,runId:e.workflowRunId});
  if(mode==='start'&&e.checkpoint.nextNodeIds?.length===1&&e.checkpoint.nextNodeIds[0]==='quality'){
    save('pre-kill.checkpoint.json',e.checkpoint);
    process.stdout.write('CHECKPOINT_READY\n');
    await new Promise(ok=>{held=setTimeout(ok,30000);});
    clearTimeout(held);
    throw Error('Expected supervisor SIGKILL did not occur');
  }
}});
log('coordinator:'+mode);
let result;
if(mode==='start') {
  result=await runner.run(workflow,{input:{}});
} else {
  const ck=read('pre-kill.checkpoint.json'), witness=read('kill-witness.json');
  if(witness.returncode!==-9 || witness.signal!=='SIGKILL' || witness.checkpointSha256!==hash(fs.readFileSync(p('pre-kill.checkpoint.json'))) || ck.nextNodeIds?.join(',')!=='quality') throw Error('Missing or invalid supervisor kill witness');
  result=await runner.resume(workflow,{input:ck.state.input},{checkpoint:ck});
}
if(result.status!=='succeeded') throw Error('Omega workflow did not succeed');
if(mode==='resume') save('workflow-result.json',{at:instant(),status:result.status,decision:read('quality.json')});
