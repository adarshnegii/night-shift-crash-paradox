import test from 'node:test';
import assert from 'node:assert/strict';
import {prepareHandoff} from './tirion-handoff.mjs';
const source='a6c06e51831563ddfcd88ea78ee2e5aba80435af0911b0342af9f15a563243a1';
const d={pass:false,after_retry:{rows:[['a','p'],['a','p']]}};
const matching={workerDigest:source,discovery:d,rejectedDigest:'x',rejectedProbe:{checks:{before_exit_no_ack:true},before:{exists:false}},archivedVerifier:{failure:'no such table: receipts',proposal_sha256:'x',ok:false,exit:0}};
test('matching observed failure prepares an authorization-locked handoff',()=>{
 const o=prepareHandoff(matching);assert.equal(o.status,'HOLD_AUTHORIZATION_REQUIRED');assert.equal(o.launchEnabled,false);assert.equal(o.requestsReserved,0);
 assert.equal(o.historicalCorrectionInputContract['previous-verifier.json'].failure,'no such table: receipts');
});
test('mismatched rejected digest cannot supply feedback',()=>assert.equal(prepareHandoff({...matching,rejectedDigest:'different'}).historicalCorrectionInputContract,null));
test('arbitrary compatible workers are not routed into the legacy launcher',()=>assert.equal(prepareHandoff({...matching,workerDigest:'different'}).status,'HOLD_LEGACY_ADAPTER_UNSUPPORTED_WORKER'));
test('lack of observed behavior failure cannot supply any request',()=>assert.equal(prepareHandoff({...matching,discovery:{pass:true}}).status,'HOLD_NO_CONFIRMED_BEHAVIORAL_FAILURE'));
