"""Trusted bounded supervisor for native SQLite process termination tests."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import selectors
import signal
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Barrier

HERE=Path(__file__).resolve().parent
PINS={
    "frozen":["d4d2b6c76d1d05893df0375686a74ccb2b8f8ba1","3ef174f80d0e120e6f024f3fb73ce391b8bc706569cdc0e6a1bd9fec4fd616dc"],
    "terra":["93eec8959b138e0bf636b2d41e2de6e770d1052a","75f2a578f624c4b4b052eec7aa261e2a44ef9e76198d8791f2194d32e332eccd"],
}
DB_HASH="1866a33df0291fe42fe716b1c1ea6e9348ddeec066c88e8890e015e45f9b8eb3"
REPEATS=5
DB="effects.db"
BASE=["control","keep"]
A=["A","correct"]
B=["B","distinct"]
def require(v, msg):
    if not v: raise RuntimeError(msg)
def stamp(): return datetime.now(timezone.utc).isoformat()
def hash_file(p): return sha256(p.read_bytes()).hexdigest()
def assert_pins():
    for lane,(_,digest) in PINS.items():
        folder=HERE/"workers"/lane
        require(hash_file(folder/"candidate.py")==digest and hash_file(folder/"database.py")==DB_HASH,"Worker pin mismatch")
def rows(d):
    # Distinct original stdlib SQLite connection, not the worker's patched connection.
    with sqlite3.connect((d/DB).as_uri()+"?mode=ro",uri=True,timeout=2) as c:
        return [list(r) for r in c.execute("SELECT job_id,payload FROM receipts ORDER BY job_id")]
def validate(d):
    with sqlite3.connect((d/DB).as_uri()+"?mode=ro",uri=True,timeout=2) as c:
        return [v[0] for v in c.execute("PRAGMA integrity_check")]
def command(d,lane,job,payload,mode="direct",flags=()):
    worker=HERE/"workers"/lane/"candidate.py"
    common=[sys.executable,"-EB" if mode=="direct" else "-IB"]
    return common+([str(worker),DB,job,payload,*flags] if mode=="direct" else
                  [str(HERE/"after_insert_probe.py"),str(worker),str(d/"writer-witness.json"),DB,job,payload,mode])
def env(d): return {"PATH":"/usr/bin:/bin","LANG":"C.UTF-8","TMPDIR":str(d)}
def effect(d,lane,job,payload,mode="direct",flags=()):
    p=subprocess.run(command(d,lane,job,payload,mode,flags),cwd=d,env=env(d),timeout=8,capture_output=True,text=True)
    return {"exit":p.returncode,"stdout":p.stdout,"stderr_empty":not p.stderr}
def outcome(exit, ack=False):
    return {"exit":exit,"stdout":"ACK\n" if ack else "","stderr_empty":True}
def kill_at_insert(d,lane):
    cmd=command(d,lane,*A,"armed")
    child=subprocess.Popen(cmd,cwd=d,env=env(d),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    try:
        with selectors.DefaultSelector() as sel:
            sel.register(child.stdout,selectors.EVENT_READ)
            require(sel.select(8),"fault barrier timed out")
            require(child.stdout.readline()=="AFTER_INSERT_BEFORE_COMMIT\n","unexpected barrier line")
        proof=json.loads((d/"writer-witness.json").read_text())
        require(proof["writer_rows"]==[A] and proof["writer_in_transaction"] and proof["insert_rowcount"]==1,"writer did not show expected fresh insert")
        before=rows(d); checked=stamp()
        require(before==[BASE] and child.poll() is None,"uncommitted row visible or child not alive")
        killed=stamp()
        os.kill(child.pid,signal.SIGKILL)
        require(child.wait(timeout=8)==-signal.SIGKILL,"not reaped as SIGKILL")
        confirmed=stamp()
        require(child.stdout.read()=="" and child.stderr.read()=="","worker ACK or diagnostics after barrier")
        after=rows(d); reopened=stamp()
        require(after==[BASE] and validate(d)==["ok"],"killed transaction leaked row or corrupted DB")
        return {"writer_witness":proof,"independent_rows_during_pause":before,"during_pause_at":checked,
                "signal":"SIGKILL","signal_at":killed,"reaped_at":confirmed,"returncode":child.returncode,
                "worker_ack_seen":False,"independent_rows_after_kill":after,"after_kill_at":reopened,
                "integrity_after_kill":["ok"]}
    finally:
        if child.poll() is None:
            child.kill(); child.wait(timeout=8)
        for f in (child.stdin,child.stdout,child.stderr):f.close()

def synchronized(d,lane,payloads):
    gate=Barrier(len(payloads),timeout=5)
    def together(payload):
        gate.wait()
        return {"payload":payload,**effect(d,lane,A[0],payload)}
    with ThreadPoolExecutor(max_workers=len(payloads)) as pool:
        return list(pool.map(together,payloads))

def one(d,lane,repeat):
    d.mkdir(mode=0o700)
    require(effect(d,lane,*BASE)==outcome(0,True),"seed failed")
    witness=kill_at_insert(d,lane)
    # No conflicting request races to define the first value: all six simultaneous
    # initial retries carry the intended payload. The separate mixed group races
    # against that persisted value and verifies conflict semantics deterministically.
    identical=[{k:v for k,v in r.items() if k!="payload"} for r in synchronized(d,lane,[A[1]]*6)]
    require(identical==[outcome(0,True)]*6 and rows(d)==[A,BASE],"initial concurrent same-payload retries failed")
    row_after_identical=rows(d)
    mixed_payloads=[A[1],"conflict-A",A[1],"conflict-B",A[1],"conflict-C"]
    mixed=synchronized(d,lane,mixed_payloads)
    for r in mixed:
        expected=outcome(0,True) if r["payload"]==A[1] else outcome(65)
        require({k:v for k,v in r.items() if k!="payload"}==expected,"concurrent conflict/ACK mismatch")
    require(rows(d)==[A,BASE],"concurrent conflict changed persisted payload")
    row_after_mixed=rows(d)
    distinct=effect(d,lane,*B)
    final=rows(d); integrity=validate(d)
    require(distinct==outcome(0,True) and final==[A,B,BASE] and integrity==["ok"],"distinct job or integrity mismatch")
    return {"lane":lane,"trial":repeat,"fault":witness,"simultaneous_identical_retries":identical,
            "rows_after_identical":row_after_identical,"simultaneous_mixed_retries":mixed,
            "rows_after_mixed":row_after_mixed,"distinct":distinct,"final_rows":final,"final_integrity":integrity}

def run():
    assert_pins()
    result={"kind":"actual local SIGKILL after executed INSERT, before COMMIT; separate historical qualification unaffected",
            "started_utc":stamp(),"platform":platform.system(),"python":platform.python_version(),"sqlite":sqlite3.sqlite_version,
            "pins":PINS,"database_helper_sha256":DB_HASH,"trials":[],"controls":[]}
    with TemporaryDirectory(prefix="cp-p5-") as base:
        root=Path(base)
        for lane in PINS:
            d=root/f"{lane}-control"; d.mkdir(mode=0o700)
            v=effect(d,lane,*A,"disarmed")
            require(v==outcome(0,True) and rows(d)==[A],"disarmed adapter control must preserve normal worker")
            result["controls"].append({"lane":lane,"disarmed_adapter":v,"rows":rows(d),"integrity":validate(d)})
        for i in range(REPEATS):
            for lane in (list(PINS) if i%2==0 else list(PINS)[::-1]):
                result["trials"].append(one(root/f"{lane}-{i}",lane,i))
    assert_pins()
    result["finished_utc"]=stamp()
    return result
if __name__=="__main__":
    os.umask(0o077)
    print(json.dumps(run(),indent=2))
