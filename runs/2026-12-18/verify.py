"""Offline verifier for the read-only, data-minimized engineering evidence export."""
import csv, hashlib, json, re, sys
from collections import Counter
from datetime import datetime
from pathlib import Path

P=Path(__file__).resolve().parent
SHA='d4d2b6c76d1d05893df0375686a74ccb2b8f8ba1'
SOURCE='20de5ace5b298b22ed17b3e570005c9ceab4a42f9a9c5d7ebb081043b5b5d768'
RECEIPTS='847b664551d4e476b7d873502dbb6200285749c87e305bf3ee6c57a4bb4ec41b'
K=('logical_jobs','receipts','precommit_failures','postcommit_failures','concurrent_retries','conflicts_refused')
CASE=('completed_utc','start_offset_ns','end_offset_ns','seed',*K,'duration_ms','fixture_pass_steps','audit_pass_steps','checkpoint_events')
GUARD=('observed_utc','monotonic_offset_ns','boottime_offset_ns','available_ram_kib','free_disk_bytes')
def ck(v, reason):
 if not v: raise ValueError(reason)
def dt(v):
 ck(isinstance(v,str) and re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z',v),'invalid UTC')
 return datetime.fromisoformat(v.replace('Z','+00:00'))
def records(root,name,fields):
 with (root/name).open(newline='',encoding='ascii') as f:
  rd=csv.DictReader(f);ck(tuple(rd.fieldnames)==fields,'unexpected fields')
  for r in rd:
   ck(len(r)==len(fields),'malformed record')
   for k in fields[1:]:
    ck(isinstance(r[k],str) and re.fullmatch('[0-9]{1,16}',r[k]) is not None,k)
    r[k]=int(r[k])
   yield r
def audit(root=P):
 m=json.loads((root/'entry.json').read_text());ck(m['schema']=='crash-paradox.sanitized-sponsor-run.v1','schema')
 ck(m['candidate_sha']==SHA and m['original_ledger_sha256']==SOURCE,'source pin')
 ck(m['provider_calls_during_entry']==0,'provider scope')
 ck(m['sonar_check_id']==154985070809 and m['public_check_app_id']==12526,'Sonar pin')
 q=m['measurement'];awake=int(q['observedAwakeNs']); ck(awake>=21600*10**9 and int(q['activeCaseNs'])+int(q['otherAwakeNs'])==awake,'awake time')
 b={k:dt(v) for k,v in m['bounds'].items()}; st=b['soak_start']; en=b['soak_finish']
 ck(b['sonar_start']<=st and st<=b['sonar_finish']<=en and (en-st).total_seconds()>=21600,'time bounds')
 order=('seed',*K,'duration_ms','result');ck(tuple(m['fixed_order_receipt_keys'])==order,'field sequence')
 chain=hashlib.sha256(); totals=Counter();wins=[0]*24;seedset=set(); intervals=[];last=0;last_utc=st; max_between=0
 for r in records(root,'cases.csv',CASE):
  t=dt(r['completed_utc']);a=r['start_offset_ns'];z=r['end_offset_ns'];seed=r['seed'];jobs=r[K[0]]
  ck(last<=a<=z<=awake and a<21600*10**9 and last_utc<=t<=en,'case interval')
  ck(abs((t-st).total_seconds()-z/1e9)<10,'wall/monotonic discrepancy')
  ck(seed not in seedset and 0<=seed<=99999,'seed')
  ck(r['fixture_pass_steps']==r['audit_pass_steps']==1 and r['checkpoint_events']>0,'Omega steps')
  ck(3<=jobs==r['receipts']<=8 and 1<=r['precommit_failures'] and 1<=r['postcommit_failures'] and r['precommit_failures']+r['postcommit_failures']<=jobs and jobs<r['concurrent_retries']<=2*jobs and r['conflicts_refused']==2,'behavior')
  seedset.add(seed);totals.update({k:r[k] for k in K});wins[a//(900*10**9)]+=1;max_between=max(max_between,a-last);last=z;last_utc=t
  v={k:(r[k] if k!='result' else 'PASS') for k in order}
  chain.update(hashlib.sha256(json.dumps(v,separators=(',',':')).encode()).digest())
 ck(RECEIPTS==m['receipt_chain_sha256']==chain.hexdigest(),'receipt-chain mismatch')
 ck(len(seedset)==m['case_count']==m['distinct_omega_runs']==m['distinct_terminal_checkpoints'],'case identities')
 ck(totals==m['counts'] and wins==m['buckets'] and all(wins),'window/counter reconciliation')
 last=0;last_utc=st;maxgap=0;n=0;ck(1048576<=q['minimumRamKiB'] and 5*2**30<=q['minimumDiskBytes'],'recorded resource floors')
 for r in records(root,'guards.csv',GUARD):
  g=r['monotonic_offset_ns'];t=dt(r['observed_utc'])
  ck(last<=g<=awake and g-last<=30e9 and last_utc<=t<=en,'guard gap')
  ck(-1e9<=r['boottime_offset_ns']-g<=2e9,'suspend')
  ck(r['available_ram_kib']>=q['minimumRamKiB'] and r['free_disk_bytes']>=q['minimumDiskBytes'],'resource floor')
  ck(abs((t-st).total_seconds()-g/1e9)<10,'guard wall/monotonic clocks')
  maxgap=max(maxgap,g-last);last=g;last_utc=t;n+=1
 ck(n==m['guard_count'] and last==awake,'terminal guard')
 return f'{len(seedset):,} verified cases; {totals["receipts"]:,} receipts for {totals["logical_jobs"]:,} jobs; 24/24 windows ({min(wins)}–{max(wins)} cases each); {n:,} guard samples; maximum guard gap {maxgap/1e9:.3f} s; maximum gap between completed/next started cases {max_between/1e9:.3f} s; {awake/1e9:.3f} awake seconds. Historical fixture evidence only; not a merge verdict.'
if __name__=='__main__':
 try: print('PASS:',audit())
 except (OSError,ValueError,KeyError,TypeError) as e:
  print('HOLD:',str(e),file=sys.stderr);sys.exit(1)
