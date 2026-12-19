import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {spawnSync} from 'node:child_process';

const hash=b=>createHash('sha256').update(b).digest('hex');
const digest=p=>hash(fs.readFileSync(p));
const manifest='2a6228eb0c341dd54d17606741a95f8a6a1863f71d3812f500f46ccf5c8abeb4';
const read=p=>JSON.parse(fs.readFileSync(p,'utf8'));
const hold=(mode,reason)=>({mode,reason,selected:null,requests:'not launched'});

export function repairAdmission({requested,profile,observed,replay,env=process.env,now=Date.now()}) {
  if (!requested) return hold('HOLD_AUTHORIZATION_REQUIRED','Live Tirion is disabled by default.');
  if (replay||profile!=='original'||observed?.reproduced!==true||observed.after_retry?.rows?.length!==2)
    return hold('HOLD_UNSUPPORTED_REPAIR','Only the independently reproduced, pinned original receipt case is supported.');
  try {
    const {OPTIONC_APPROVAL:approval,OPTIONC_CORRECTION_PACKAGE:pkg,OPTIONC_FIRST_REJECTION:first,OPTIONC_TIRION_BINARY:binary}=env;
    if (![approval,pkg,first,binary].every(f=>f&&path.isAbsolute(f))) throw Error('Provide four explicit absolute operator paths.');
    const a=fs.lstatSync(approval);
    if (!a.isFile()||a.uid!==process.getuid()||(a.mode&0o077)||a.size>4096)
      throw Error('Approval must be a private regular file owned by the operator.');
    const p=read(approval), expiry=Date.parse(p.expiresUtc);
    if (p.action!=='approve-one-optionc-correction-session'||p.defect!=='receipt-atomic-retry-v1'||
        p.model!=='gpt-6.1-terra'||p.reasoning!=='medium'||!Number.isFinite(expiry)||expiry<=now||expiry-now>3600000)
      throw Error('Approval is expired, outside the one-hour window, or not scoped to the audited workflow.');
    return {mode:'ADMITTED',pkg,first,binary,approval,approvalDigest:digest(approval)};
  } catch(e) { return hold('HOLD_AUTHORIZATION_REQUIRED',e instanceof SyntaxError?'Malformed operator approval.':e.code?'Missing or inaccessible operator approval.':e.message); }
}

export function launchApprovedCorrection(admission,run) {
  if (admission.mode!=='ADMITTED') return admission;
  try {
    const {pkg,first,binary,approval,approvalDigest}=admission;
    const sums=path.join(pkg,'SHA256SUMS');
    if (digest(sums)!==manifest) throw Error('Audited correction package manifest differs.');
    for(const line of fs.readFileSync(sums,'utf8').trim().split('\n')){
      const m=/^([0-9a-f]{64})  ([a-zA-Z0-9./_-]+)$/.exec(line);
      if(!m||m[2].split('/').includes('..')||!fs.lstatSync(path.join(pkg,m[2])).isFile()||digest(path.join(pkg,m[2]))!==m[1])
        throw Error('Audited correction package contents differ.');
    }
    const helperDir=path.join(pkg,'bench');
    const expected=fs.readFileSync(sums,'utf8').trim().split('\n').map(x=>x.split('  ')[1]).filter(x=>x.startsWith('bench/')).map(x=>x.slice(6)).sort();
    if(JSON.stringify(fs.readdirSync(helperDir).sort())!==JSON.stringify(expected)) throw Error('Unreviewed auxiliary bench file.');
    if(!fs.statSync(binary).isFile()) throw Error('Missing Tirion executable.');
    fs.accessSync(binary,fs.constants.X_OK);
    const sdk=read(path.join(pkg,'node_modules/@future-agi/omega-core/package.json'));
    if(sdk.version!=='1.5.0') throw Error('Native Omega SDK version changed.');
    const units=spawnSync('/usr/bin/systemctl',['--user','show-environment'],{stdio:'ignore',timeout:5000});
    if(units.status!==0) throw Error('User systemd manager unavailable; no unbudgeted fallback.');
    if(digest(approval)!==approvalDigest) throw Error('Approval changed before launch.');
    const consumed=path.join(path.dirname(approval),'.optionc-used-'+approvalDigest);
    fs.writeFileSync(consumed,'Native dispatch approval consumed; inspect the persistent request ledger.\n',{flag:'wx',flush:true,mode:0o600});
    const approvalParent=fs.openSync(path.dirname(approval),'r');try{fs.fsyncSync(approvalParent);}finally{fs.closeSync(approvalParent);}
    const ticket=path.join(run,'dispatch-approval-receipt.json');
    fs.writeFileSync(ticket,JSON.stringify({utc:new Date().toISOString(),approvalDigest,defect:'receipt-atomic-retry-v1',noAutomaticFallback:true})+'\n',{flag:'wx',mode:0o600,flush:true});
    const guard=fs.openSync(run,'r');try{fs.fsyncSync(guard);}finally{fs.closeSync(guard);}
    const output=path.join(run,'native-correction');
    const service='cp-optionc-'+approvalDigest.slice(0,18);
    const args=['--user','--wait','--quiet','--collect','--pipe','--unit='+service,
      '-p','MemoryMax=768M','-p','TasksMax=128','-p','RuntimeMaxSec=900','-p','KillMode=control-group',
      process.execPath,path.join(pkg,'bench/correct-live.mjs'),first,output,binary];
    const env={...process.env}; delete env.NODE_OPTIONS; delete env.NODE_PATH;
    // If the parent dies after launch, its stage intent survives. Do not auto-start or reclaim this unit.
    const p=spawnSync('/usr/bin/systemd-run',args,{cwd:pkg,env,timeout:920000,maxBuffer:2*2**20,encoding:'utf8'});
    if(p.error) return {mode:'HOLD_AMBIGUOUS_DISPATCH',selected:null,reason:'Inspect scoped unit and persistent native reservation ledger; do not retry automatically.',unit:service,requests:'unknown'};
    const result=read(path.join(output,'result.json'));
    if(result.behavior_passed!==true||p.status!==0) return {
      mode:'HOLD_NATIVE_CORRECTION',selected:null,reason:result.reason||'Audited verifier did not pass.',
      requestAccounting:{reserved:result.total_launch_reservations,remaining:result.remaining},evidence:'native-correction'};
    const source=path.join(output,'verified-candidate.py'), receipt=read(path.join(output,'verify'+result.accepted_attempt+'.json'));
    if(receipt.ok!==true||receipt.exit!==0||receipt.completed?.length!==36||
       receipt.proposal_sha256!==result.candidate_sha256||digest(source)!==result.candidate_sha256)
      throw Error('Independent verification receipt does not bind the exact accepted bytes.');
    return {mode:'LIVE_TIRION_VERIFIED_BEHAVIOR',selected:null,reason:'Candidate preserved after 36 checks; requires its own exact-revision Sonar verdict.',
      candidateDigest:result.candidate_sha256, verification:'native-correction/verify'+result.accepted_attempt+'.json',
      candidate:'native-correction/verified-candidate.py', requestAccounting:{reserved:result.total_launch_reservations,remaining:result.remaining}};
  } catch(e) { return {mode:'HOLD_NATIVE_CORRECTION',selected:null,reason:e.code?'Missing native evidence or prerequisite; inspect the reservation ledger before retrying.':e.message,requests:'inspect native ledger'}; }
}
