import {AgentWorkflowRunner,OmegaRuntime,ToolRegistry,defineWorkflow,inputStep,tool,toolStep,outputStep} from '@future-agi/omega-core';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {prepareHandoff} from './tirion-handoff.mjs';
import {repairAdmission,launchApprovedCorrection} from './repair-adapter.mjs';
process.umask(0o077);
const [mode, profile, target, ...opts]=process.argv.slice(2);
if(!['start','resume'].includes(mode)||!['terra','frozen','original'].includes(profile)||!target||
   opts.some(v=>!['--boundary','--historical-replay','--github-readonly-gh','--expanded','--approved-tirion-repair'].includes(v)))
  throw Error('usage: node workflow.mjs start|resume terra|frozen|original RUN [--boundary] [--historical-replay] [--github-readonly-gh] [--expanded]');
const here=import.meta.dirname,E=path.join(here,'evidence'),run=path.resolve(target);
const py=process.env.OPTIONC_PYTHON||'/usr/bin/python3';
const utc=()=>new Date().toISOString();
const H=x=>createHash('sha256').update(x).digest('hex');
const fh=p=>H(fs.readFileSync(p));
const file=n=>path.join(run,n);
const json=p=>JSON.parse(fs.readFileSync(p,'utf8'));
function save(n,x) {
  const tmp=file(n+'.'+process.pid+'.new');
  fs.writeFileSync(tmp,typeof x==='string'?x:JSON.stringify(x,null,2)+'\n',{flag:'wx',flush:true});
  fs.renameSync(tmp,file(n)); const fd=fs.openSync(run,'r');
  try{fs.fsyncSync(fd);}finally{fs.closeSync(fd);}
}
function log(n,details={}) {fs.appendFileSync(file('trace.jsonl'),JSON.stringify({at:utc(),step:n,...details})+'\n',{flush:true});}
const facts={
 terra:['terra/workers/accepted.py','75f2a578f624c4b4b052eec7aa261e2a44ef9e76198d8791f2194d32e332eccd','93eec8959b138e0bf636b2d41e2de6e770d1052a'],
 frozen:['kill/workers/frozen/candidate.py','3ef174f80d0e120e6f024f3fb73ce391b8bc706569cdc0e6a1bd9fec4fd616dc','d4d2b6c76d1d05893df0375686a74ccb2b8f8ba1'],
 original:['terra/workers/original.py','a6c06e51831563ddfcd88ea78ee2e5aba80435af0911b0342af9f15a563243a1',null],
 rejected:['terra/workers/rejected.py','d5505ba914bc439a7f555844c11bf6c87c5661040b349bb4066a293b4e823c2c',null],
};
if(opts.includes('--approved-tirion-repair')&&opts.includes('--historical-replay')) throw Error('HOLD: live and archival routes cannot be combined');
const expandedArtifacts=['interruption-evidence.json','adk-run/adk-2.12.0.json','adk-run/adk-2.14.0.json','adk-run/verification.json'];
const artifactsFor=n=>n==='interruption'?expandedArtifacts.slice(0,1):n==='adk'?expandedArtifacts.slice(1):[];
const artifactsForOutput=(n,out)=>out.outcome==='PASS'?Object.fromEntries(artifactsFor(n).map(k=>[k,fh(file(k))])):{};
const eff=opts.filter(x=>x!=='--boundary').sort(), fingerprint=H(JSON.stringify({profile,eff,adkRoot:process.env.OPTIONC_ADK_ROOT||null,python:py,coordinator:fh(path.join(here,'workflow.mjs')),probe:fh(path.join(here,'probe.py')),handoff:fh(path.join(here,'tirion-handoff.mjs')), supervisor:fh(path.join(here,'supervise.py')), sonar:fh(path.join(here,'sonar-read.py')), repairAdapter:fh(path.join(here,'repair-adapter.mjs'))}));
if(mode==='start'){fs.mkdirSync(run,{mode:0o700});save('run.json',{fingerprint,profile});}
else if(json(file('run.json')).fingerprint!==fingerprint) throw Error('HOLD: changed plan/source; create a new run directory');
const registry=new ToolRegistry(), names=[], data={};
function add(name,body) {
 names.push(name);
 registry.register(tool({name,description:name,inputSchema:{type:'object',properties:{},additionalProperties:false},execute:async()=>{
  const done=file(name+'.json');
  if(fs.existsSync(done)){const rec=json(done);if(rec.fingerprint!==fingerprint||rec.digest!==H(JSON.stringify(rec.out))||JSON.stringify(rec.artifacts)!==JSON.stringify(artifactsForOutput(name,rec.out)))throw Error('HOLD: mismatched stage receipt');return rec.out;}
  if(fs.existsSync(file(name+'.intent'))) throw Error('HOLD: incomplete stage; review instead of replaying');
  const mem=Number(fs.readFileSync('/proc/meminfo','utf8').match(/^MemAvailable:\s+(\d+)/m)?.[1])/1024;
  const disk=fs.statfsSync(run);if(!(mem>=1024)||disk.bavail*disk.bsize<1073741824) throw Error('HOLD: resource floor');
  fs.writeFileSync(file(name+'.intent'),JSON.stringify({at:utc(),name}),{flag:'wx',flush:true});
  const dir=fs.openSync(run,'r');try{fs.fsyncSync(dir);}finally{fs.closeSync(dir);}
  log(name+':start');
  const at=Date.now(),out=await body();save(name+'.json',{fingerprint,out,digest:H(JSON.stringify(out)),artifacts:artifactsForOutput(name,out)});
  log(name+':done',{milliseconds:Date.now()-at,memoryAvailableMiB:Math.floor(mem)});return out;
 }}));
}
const read=n=>json(file(n+'.json')).out;
function exec(exe,args,cwd,timeout=20000,gh=false) {
 const allowed={PATH:'/usr/bin:/bin',LANG:'C.UTF-8',HOME:gh?os.homedir():run,GH_PROMPT_DISABLED:'1',OTEL_SDK_DISABLED:'true'};
 for(const k of ['https_proxy','HTTPS_PROXY','http_proxy','HTTP_PROXY','no_proxy','NO_PROXY','SSL_CERT_FILE'])if(process.env[k])allowed[k]=process.env[k];
 const p=spawnSync('/usr/bin/python3',['-IB',path.join(here,'supervise.py'),String(timeout/1000),run,exe,...args],{cwd,env:allowed,timeout:timeout+12000,maxBuffer:5*2**20,encoding:'utf8'});
 if(p.status===0){const out=JSON.parse(p.stdout);log('resource-sample',out.budget);return out;}
 return {exit:null,stdout:'',stderr:'',error:p.error?.code||'resource supervisor failed'};
}
function checked(name) {
 const [rel,digest,revision]=facts[name], f=path.join(E,rel);
 if(fh(f)!==digest)throw Error('HOLD: worker source differs from trusted public bytes');
 const helper=path.join(path.dirname(f),'database.py'), fallback=path.join(E,'terra/database.py');
 const helperDigest='1866a33df0291fe42fe716b1c1ea6e9348ddeec066c88e8890e015e45f9b8eb3';
 if(fh(fallback)!==helperDigest) throw Error('HOLD: reference helper bytes differ');
 if(fs.existsSync(helper)&&fh(helper)!==fh(fallback)) throw Error('HOLD: worker helper bytes differ');
 return {f,digest,revision,helper:fs.existsSync(helper)?helper:fallback};
}
function check(name) {
 const w=checked(name), c=exec(py,['-B',path.join(here,'probe.py'),w.f,w.helper,name],here);
 if(c.exit!==0) return {worker:name,outcome:'HOLD',...c};
 return {worker:name,...JSON.parse(c.stdout)};
}
add('load',()=>({profile,digest:checked(profile).digest,revision:facts[profile][2],executionTrust:'bundled reviewed public source only'}));
add('investigate',()=>check(profile));
add('plan',()=>{
 const f=read('investigate');
 return {investigationIncomplete:typeof f.pass!=='boolean', repairNeeded:f.pass===false, canReplay:profile==='original' && f.reproduced===true && f.after_retry?.rows?.length===2 && eff.includes('--historical-replay'), expanded:eff.includes('--expanded')};
});
add('repair',()=>{
 const p=read('plan');
 if(p.investigationIncomplete)return {mode:'HOLD_INVESTIGATION_INCOMPLETE',selected:null};
 if(!p.repairNeeded)return {mode:'no request',selected:profile};
 const archivedRoot=path.join(E,'terra');
 const base={workerDigest:checked(profile).digest,discovery:read('investigate')};
 if(!p.canReplay){const h=prepareHandoff(base);save('repair-handoff.json',h);
    const admission=repairAdmission({requested:eff.includes('--approved-tirion-repair'),profile,observed:base.discovery,replay:false});
    if(admission.mode!=='ADMITTED')return {...admission,liveEnabled:false,handoff:'repair-handoff.json'};
    return {...launchApprovedCorrection(admission,run),handoff:'repair-handoff.json'};}
 const evidence=exec(py,['-B','verify-evidence.py'],archivedRoot);
 if(evidence.exit!==0)return {mode:'HOLD_ARCHIVE_INVALID',selected:null,evidence};
 const observed=check('rejected'), rejectedDigest=checked('rejected').digest;
 const handoff=prepareHandoff({...base,rejectedProbe:observed,rejectedDigest,
   archivedVerifier:json(path.join(archivedRoot,'evidence.json')).first.verifier});
 save('repair-handoff.json',handoff);
 if(!handoff.historicalCorrectionInputContract)
   return {mode:'HOLD_HISTORICAL_FAILURE_MISMATCH',selected:null,observed};
 return {mode:'HISTORICAL_TIRION_REPLAY_NOT_LIVE',selected:'terra',observed,
         archiveValidation:evidence.stdout,liveRequests:0,handoff:'repair-handoff.json'};
});
add('verify',()=>{const p=read('repair');return p.selected?check(p.selected):{outcome:'HOLD',reason:p.mode};});
add('interruption',()=>{
 const p=read('verify'); if(!read('plan').expanded||!p.pass||!['terra','frozen'].includes(p.worker))return {outcome:'SKIP',reason:'not selected or no compatible passing guarded worker'};
 const root=path.join(E,'kill'); const r=exec(py,['-IB','run_kill.py'],root,45000);
 if(r.exit!==0)return {outcome:'HOLD',detail:r};
 save('interruption-evidence.json',r.stdout+'\n');
 const v=exec(py,['-IB','verify.py',file('interruption-evidence.json')],root);
 return {outcome:v.exit===0?'PASS':'HOLD',mode:'fresh existing P5 experiment; exact frozen and Terra controls',summary:v.stdout,error:v.stderr};
});
add('adk',()=>{
 const p=read('verify'); if(!read('plan').expanded||!p.pass||!['terra','frozen'].includes(p.worker))return {outcome:'SKIP',reason:'not selected or no compatible passing guarded worker'};
 const root=path.join(E,'adk'), env=process.env.OPTIONC_ADK_ROOT;
 if(!env){
  const r=exec(py,['-IB','verify.py'],root);
  return {outcome:r.exit===0?'ARCHIVE_VERIFIED':'HOLD',mode:'historical ADK evidence; no fresh SDK run',summary:r.stdout};
 }
 const a=path.join(env,'2.12.0/bin/python'), b=path.join(env,'2.14.0/bin/python');
 const r=exec(a,['-IB','run_pair.py',file('adk-run'),'--existing',a,b],root,120000);
 return {outcome:r.exit===0?'PASS':'HOLD',mode:'fresh pinned SDK pairs',summary:r.exit===0?json(file('adk-run/verification.json')):r};
});
add('sonar',()=>{
 const v=read('verify');if(!v.pass||v.worker!=='terra')return {outcome:'HOLD',reason:'no verified worker with registered exact PR #4 Sonar profile'};
 const [,,sha]=facts.terra, gh=eff.includes('--github-readonly-gh');
 if(fh(path.join(E,'strict/gate.py'))!=='dc46ae44a4e3fe059630d3c00035d1eddeed8d28a84ea21812f1cb447ce13e10') throw Error('HOLD: changed exact Sonar verifier');
 const r=exec(py,['-IB',path.join(here,'sonar-read.py'),path.join(E,'strict/gate.py'),sha,...(gh?['--github-readonly-gh']:[])],here,45000,gh);
 let receipt; try{receipt=JSON.parse(r.stdout);}catch{}
 if(r.exit===0&&receipt?.decision==='REVIEW'&&receipt.expected_head===sha&&receipt.sonar_app===12526&&receipt.check_id===155897612633)
  return {outcome:'REVIEW',mode:'fresh exact-revision read only',check:receipt,mergeAuthority:false};
 const g=json(path.join(E,'omega/evidence/native-gate-observation.json'));
 const archived=g.expectedHead===sha&&g.remoteCandidateSha256===facts.terra[1]&&g.sonar.prRevision===sha&&g.sonar.status==='OK'&&g.github.runs[0]?.app.id===12526&&g.github.runs[0]?.id===155897612633&&g.github.runs[0]?.conclusion==='success';
 return {outcome:'HOLD',reason:'No fresh exact Sonar verdict established by this run',live:receipt||r,archived:archived?'Historical PR #4 passed; not current approval':'Archive mismatch',mergeAuthority:false};
});
add('report',()=>{
 const v=read('verify'), g=read('sonar'),p=read('repair'), i=read('interruption'), a=read('adk');
 const metrics=fs.readFileSync(file('trace.jsonl'),'utf8').trim().split('\n').map(JSON.parse).filter(x=>x.step==='resource-sample');
 const resourceSummary=metrics.length?{samples:metrics.length,peakGroupRssMiB:Math.max(...metrics.map(x=>x.peakGroupRssMiB)),minAvailableMiB:Math.min(...metrics.map(x=>x.minimumAvailableMiB)),peakGroupProcesses:Math.max(...metrics.map(x=>x.peakGroupProcesses))}:null;
 const expandedOK=!read('plan').expanded||(i.outcome==='PASS' && a.outcome==='PASS');
 const approvedPath=eff.includes('--approved-tirion-repair');
 const review=v.pass&&g.outcome==='REVIEW'&&expandedOK;
 const decision=review?'HUMAN REVIEW':'HOLD';
 save('Morning-Report.md',['# Crash Paradox exploratory reliability run','',`**${decision}** · ${utc()} · no merge authority`,'',
 ...['load','investigate','plan','repair','verify','interruption','adk','sonar'].map(n=>`- ${n}: ${read(n).outcome||read(n).mode|| (read(n).pass===true?'PASS':read(n).pass===false?'OBSERVED FAILURE':'recorded')}; see ${n}.json.`),'',
 review?'Next: inspect the fresh behavior and exact Sonar receipt. No merge is authorized.':
 `Next: ${p.selected?(g.live?.next_action||g.reason||'resolve incomplete or archive-only verification'):'review the measured failure before authorizing any repair'}.`,
 ...(resourceSummary?[`- Resource evidence: ${resourceSummary.samples} supervised commands; peak sampled group RSS ${resourceSummary.peakGroupRssMiB} MiB, minimum available RAM ${resourceSummary.minAvailableMiB} MiB.`]:[]), '',
 approvedPath?'Native launch claims require the persistent ledger and proposal receipts. No proposal inherits an archived gate.':'Historical proposals are labelled; zero model requests. This is not the qualifying overnight run.'].join('\n')+'\n');
 return {decision,worker:p.selected,quality:g.outcome,mergeAuthority:false,repairRequests:approvedPath?(p.requestAccounting||p.requests||'inspect native ledger'):0,resourceSummary};
});
const steps=[inputStep(),...names.map(n=>toolStep(n,n,{arguments:{}})),outputStep('final',{inputFrom:'nodes.report.content'})];
const wf=defineWorkflow({id:'optionc-local-review',name:'Crash Paradox bounded reliability workflow',steps}).workflow;
const runner=new AgentWorkflowRunner({runtime:new OmegaRuntime({tools:registry}),journal:false,maxConcurrency:1,
 onEvent:async e=>{
  if(e.kind!=='workflow.checkpointed')return;
  save('checkpoint.json',e.checkpoint);
  if(mode==='start'&&opts.includes('--boundary')&&e.checkpoint.nextNodeIds?.join(',')==='sonar'){
   log('saved-boundary',{next:'sonar'}); process.stdout.write('CHECKPOINT_READY\n');
   await new Promise((_,reject)=>setTimeout(()=>reject(Error('Rehearsal supervisor did not stop process')),12000));
  }
 }});
const ck=mode==='resume'?json(file('checkpoint.json')):null;
if(ck){
 for(const n of names){
  const p=file(n+'.json');if(!fs.existsSync(p)) break;
  const r=json(p);
  if(r.fingerprint!==fingerprint||r.digest!==H(JSON.stringify(r.out))||JSON.stringify(r.artifacts)!==JSON.stringify(artifactsForOutput(n,r.out)))
   throw Error('HOLD: completed stage evidence does not match: '+n);
 }
}
const outcome=ck?await runner.resume(wf,{input:ck.state.input},{checkpoint:ck}):await runner.run(wf,{input:{}});
if(outcome.status!=='succeeded'||!fs.existsSync(file('report.json'))) throw Error('Workflow incomplete; preserve stage evidence, no automatic repair');
console.log(JSON.stringify(read('report')));
