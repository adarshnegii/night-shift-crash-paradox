"""Test the real Omega dispatch intent while a deterministic local receiver is in flight."""
import datetime
import hashlib
import json
import os
import signal
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

os.umask(0o077)
here=Path(__file__).resolve().parent
root=Path(sys.argv[1]).absolute()
if root.exists():
    raise SystemExit("use an unused run directory")
argv=["node",str(here/"run.mjs")]
def check(test,msg):
    if not test: raise RuntimeError(msg)
def wait_file(path,seconds):
    end=time.monotonic()+seconds
    while not path.exists():
        if time.monotonic()>end: raise RuntimeError("timeout waiting for "+path.name)
        time.sleep(.025)
    return json.loads(path.read_text())
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def resume():return subprocess.Popen(argv+["resume",str(root),"/bin/false","--local-dispatch-boundary"],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
def result(child):
    out,err=child.communicate(timeout=12)
    try: data=json.loads(out)
    except ValueError as ex: raise RuntimeError(f"resume did not emit JSON: exit={child.returncode}; stderr={err[-1500:]}") from ex
    check(child.returncode==3 and data["decision"]=="HOLD" and "incomplete delegate1" in data["reason"] and not data["mergeAuthority"],"resume did not HOLD")
    return data
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
transport=root/"offline-transport"
with subprocess.Popen(argv+["start",str(root),"/bin/false","--local-dispatch-boundary"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL) as active:
    try:
        accepted=wait_file(transport/"accepted.json",16)
        saved={name:digest(root/name) for name in ["investigate.json","preflight.json","delegate1.intent","checkpoint.json","offline-transport/reserved.json","offline-transport/accepted.json"]}
        check(not (transport/"finished.json").exists() and not (root/"delegate1.json").exists(),"not in flight")
        kill=now(); active.send_signal(signal.SIGKILL)
        check(active.wait(timeout=5)==-9,"not SIGKILL")
        one,two=resume(),resume()
        holds=[result(one),result(two)]
        check(not (transport/"finished.json").exists(),"receiver completed too soon")
        (transport/"release").touch(exist_ok=False)
        fin=wait_file(transport/"finished.json",4)
        holds.append(result(resume()))
    finally:
        if active.poll() is None:
            active.kill(); active.wait(timeout=4)
        if transport.is_dir(): (transport/"release").touch(exist_ok=True)
check(accepted["operation"]==fin["operation"] and fin["modelCalls"]==0,"identity or scope mismatch")
conn=sqlite3.connect((transport/"TEST-ONLY.sqlite3").as_uri()+"?mode=ro",uri=True)
try: res=conn.execute("select count(*),sum(request_bound) from reservations").fetchone()
finally: conn.close()
check(res==(1,1),"invalid local reservations")
check(all(digest(root/k)==v for k,v in saved.items()),"previous durable evidence changed")
events=[json.loads(x)["step"] for x in (root/"events.jsonl").read_text().splitlines()]
check(events==["investigate:start","investigate:done","preflight:start","preflight:done","delegate1:start"],"stages were repeated")
check(all(not (root/k).exists() for k in ["delegate1.json","delegate2.intent","report.json","candidate.py","attempt-1"]),"incorrect admission or repeat")
w={"scope":"Offline test transport only; no Tirion or provider inference or real budget access.","coordinator":"actual Omega","coordinatorSignal":"SIGKILL","coordinatorReturnCode":-9,"killUTC":kill,"acceptedByLocalReceiver":True,"unfinishedAtKill":True,"concurrentResumes":2,"afterCompletionResumes":1,"resumeDecisions":holds,"localTestReservations":1,"realRepairReservationsConsumed":0,"realModelCalls":0,"stages":events,"durableHashes":saved,"finished":fin,"reviewDecision":"HOLD"}
with (root/"dispatch-witness.json").open("x") as f:json.dump(w,f,indent=2)
print(json.dumps(w))
