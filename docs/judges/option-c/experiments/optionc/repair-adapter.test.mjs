import assert from 'node:assert/strict';
import {test} from 'node:test';
import {mkdtempSync, writeFileSync, rmSync, chmodSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {repairAdmission,launchApprovedCorrection} from './repair-adapter.mjs';
const base={requested:true,profile:'original',observed:{reproduced:true,after_retry:{rows:[['A'],['A']]}},env:{}};
test('default and replay never admit',()=>{
 assert.equal(repairAdmission({...base,requested:false}).mode,'HOLD_AUTHORIZATION_REQUIRED');
 assert.equal(repairAdmission({...base,replay:true}).mode,'HOLD_UNSUPPORTED_REPAIR');
});
test('different worker or no observed duplicate is refused',()=>{
 assert.equal(repairAdmission({...base,profile:'terra'}).mode,'HOLD_UNSUPPORTED_REPAIR');
 assert.equal(repairAdmission({...base,observed:{reproduced:true}}).mode,'HOLD_UNSUPPORTED_REPAIR');
});
test('absent operator paths leave authorization locked',()=>assert.equal(repairAdmission(base).mode,'HOLD_AUTHORIZATION_REQUIRED'));
test('expired, unsafe and scoped approval inputs; package mismatch prevents execution',()=>{
 const d=mkdtempSync(join(tmpdir(),'optionc-approval-test-'));
 try {
   const approval=join(d,'approval');
   const args={...base,now:0,env:{OPTIONC_APPROVAL:approval,OPTIONC_CORRECTION_PACKAGE:d,OPTIONC_FIRST_REJECTION:d,OPTIONC_TIRION_BINARY:d}};
   const a={action:'approve-one-optionc-correction-session',defect:'receipt-atomic-retry-v1',model:'gpt-6.1-terra',reasoning:'medium',expiresUtc:new Date(360000).toISOString()};
   writeFileSync(approval,JSON.stringify(a),{mode:0o644});
   assert.equal(repairAdmission(args).mode,'HOLD_AUTHORIZATION_REQUIRED');
   chmodSync(approval,0o600);
   assert.equal(repairAdmission({...args,now:400000}).mode,'HOLD_AUTHORIZATION_REQUIRED');
   const admitted=repairAdmission(args);
   assert.equal(admitted.mode,'ADMITTED');
   writeFileSync(join(d,'SHA256SUMS'),'wrong');
   assert.match(launchApprovedCorrection(admitted,d).reason,/manifest differs/);
 } finally { rmSync(d,{recursive:true}); }
});
