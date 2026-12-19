import datetime
import hashlib
import json
import os
from pathlib import Path
import selectors
import signal
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
os.umask(0o077)
now = lambda: datetime.datetime.now(datetime.timezone.utc).isoformat()
env = {"PATH": "/usr/bin:/bin", "HOME": "/nonexistent",
       "LANG": "C.UTF-8"}
def h(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def save(path, obj):
    with path.open("x") as f:
        json.dump(obj,f,indent=2)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    fd=os.open(path.parent,os.O_DIRECTORY)
    try: os.fsync(fd)
    finally: os.close(fd)
def load(path): return json.loads(path.read_text())
if sys.argv[1:]:
    raise SystemExit("Usage: replay/verify-restart.py")
node = shutil.which("node")
assert node, "Node not available"
run = Path(tempfile.mkdtemp(prefix="private-run-",dir=None))
print(run,flush=True)
cmd = [node,str(ROOT/"coordinator.mjs")]
with (run/"start-stderr.log").open("x") as err:
    proc=subprocess.Popen(cmd+["start",str(run)],stdout=subprocess.PIPE,stderr=err,env=env, text=True)
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(proc.stdout,selectors.EVENT_READ)
            assert selector.select(15), "Omega failed to reach checkpoint"
            assert proc.stdout.readline().strip()=="CHECKPOINT_READY", "Unexpected coordinator output"
        ck=run/"pre-kill.checkpoint.json"
        assert load(ck)["nextNodeIds"]==["quality"]
        assert not (run/"quality.json").exists()
        ids={p.name:{"sha256":h(p),"inode":p.stat().st_ino,"mtime_ns":p.stat().st_mtime_ns}
             for p in [run/"saved-proposal.py",run/"prior-verification.json",run/"capture.json"]}
        killed=now()
        os.kill(proc.pid,signal.SIGKILL)
        assert proc.wait(timeout=5)==-9
        save(run/"kill-witness.json",{"at":killed,"reapedAt":now(),"pid":proc.pid,"signal":"SIGKILL","returncode":proc.returncode,"checkpointSha256":h(ck),"completedArtifactsBeforeKill":ids})
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)
with (run/"resume-output.log").open("x") as out:
    subprocess.run(cmd+["resume",str(run)],env=env,stdout=out,stderr=out,timeout=60,check=True)
records=[json.loads(line) for line in (run/"coordinator.jsonl").read_text().splitlines()]
assert [x["stage"] for x in records].count("capture:started")==1
assert [x["stage"] for x in records].count("quality:started")==1
for field in ["capture:started","coordinator:resume","quality:started"]:
    assert len({x["pid"] for x in records if x["stage"]==field})==1
assert next(x["pid"] for x in records if x["stage"]=="quality:started")!=proc.pid
for name, expected in ids.items():
    p=run/name
    assert expected=={"sha256":h(p),"inode":p.stat().st_ino,"mtime_ns":p.stat().st_mtime_ns}, name
out=load(run/"workflow-result.json")
assert out["decision"]["decision"] == "REVIEW", out
with (run/"synthetic-hold-results.json").open("x") as fixtures:
    subprocess.run([node,str(ROOT/"courtroom-fixtures.mjs"),str(run)],env=env,stdout=fixtures,timeout=15,check=True)
save(run/"assertions.json",{"at":now(),"mode":"actual SIGKILL and resume; archived gate replay","liveModelRequests":0,"captureExecutions":1,"qualityExecutions":1,"preservedCompletedArtifacts":list(ids),"fixtureCases":len(load(run/"synthetic-hold-results.json")["results"]),"decision":out["decision"]})
print(json.dumps(load(run/"assertions.json"),indent=2))
