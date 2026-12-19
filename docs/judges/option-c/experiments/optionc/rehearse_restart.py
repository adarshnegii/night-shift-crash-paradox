"""Terminate only this rehearsal's disposable coordinator after its saved boundary."""
import datetime, hashlib, json, os, selectors, signal, subprocess, sys
from pathlib import Path

here = Path(__file__).resolve().parent
run = Path(sys.argv[1]).resolve()
opts = sys.argv[2:]
node = ['node', str(here/'workflow.mjs')]
def utc(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
with subprocess.Popen(node+['start','terra',str(run),'--boundary',*opts], stdout=subprocess.PIPE, text=True) as proc:
    try:
        with selectors.DefaultSelector() as s:
            s.register(proc.stdout,selectors.EVENT_READ)
            if not s.select(190) or proc.stdout.readline().strip() != 'CHECKPOINT_READY':
                raise RuntimeError('Coordinator did not reach review frontier')
        c=run/'checkpoint.json'
        checkpoint=json.loads(c.read_text()); assert checkpoint['nextNodeIds']==['sonar']
        complete = ['load','investigate','plan','repair','verify','interruption','adk']
        before={x: digest(run/(x+'.json')) for x in complete}
        artifacts={n:digest(run/n) for n in ('interruption-evidence.json','adk-run/adk-2.12.0.json','adk-run/adk-2.14.0.json','adk-run/verification.json') if (run/n).is_file()}
        if '--expanded' in opts:
            assert len(artifacts)==4, 'expanded workflow did not finish all fresh artifacts'
        target=digest(c)
        killed=utc()
        proc.send_signal(signal.SIGKILL)
        assert proc.wait(timeout=5)==-signal.SIGKILL
    finally:
        if proc.poll() is None: proc.terminate()
subprocess.run(node+['resume','terra',str(run),*opts],check=True,timeout=75)
assert all(digest(run/(n+'.json'))==h for n,h in before.items())
records=[json.loads(x) for x in (run/'trace.jsonl').read_text().splitlines()]
assert all(sum(v['step']==n+':start' for v in records)==1 for n in complete+['sonar','report'])
assert all(digest(run/n)==h for n,h in artifacts.items())
result=json.loads((run/'report.json').read_text())['out']
out={'killTimeUtc':killed,'signal':'SIGKILL','actualReturnCode':-signal.SIGKILL,
     'checkpointAtKill':target,'savedFrontier':['sonar'],'completedOnce':complete,'preservedExpandedArtifacts':artifacts,
     'decisionAfterResume':result,'at':utc()}
with (run/'restart-witness.json').open('x') as f:
    json.dump(out,f,indent=2);f.flush();os.fsync(f.fileno())
print(json.dumps(out))
