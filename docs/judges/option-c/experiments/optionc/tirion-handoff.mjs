// Typed, approval-locked producer for the existing bounded Tirion interface.
// This module cannot spawn processes, reserve launches, or write provider/Git state.
const legacyBaseline='a6c06e51831563ddfcd88ea78ee2e5aba80435af0911b0342af9f15a563243a1';
export function prepareHandoff({workerDigest, discovery, rejectedDigest, rejectedProbe, archivedVerifier}) {
 if(discovery.pass!==false || !Array.isArray(discovery.after_retry?.rows))
   return {status:'HOLD_NO_CONFIRMED_BEHAVIORAL_FAILURE',launchEnabled:false};
 const exactLegacy=workerDigest===legacyBaseline && discovery.after_retry.rows.length===2;
 const matchingRejection=exactLegacy && typeof rejectedDigest==='string' &&
   rejectedProbe?.checks?.before_exit_no_ack===true && rejectedProbe.before?.exists===false &&
   archivedVerifier?.failure==='no such table: receipts' &&
   archivedVerifier.proposal_sha256===rejectedDigest && archivedVerifier.ok===false && archivedVerifier.exit===0;
 return {
   status:exactLegacy?'HOLD_AUTHORIZATION_REQUIRED':'HOLD_LEGACY_ADAPTER_UNSUPPORTED_WORKER',
   launchEnabled:false,requestsReserved:0,
   backend:'Existing bounded Tirion launcher (live-launch.py); no callable transport in this build',
   workerDigest,
   initialInputContract:exactLegacy?{
     'source.py':{sha256:workerDigest,location:'bundled immutable source'},
     'diagnose.json':{reproduced:true,failure:'Commit/lost reply followed by identical retry persisted two receipts in SQLite.'}
   }:null,
   historicalCorrectionInputContract:matchingRejection?{
     'previous-proposal.py':{sha256:rejectedDigest,location:'bundled historical rejection'},
     'previous-verifier.json':archivedVerifier, provenance:'Historical verifier record; fresh probe reproduced the same missing-table finding'
   }:null,
   next:exactLegacy?'Do not dispatch. A real new attempt requires explicit approval and a separately bound reservation and isolation check.':'Extend the dispatcher only after the new worker has a trusted contract, verifier and approval.',
 };
}
