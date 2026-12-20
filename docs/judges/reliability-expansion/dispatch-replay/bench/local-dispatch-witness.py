"""Offline receiver boundary instrument. Fixed local subprocess, no network or model."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
def event(directory, name, body):
    tmp=directory/(name+".new")
    with tmp.open("x",encoding="utf8") as f:
        json.dump(body,f,sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    os.link(tmp,directory/name)
    tmp.unlink()
    fd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY)
    try: os.fsync(fd)
    finally: os.close(fd)

def receiver(directory, op):
    event(directory,"accepted.json",{"operation":op,"result":None,"provider":"LOCAL_TEST_RECEIVER","at_ns":time.time_ns()})
    until=time.monotonic()+18
    while not (directory/"release").exists():
        if time.monotonic()>until: return 3
        time.sleep(.02)
    event(directory,"finished.json",{"operation":op,"outcome":"control-completed","modelCalls":0,"at_ns":time.time_ns()})
    return 0

def main():
    if len(sys.argv)==4 and sys.argv[1]=="receiver":
        return receiver(Path(sys.argv[2]),sys.argv[3])
    run=Path(sys.argv[1])
    plan=sys.argv[2]
    cfg=json.loads((run/"plan.json").read_text())
    if cfg["live"] is not False or cfg["plan"]!=plan or json.loads((run/"delegate1.intent").read_text())["plan"]!=plan:
        raise RuntimeError("local drill plan mismatch")
    folder=run/"offline-transport"
    folder.mkdir(mode=0o700,exist_ok=False)
    budget=runpy.run_path(str(HERE/"request-budget.py"))
    op=hashlib.sha256(("offline-dispatch:"+plan).encode()).hexdigest()
    conn=budget["db_open"](folder/"TEST-ONLY.sqlite3",True)
    try: reservation=budget["reserve"](conn,"LOCAL-no-model",op,1)
    finally: conn.close()
    event(folder,"reserved.json",{"operation":op,"testLedger":True,"reserved":reservation["reserved"],"at_ns":time.time_ns()})
    result=subprocess.run([sys.executable,"-IB",str(HERE/"local-dispatch-witness.py"),"receiver",str(folder),op],
                          cwd=folder,env={"PATH":"/usr/bin:/bin","LANG":"C"},timeout=21)
    return result.returncode

if __name__=="__main__":
    raise SystemExit(main())
