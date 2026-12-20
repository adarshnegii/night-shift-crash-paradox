import {AgentWorkflowRunner,OmegaRuntime,ToolRegistry,defineWorkflow,inputStep,tool,toolStep,outputStep} from '@future-agi/omega-core';
import {spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import fs from 'node:fs';
import {resolve,join} from 'node:path';

process.umask(0o077);
const [mode, dir, executable, ...opts]=process.argv.slice(2);
if(!['start','resume'].includes(mode)||!dir||!executable||opts.some(x=>!['--live','--boundary','--allow-one-correction','--offline-ambiguous-control','--local-dispatch-boundary'].includes(x)))
 throw Error('usage: node run.mjs start|resume NEW_RUN_DIR TIRION [--live] [--boundary] [--allow-one-correction]');
if(opts.includes('--offline-ambiguous-control')&&(opts.includes('--live')||mode!=='start'))throw Error('Fault control is offline start only');
const root=import.meta.dirname,run=resolve(dir),binary=resolve(executable), live=opts.includes('--live'), extra=opts.includes('--allow-one-correction');
const localDispatch=opts.includes('--local-dispatch-boundary');
if(localDispatch&&(live||extra||opts.includes('--offline-ambiguous-control')||binary!=='/bin/false'))throw Error('Local dispatch drill requires /bin/false and cannot use live options');
const H=b=>createHash('sha256').update(b).digest('hex');
const f=n=>join(run,n), j=n=>JSON.parse(fs.readFileSync(f(n),'utf8'));
const has=n=>fs.existsSync(f(n));
const repository=resolve(root,'../../../..');
const baseline=fs.readFileSync(join(repository,'fixture.py'));
const sha=H(baseline);
if(sha!=='a6c06e51831563ddfcd88ea78ee2e5aba80435af0911b0342af9f15a563243a1')throw Error('Unexpected fixture');
const helperSha=H(fs.readFileSync(join(repository,'database.py')));
const code=['run.mjs',...fs.readdirSync(join(root,'bench')).sort().map(n=>'bench/'+n)]
 .map(n=>[n,H(fs.readFileSync(join(root,n)))]);
const plan=H(JSON.stringify({sha,helperSha,binary,live,extra,...(localDispatch?{localDispatch:true}:{}),code}));
function sync(dir){const fd=fs.openSync(dir,'r');try{fs.fsyncSync(fd)}finally{fs.closeSync(fd)}}
function save(n,v) {const p=f(n), t=p+'.'+process.pid+'.new';fs.writeFileSync(t,Buffer.isBuffer(v)?v:JSON.stringify(v)+'\n',{flag:'wx',flush:true});fs.renameSync(t,p);sync(run);}
function log(step){fs.appendFileSync(f('events.jsonl'),JSON.stringify({step,at:new Date().toISOString()})+'\n',{flush:true})}
function receipt(n){
 const v=j(n+'.json');if(v.plan!==plan||v.digest!==H(JSON.stringify(v.out)))throw Error('HOLD: invalid stage receipt '+n);
 return v.out;
}
if(mode==='start'){fs.mkdirSync(run,{mode:0o700});save('plan.json',{plan,live,extra,baselineSha256:sha});save('source.py',baseline)}
else if(j('plan.json').plan!==plan||H(fs.readFileSync(f('source.py')))!==sha)throw Error('HOLD: changed workflow plan');
const registry=new ToolRegistry(), names=[];
function add(n, body){
 names.push(n);
 registry.register(tool({name:n,description:n,inputSchema:{type:'object',properties:{},additionalProperties:false},execute:async()=>{
  if(has(n+'.json'))return receipt(n);
  if(has(n+'.intent'))throw Error('HOLD: unresolved '+n+' intent; never replay');
  fs.writeFileSync(f(n+'.intent'),JSON.stringify({at:new Date().toISOString(),plan}),{flag:'wx',flush:true});sync(run);
  log(n+':start');
  if(n==='delegate1'&&opts.includes('--offline-ambiguous-control')){
   save('test-only-dispatch.json',{fakeTransport:true,providerCalls:0,logicalDispatchCount:1});
   process.stdout.write('TEST_DISPATCH_IN_DOUBT\n');
   await new Promise((_,reject)=>setTimeout(()=>reject(Error('Offline control watchdog elapsed')),18000));
  }
  const out=body();
  save(n+'.json',{plan,out,digest:H(JSON.stringify(out))});log(n+':done');return out;
 }}));
}
function py(cmd,args=[],timeout=15000){
 const p=spawnSync('/usr/bin/python3',['-IB',join(root,'bench',cmd),...args],{cwd:root,encoding:'utf8',timeout,maxBuffer:2**20});
 let o;try{o=JSON.parse(p.stdout)}catch{o={decision:'HOLD',reason:p.error?.code||'No structured subprocess result'}}
 return {...o,exit:p.status};
}
add('investigate',()=>py('verify.py',[f('source.py'),'--reproduce'],125000));
add('preflight',()=>{
 if(!live)return {decision:'HOLD',reason:'Live disabled; no transport invocation'};
 if(receipt('investigate').reproduced!==true)return {decision:'HOLD',reason:'No reproduced receipt defect'};
 const sandbox=py('isolation-probe.py');if(sandbox.ok!==true)return {decision:'HOLD',reason:'Native worker isolation did not pass',sandbox};
 const auth=py('tirion-preflight.py',[binary],65000);
 return {ready:auth.exit===0&&auth.model==='gpt-6.1-terra'&&auth.reasoning==='medium',auth,sandbox};
});
function putAt(n, name, bytes) {
 const d=f('attempt-'+n);const child=join(d,name);
 fs.writeFileSync(child,bytes,{flag:'wx',mode:0o600,flush:true});sync(d);
}
function delegate(n){
 if(localDispatch&&n===1){
  if(receipt('preflight').ready===true)throw Error('HOLD: local dispatch cannot use a live route');
  return py('local-dispatch-witness.py',[run,plan],30000);
 }

 if(receipt('preflight').ready!==true||n===2&&!extra)return {skip:true,reason:'Live prerequisites not met or correction disabled'};
 let previous;
 if(n===2){
  previous=receipt('verify1');
  if(previous.ok!==false||previous.exit!==0||!previous.failure||!previous.proposal_sha256)
   return {skip:true,reason:'No independently measured behavioral rejection'};
  if(H(fs.readFileSync(f('attempt-1/proposed.py')))!==previous.proposal_sha256)throw Error('HOLD: changed rejected proposal');
 }
 fs.mkdirSync(f('attempt-'+n),{mode:0o700});sync(run);
 putAt(n,'source.py',baseline);
 const o=receipt('investigate');
 putAt(n,'diagnose.json',JSON.stringify({reproduced:o.reproduced,failure:o.failure}));
 if(previous){putAt(n,'previous-proposal.py',fs.readFileSync(f('attempt-1/proposed.py')));putAt(n,'previous-verifier.json',JSON.stringify(previous));}
 return py('live-launch.py',[binary,f('attempt-'+n),...(n===2?['2']:[])],295000);
}
function verify(n){
 const p=receipt('delegate'+n);
 if(p.exit!==0||p.intentional_launches!==1||!/^[a-f0-9]{64}$/.test(p.proposal_sha256||''))
  return {skip:true,reason:p.reason||'No verified proposal receipt'};
 const source=f('attempt-'+n+'/proposed.py');
 if(p.proposal_sha256!==H(fs.readFileSync(source)))throw Error('HOLD: proposal bytes changed');
 const v=py('verify.py',[source,'--sandbox'],125000);
 if(p.proposal_sha256!==H(fs.readFileSync(source)))throw Error('HOLD: proposal bytes changed');
 if(v.ok===true&&v.exit===0&&v.completed?.length===36 || v.ok===false&&v.exit===0&&typeof v.failure==='string')
  return {...v,proposal_sha256:p.proposal_sha256};
 return {decision:'HOLD',reason:'Verifier did not certify a behavioral result',exit:null};
}
for(const n of [1,2]){add('delegate'+n,()=>delegate(n));add('verify'+n,()=>verify(n))}
add('quality',()=>{
 const n=[1,2].find(n=>receipt('verify'+n).ok===true);
 if(!n)return {decision:'HOLD',behaviorPassed:false,reason:receipt('preflight').reason||receipt('verify2').failure||receipt('verify1').failure||receipt('delegate1').reason||'No approved proposal'};
 const b=fs.readFileSync(f('attempt-'+n+'/proposed.py'));
 if(H(b)!==receipt('verify'+n).proposal_sha256)throw Error('HOLD: verified proposal identity changed');
 save('candidate.py',b);
 return {decision:'HOLD',behaviorPassed:true,attempt:n,candidateSha256:H(b),reason:'No current Sonar analysis is registered for these exact candidate bytes. No archive can approve them.'};
});
add('report',()=>{
 const q=receipt('quality'), p=receipt('preflight');
 let reserved=0,completed=0;
 for(const n of [1,2]){
  if(has('attempt-'+n+'/request.json'))reserved++;
  if(receipt('delegate'+n).intentional_launches===1)completed++;
 }
 const t={...q,transport:live?'Tirion ChatGPT OAuth, Terra Medium':'offline, no model',reserved,completed,mergeAuthority:false,publication:false,preflight:p.ready===true};
 save('Morning-Report.md',Buffer.from('# Integrated repair sprint\n\n**'+t.decision+'**\n\n'+q.reason+'\n\n- Baseline defect reproduced: '+(receipt('investigate').reproduced===true)+'\n- Independent behavior passed: '+q.behaviorPassed+'\n- Durable reservations: '+reserved+'; completed proposal receipts: '+completed+'\n- Do not republish, merge, or use the historical Sonar gate.\n'));
 return t;
});
const workflow=defineWorkflow({id:'cp-sprint-live-candidate-v1',name:'Bounded receipt repair',steps:[inputStep(),...names.map(n=>toolStep(n,n,{arguments:{}})),outputStep('final',{inputFrom:'nodes.report.content'})]}).workflow;
const runner=new AgentWorkflowRunner({runtime:new OmegaRuntime({tools:registry}),journal:false,maxConcurrency:1,onEvent:async e=>{
 if(e.kind!=='workflow.checkpointed')return;
 save('checkpoint.json',e.checkpoint);
 if(mode==='start'&&opts.includes('--boundary')&&e.checkpoint.nextNodeIds?.join(',')==='quality'){
  log('durable-quality-frontier'); process.stdout.write('CHECKPOINT_READY\n');
  await new Promise((_,reject)=>setTimeout(()=>reject(Error('No supervisor signal')),18000));
 }
}});
try{
 if(mode==='resume')for(const n of names){if(has(n+'.json'))receipt(n);else if(has(n+'.intent'))throw Error('HOLD: incomplete '+n+' after restart');else break;}
 const ck=mode==='resume'?j('checkpoint.json'):null;
 const r=ck?await runner.resume(workflow,{input:ck.state.input},{checkpoint:ck}):await runner.run(workflow,{input:{}});
 if(r.status!=='succeeded'||!has('report.json'))throw Error('Incomplete Omega workflow; inspect private receipts before any retry');
 console.log(JSON.stringify(receipt('report')));
}catch(e){console.log(JSON.stringify({decision:'HOLD',reason:e.message,mergeAuthority:false}));process.exitCode=3}
