"""Independent invariants for historical-release crossover and fault controls."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import sys

ROOT=Path(__file__).resolve().parent
PINS={'frozen':('d4d2b6c76d1d05893df0375686a74ccb2b8f8ba1','3ef174f80d0e120e6f024f3fb73ce391b8bc706569cdc0e6a1bd9fec4fd616dc'),
      'terra':('93eec8959b138e0bf636b2d41e2de6e770d1052a','75f2a578f624c4b4b052eec7aa261e2a44ef9e76198d8791f2194d32e332eccd')}
DATABASE='1866a33df0291fe42fe716b1c1ea6e9348ddeec066c88e8890e015e45f9b8eb3'
SINKS=('append','frozen','terra')
JOB=['job-A','artifact']
OTHER=['job-B','artifact']
CONTROL=('fresh-precommit','commit-ack-lost','identical-retry','identical-retry-before-flag','conflicting-retry','distinct-job')

def require(ok, msg):
    if not ok: raise SystemExit('FAIL: '+msg)

for lane,(revision,candidate) in PINS.items():
    for f,h in (('candidate.py',candidate),('database.py',DATABASE)):
        require(sha256((ROOT/'workers'/lane/f).read_bytes()).hexdigest()==h,f'pinned bytes {lane}/{f}')
folder=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'evidence'
all_reports=[]
for rel in ('2.12.0','2.14.0'):
    o=json.loads((folder/f'adk-{rel}.json').read_text())
    require(o['schema']==2 and o['adk']==rel,'schema/release')
    require(o['candidates']=={k:v[0] for k,v in PINS.items()},'revision pins')
    require(o['worker_sha256']=={k:{'candidate.py':v[1],'database.py':DATABASE} for k,v in PINS.items()},'hash pins')
    trials=o['trials']
    require(Counter((t['sink'],t['trial']) for t in trials)==Counter((s,i) for s in SINKS for i in range(6)),f'{rel} trial matrix')
    for t in trials:
        s=t['sink']; i=t['trial']; retry=i>0
        callbacks=2 if retry and rel=='2.12.0' else 1
        receipts=callbacks if s=='append' else 1
        require(t['retry'] is retry and t['build_calls']==(2 if retry else 1) and t['sink_calls']==callbacks and t['adk_stored_outputs']==callbacks and t['persisted_receipts']==receipts and t['rows_after_reopen']==[JOB]*receipts and t['elapsed_seconds']>0,f'{rel} {s} trial {i}')
    controls=o['worker_fault_controls']
    require(sorted(t['sink'] for t in controls)==['frozen','terra'],f'{rel} control matrix')
    for t in controls:
        cases=t['cases']; lane=t['sink']
        require(tuple(x['case'] for x in cases)==CONTROL,f'{rel} {lane} control order')
        for row,code,ack,expected in zip(cases,(75,75,0,0,65,0),('', '', 'ACK\n','ACK\n','','ACK\n'),([],[JOB],[JOB],[JOB],[JOB],[JOB,OTHER]),strict=True):
            require(row['exit_code']==code and row['stdout']==ack and row['stderr_empty'] is True and row['rows_after_reopen']==expected,f'{rel} {lane} {row["case"]}')
    details=[]
    for s in SINKS:
        rows=[t for t in trials if t['retry'] and t['sink']==s]
        callbacks=sum(t['sink_calls'] for t in rows); receipts=sum(t['persisted_receipts'] for t in rows)
        details.append({'sink':s,'logical_jobs':len(rows),'callback_calls':callbacks,'persisted_receipts':receipts,
                        'duplicate_receipts':receipts-len(rows),'trial_wall_median_ms':round(1000*median(t['elapsed_seconds'] for t in rows),2)})
    all_reports.append({'adk':rel,'trials':len(trials),'worker_fault_invocations':sum(len(t['cases']) for t in controls),
                        'measurement':o['measurement'],'totals':details})
print(json.dumps({'result':'PASS','reports':all_reports},indent=2))
