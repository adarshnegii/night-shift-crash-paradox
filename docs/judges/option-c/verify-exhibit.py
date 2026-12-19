"""Verify the public archived rehearsal without any network or model calls."""
import datetime
import hashlib
import json
import subprocess
import sys
from pathlib import Path

root=Path(__file__).resolve().parent
r=root/'rehearsal'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def j(p): return json.loads(p.read_text())
def need(ok,msg):
    if not ok: raise SystemExit('FAIL: '+msg)
measured={}
for line in (root/'SHA256SUMS').read_text().splitlines():
    h,n=line.split('  ',1)
    f=root/n
    need(f.resolve().is_relative_to(root) and f.is_file() and not f.is_symlink() and n not in measured and sha(f)==h,'manifest: '+n)
    measured[n]=h
need(len(measured)>80,'incomplete manifest')
w=j(r/'restart-witness.json')
need(w['signal']=='SIGKILL' and w['actualReturnCode']==-9 and w['savedFrontier']==['sonar'],'real coordinator kill record')
names=['load','investigate','plan','repair','verify','interruption','adk']
need(w['completedOnce']==names,'saved stages')
expected=['interruption-evidence.json','adk-run/adk-2.12.0.json','adk-run/adk-2.14.0.json','adk-run/verification.json']
need(set(w['preservedExpandedArtifacts'])==set(expected),'retained files')
for p in expected: need(w['preservedExpandedArtifacts'][p]==sha(r/p),'retained bytes: '+p)
trace=[json.loads(v) for v in (r/'trace.jsonl').read_text().splitlines()]
step=[v['step'] for v in trace]
for n in names+['sonar','report']:
    need(step.count(n+':start')==step.count(n+':done')==1,'repeated or incomplete: '+n)
time=lambda ts:datetime.datetime.fromisoformat(ts)
boundary=step.index('saved-boundary')
need(step.index('adk:done')<boundary<step.index('sonar:start'),'durable boundary order')
need(time(trace[boundary]['at'])<=time(w['killTimeUtc'])<time(trace[step.index('sonar:start')]['at']),'kill and resume order')
v=j(r/'verify.json')['out']
need(v['worker']=='terra' and v['pass'] is True and len(v['checks'])==8 and all(x is True for x in v['checks'].values()),'SQLite behavior')
g=j(r/'sonar.json')['out']; c=g['check']
need(g['outcome']=='REVIEW' and g['mergeAuthority'] is False and c['decision']=='REVIEW'
     and c['expected_head']=='93eec8959b138e0bf636b2d41e2de6e770d1052a'
     and c['check_id']==155897612633 and c['sonar_app']==12526
     and c['status_write'] is False and c['transport_errors']==[] and c['pr_draft'] is True
     and c['suggested_commit_status']['state']=='failure','exact live quality read, no approval')
m=j(r/'report.json')['out']
need(m==w['decisionAfterResume'] and m['decision']=='HUMAN REVIEW' and m['repairRequests']==0
     and 'HUMAN REVIEW' in (r/'Morning-Report.md').read_text(),'report decision')
resource=[row for row in trace if row['step']=='resource-sample']
need(len(resource)==m['resourceSummary']['samples']
     and max(x['peakGroupRssMiB'] for x in resource)==m['resourceSummary']['peakGroupRssMiB']
     and min(x['minimumAvailableMiB'] for x in resource)==m['resourceSummary']['minAvailableMiB'],'resource reconciliation')
for check,arg in [('kill',r/'interruption-evidence.json'),('adk',r/'adk-run')]:
    subprocess.run([sys.executable,'-IB',str(root/'experiments/optionc/evidence'/check/'verify.py'),str(arg)],check=True)
print(f'PASS: {len(measured)} hashes; seven completed stages ran once; four outputs preserved; exact live observation retained; zero model calls.')
