"""Local sidecars for probe.mjs. All DBs/logs belong to this invocation."""
from pathlib import Path
from collections import Counter
from tempfile import TemporaryDirectory
import json, os, signal, sqlite3, sys, time, subprocess

def worker(name):
    if name not in ("baseline","candidate"): raise ValueError(name)
    with TemporaryDirectory(prefix="paradox-omega-cert-") as td:
        db = Path(td)/"receipts.db"
        binary = "candidate.py" if name=="candidate" else "fixture.py"
        def run(job,fault):
            args=[sys.executable,"-B",binary,str(db),job]
            if name=="candidate": args.append("same-payload")
            if fault: args.append("--after" if name=="candidate" else "--crash")
            return subprocess.run(args,env={"PATH":os.environ["PATH"],"TMPDIR":td,"HOME":td},capture_output=True,text=True,timeout=8)
        receipts=[run("A",True),run("A",False),run("B",False)]
        conn=sqlite3.connect(f"file:{db}?mode=ro",uri=True)
        try: rows=dict(conn.execute("select job_id,count(*) from receipts group by job_id").fetchall())
        finally: conn.close()
        assert set(rows)=={"A","B"}
        return dict(A=rows["A"],B=rows["B"],exits=[r.returncode for r in receipts],acks=[r.stdout=="ACK\n" for r in receipts])
def restart():
    with TemporaryDirectory(prefix="paradox-public-resume-") as td:
        p=Path(td); env={k:os.environ[k] for k in ["PATH","LANG"] if k in os.environ}
        env["HOME"]=str(p); env["TMPDIR"]=td
        cmd=["node","omega-drill.mjs"]
        with (p/"progress").open("w") as f:
            child=subprocess.Popen([*cmd,"start",td],env=env,stdout=f,stderr=f)
            try:
                end=time.monotonic()+40
                while "CHECKPOINT_READY" not in (p/"progress").read_text():
                    if child.poll() is not None or time.monotonic()>end: raise RuntimeError("checkpoint not observed")
                    time.sleep(.025)
                pre=json.loads((p/"checkpoint.json").read_text())["checkpoint"]
                assert pre["nextNodeIds"]==["verify"]
                before=[json.loads(x) for x in (p/"effects.jsonl").read_text().splitlines()]
                assert [r["node"] for r in before]==["investigate"]
                child.kill(); assert child.wait(5)==-signal.SIGKILL
            finally:
                if child.poll() is None: child.kill(); child.wait(5)
        resumed=subprocess.run([*cmd,"resume",td],capture_output=True,env=env,text=True,timeout=45,check=True)
        result=json.loads(resumed.stdout.strip().splitlines()[-1])
        rows=[json.loads(x) for x in (p/"effects.jsonl").read_text().splitlines()]
        assert result["status"]=="succeeded" and len(rows)==2 and rows[0]==before[0]
        assert [r["node"] for r in rows]==["investigate","verify"]
        assert rows[0]["caseId"]==rows[1]["caseId"] and rows[0]["evidenceId"]==rows[1]["evidenceId"]
        return dict(kill="SIGKILL",savedFrontier=pre["nextNodeIds"],resumeStatus=result["status"],effectsBefore=[r["node"] for r in before],effectsAfter=[r["node"] for r in rows],sameEvidenceId=True)
if __name__=="__main__":
    mode=sys.argv[1]
    if mode=="certificate": result=worker(sys.argv[2])
    elif mode=="restart": result=restart()
    else: raise ValueError(mode)
    print(json.dumps(result))
