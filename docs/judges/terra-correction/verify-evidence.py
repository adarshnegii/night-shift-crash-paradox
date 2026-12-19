"""Dependency-free offline evidence validator. Never requests a model."""
from hashlib import sha256
from datetime import datetime
from pathlib import Path
import argparse
import json
import re
import subprocess
import sys

ROOT=Path(__file__).resolve().parent
def require(ok,msg):
    if not ok: raise ValueError(msg)
def h(path):return sha256(path.read_bytes()).hexdigest()
def j(path):return json.loads(path.read_text())

TARGET="93eec8959b138e0bf636b2d41e2de6e770d1052a"
PINS={
    "original":"a6c06e51831563ddfcd88ea78ee2e5aba80435af0911b0342af9f15a563243a1",
    "rejected":"d5505ba914bc439a7f555844c11bf6c87c5661040b349bb4066a293b4e823c2c",
    "accepted":"75f2a578f624c4b4b052eec7aa261e2a44ef9e76198d8791f2194d32e332eccd",
}
BASE_CHECKS=["missing payload","unknown fault","precommit","postcommit",
 "flag as payload","same content different ID","conflict",*[f"concurrent {i}" for i in range(6)],
 "existing identical with --before","existing identical with --after","existing conflict with --before",
 "existing conflict with --after",*[f"mixed concurrent retry {i}" for i in range(4)]]
CHECKS=BASE_CHECKS+10*["ADK 2.12.0 trace"]+5*["ADK 2.14.0 trace"]

def verify(root):
    root=Path(root).resolve()
    manifest={}
    for line in (root/"SHA256SUMS").read_text().splitlines():
        value,name=line.split("  ",1); p=Path(name)
        require(re.fullmatch("[0-9a-f]{64}",value) and not p.is_absolute() and '..' not in p.parts and name not in manifest,"unsafe manifest entry")
        f=root/p
        require(f.resolve().is_relative_to(root) and f.is_file() and not f.is_symlink(),"unavailable manifest asset")
        require(h(f)==value,"hash mismatch: "+name); manifest[name]=value
    inventory={p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file() and p.name!="SHA256SUMS"}
    require(set(manifest)==inventory,"missing or unexpected files")
    d=j(root/"evidence.json")
    require(d["schema"]=="crash-paradox.terra-correction.v1","unexpected schema")
    require(d["sources"]==PINS,"unexpected pinned workers")
    for n,b in PINS.items():require(h(root/f"workers/{n}.py")==b,"invalid worker: "+n)
    require(d["run_boundary"]["not_part_of_historical_run"] is True and d["run_boundary"]["historical_candidate"].startswith("d4d2b6c"),"missing run distinction")
    require(d["baseline"]=={"commit_then_crash_exit":75,"crash_ack":False,"retry_exit":0,"retry_ack":True,"receipts_for_same_job":2},"baseline not reproduced")
    for which,worker in [("first","rejected"),("second","accepted")]:
        a=d[which]["proposal"]
        require(a["model"]=="gpt-6.1-terra" and a["reasoning"]=="medium" and a["intentional_launches"]==1 and a["transport_request_count"] is None and a["exit"]==0,"wrong launch metadata")
        require(a["proposal_sha256"]==PINS[worker] and d[which]["verifier"]["proposal_sha256"]==PINS[worker],"proposal/verifier mismatch")
        times=[datetime.fromisoformat(e["at"]) for e in d[which]["events"]]
        require(times and times==sorted(times),"event timestamps not monotonic")
    require(datetime.fromisoformat(d["first"]["events"][-1]["at"])<datetime.fromisoformat(d["second"]["events"][0]["at"]),"correction predates rejection")
    require([e["stage"] for e in d["first"]["events"]]==["preflight","diagnose","delegate","verify","decision"],"first sequence mismatch")
    require([e["stage"] for e in d["second"]["events"]]==["preflight","delegate2","verify2","delegate3","verify3","decision"],"correction sequence mismatch")
    a=d["first"]["verifier"]; b=d["second"]["verifier"]
    require(a["ok"] is False and a["failure"]=="no such table: receipts" and a["completed"]==CHECKS[:3],"first proposal not demonstrably rejected")
    require(b["ok"] is True and b["exit"]==0 and len(CHECKS)==36 and b["completed"]==CHECKS,"36-check suite failed or changed")
    require(d["omega_feedback"]=={"proposal_sha256":PINS["rejected"],"verifier_failure":a["failure"],"completed_checks":a["completed"]},"feedback mismatch")
    receipt=d["prompt_receipt"]
    require(h(root/"corrective-prompt.txt")==receipt["sha256"] and receipt["public_baseline_sha256"]==PINS["original"] and receipt["prior_proposal_sha256"]==PINS["rejected"],"prompt integrity failed")
    prompt=(root/"corrective-prompt.txt").read_text()
    require(prompt.endswith(json.dumps(d["omega_feedback"],sort_keys=True)),"feedback not present in prompt")
    require((root/"workers/original.py").read_text() in prompt and (root/"workers/rejected.py").read_text() in prompt,"input source missing from prompt")
    require(d["decision_at_runtime"]["status"]=="HOLD" and d["accounting"]=={"lifetime_of_benchmark_intentional_limit":6,"reserved":3,"remaining":3,"genuine_proposals":2,"pre_inference_cli_failures":1,"internal_transport_requests":None,"request_three_launched":False},"decision or accounting mismatch")
    s=d["sonar"]
    require(s["commit"]==TARGET and s["pr"]==4 and s["app_id"]==12526 and s["check_id"]==155897612633 and s["status"]=="completed" and s["conclusion"]=="success" and s["quality_gate"]=="OK" and s["merged"] is False,"wrong gate or revision")
    require(len(s["conditions"])==5 and all(c["status"]=="OK" for c in s["conditions"]) and s["ignored_conditions"] is False and s["new_issues"]==s["new_hotspots"]==0,"Sonar conditions mismatch")
    require({n["assertion"] for n in d["persisted_observations"]}=={"baseline","rejected-precommit","accepted-precommit","accepted-postcommit","accepted-conflicts","accepted-concurrency","accepted-adk-patterns"},"missing SQLite observations")
    print(f"PASS: {len(manifest)} file hashes, original 2:1 duplicate, genuine rejection and matched correction, all 36 recorded results, exact PR #4 Sonar result.")
    return d

def replay():
    def run(args,timeout=130):
        q=subprocess.run([sys.executable,"-B",*[str(a) for a in args]],cwd=ROOT,
                         check=True,capture_output=True,text=True,timeout=timeout)
        return json.loads(q.stdout)
    original=run(["replay/verify.py","workers/original.py","--reproduce"])
    require(original.get("reproduced") is True and original["evidence"]["receipts_for_same_job"]==2,"original replay did not reproduce")
    print("REPLAY: original SQLite duplicate independently reproduced.")
    probe=subprocess.run([sys.executable,"-B","replay/isolation-probe.py"],cwd=ROOT,capture_output=True,text=True,timeout=15)
    require(probe.returncode==0 and json.loads(probe.stdout).get("ok") is True,"no verified worker isolation; generated proposals not executed")
    rejected=run(["replay/verify.py","workers/rejected.py","--sandbox"])
    require(rejected.get("ok") is False and rejected.get("failure")=="no such table: receipts","rejected worker did not reproduce the recorded failure")
    accepted=run(["replay/verify.py","workers/accepted.py","--sandbox"])
    require(accepted.get("ok") is True and accepted.get("completed")==CHECKS,"accepted worker failed or skipped checks")
    print("REPLAY PASS: rejected candidate reproduced the error and the corrected candidate passed all 36 exact native test invocations.")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--replay",action="store_true");args=p.parse_args()
    try:
        verify(ROOT)
        if args.replay: replay()
    except (ValueError,KeyError,OSError,subprocess.SubprocessError) as e:
        print("HOLD:",e,file=sys.stderr); raise SystemExit(3)
