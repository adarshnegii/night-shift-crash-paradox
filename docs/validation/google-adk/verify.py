"""Read public comparison records, not runner exit codes. No SDK required."""
from pathlib import Path
from hashlib import sha256
from datetime import datetime
import json
import sys

HERE=Path(__file__).resolve().parent
SHA='d4d2b6c76d1d05893df0375686a74ccb2b8f8ba1'
FILES={'candidate.py':'3ef174f80d0e120e6f024f3fb73ce391b8bc706569cdc0e6a1bd9fec4fd616dc',
       'database.py':'1866a33df0291fe42fe716b1c1ea6e9348ddeec066c88e8890e015e45f9b8eb3'}
RELEASES=('2.12.0','2.14.0')
def require(condition,message):
    if not condition: raise ValueError(message)
def verify(d,release):
    require(d['adk']==release and release in RELEASES and d['candidate']==SHA
            and d['worker_sha256']==FILES and d['schema']==1, 'version or source mismatch')
    start=datetime.fromisoformat(d['started_utc']);end=datetime.fromisoformat(d['finished_utc'])
    require(start.tzinfo is not None and end.tzinfo is not None and end>=start,'invalid times')
    rows=d['trials']
    require(len(rows)==12, 'incomplete trial matrix')
    seen=set()
    for x in rows:
        mode=x['sink']; trial=x['trial']
        require(mode in ('append','guarded') and type(trial) is int and 0<=trial<=5,
                'unknown trial or sink')
        require(x['retry'] is (trial!=0),'retry setting mismatch')
        require((mode,trial) not in seen, 'duplicate trial');seen.add((mode,trial))
        calls=2 if release=='2.12.0' and trial else 1
        stored=calls if mode=='append' else 1
        expected={'build_calls':2 if trial else 1,'sink_calls':calls,
                  'adk_stored_outputs':calls,'persisted_receipts':stored}
        require(all(type(x[k]) is int and x[k]==n for k,n in expected.items())
                and x['rows_match_logical_operation'] is True,
                f'Unexpected measured result for {release} {mode} trial {trial}: not confirmed')
def main(folder):
    for filename,expected in FILES.items():
        require(sha256((HERE/'worker'/filename).read_bytes()).hexdigest()==expected,'frozen bytes changed')
    for tag in RELEASES:
        d=json.loads((Path(folder)/f'adk-{tag}.json').read_bytes());verify(d,tag)
        for mode in ('append','guarded'):
            samples=[r for r in d['trials'] if r['retry'] and r['sink']==mode]
            print(f"ADK {tag} | {mode:7} | retry sink calls {sum(x['sink_calls'] for x in samples)} | "
                  f"committed effects {sum(x['persisted_receipts'] for x in samples)} | logical jobs {len(samples)}")
    print('Both controlled releases and all four no-fault controls matched the recorded matrix.')
if __name__=='__main__':main(sys.argv[1] if len(sys.argv)>1 else HERE/'evidence')
