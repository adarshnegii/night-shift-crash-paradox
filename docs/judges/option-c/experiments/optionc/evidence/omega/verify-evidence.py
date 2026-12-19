"""Verify internal consistency of the sanitized projection, without network or a model."""
from collections import Counter
from datetime import datetime
from hashlib import sha256
from pathlib import Path
import json

ROOT=Path(__file__).resolve().parent
BASE="https://github.com/adarshnegii/night-shift-crash-paradox"
CANDIDATE="93eec8959b138e0bf636b2d41e2de6e770d1052a"
DIGEST="75f2a578f624c4b4b052eec7aa261e2a44ef9e76198d8791f2194d32e332eccd"
CHECK=155897612633
def require(ok,note):
    if not ok: raise SystemExit(f"FAIL: {note}")
def load(p):return json.loads((ROOT/p).read_bytes())
def digest(p):return sha256((ROOT/p).read_bytes()).hexdigest()
manifest={}
for line in (ROOT/"SHA256SUMS").read_text().splitlines():
    expected, path=line.split("  ",1)
    require(path not in manifest and Path(path).parts and not Path(path).is_absolute() and ".." not in Path(path).parts, "Invalid file list")
    manifest[path]=expected
require(set(manifest)=={str(p.relative_to(ROOT)) for p in ROOT.rglob("*") if p.is_file() and not {"node_modules","__pycache__"}.intersection(p.parts) and p not in (ROOT/"SHA256SUMS",)}, "File list does not match package")
for path, expected in manifest.items(): require(digest(path)==expected,f"Checksum mismatch: {path}")
t=load("evidence/native-timeline.json")
l=t["timeline"]
times=[datetime.fromisoformat(e["at"].replace("Z","+00:00")) for e in l]
require(times==sorted(times) and all(x.utcoffset().total_seconds()==0 for x in times),"Native time order")
counts=Counter(e["event"] for e in l)
keys=("capture:completed","supervisor:SIGKILL","supervisor:signal-exit-confirmed","coordinator:resume","quality:started","live-queries:complete","quality:completed","workflow:review-only")
indexes=[next(i for i,e in enumerate(l) if e["event"]==k) for k in keys]
require(indexes==sorted(indexes) and all(counts[k]==1 for k in keys) and counts["capture:started"]==1,"Executed work and recovery order")
require(all(l[i]["process"]==("original" if j<3 else "resumed") for j,i in enumerate(indexes)), "Process transition")
require(t["process_exit"]=={"signal":"SIGKILL","returncode":-9,"distinct_processes":True}, "Expected native signal exit")
require(t["checkpoint"]["next_steps"]==["quality"] and t["checkpoint"]["raw_checkpoint_published"] is False,"Checkpoint boundary")
once=t["once_only"]
require(once["capture"]==once["quality"]==1 and once["new_model_requests"]==once["new_worker_invocations"]==0, "No repeated worker/model work")
native=load("evidence/native-gate-observation.json")
v=load("fixtures/verify2.json")
p=load("evidence/native-verification-projection.json")
require(len(v["completed"])==36 and p["labels"]==v["completed"] and v["ok"] is True and v["exit"]==0,"Prior 36-check record")
require(digest("fixtures/verified-candidate.py")==v["proposal_sha256"]==DIGEST==native["remoteCandidateSha256"],"Exact candidate source")
require(once["retained_prior_file_digests"]=={"saved-proposal.py":DIGEST,"prior-verification.json":digest("evidence/native-verification-projection.json"),"capture.json":digest("evidence/native-capture-projection.json")}, "Prior artifacts")
checks=native["github"]["runs"]
require(native["github"]["totalCount"]==len(checks)==1 and native["expectedAppId"]==12526 and native["expectedHead"]==CANDIDATE, "Exact GitHub check set")
check=checks[0]
require(check["id"]==CHECK and check["head_sha"]==CANDIDATE and check["app"]["id"]==12526 and check["status"]=="completed" and check["conclusion"]=="success" and check["name"]=="SonarCloud Code Analysis", "Trusted successful check")
sonar=native["sonar"]
require(sonar["prRevision"]==CANDIDATE and sonar["status"]=="OK" and len(sonar["conditions"])==5 and all(x["status"]=="OK" for x in sonar["conditions"]), "Exact-revision Sonar gate")
require(t["verdict"]["matchedSha"]==CANDIDATE and t["verdict"]["checkRunId"]==CHECK and t["verdict"]["decision"]=="REVIEW", "Review-only verdict")
fixtures=load("evidence/native-policy-fixtures.json")["results"]
require({r["label"] for r in fixtures}=={"missing","stale","failed","neutral","older_success_superseded"} and all(r["classification"].startswith("SYNTHETIC FIXTURE") and r["outcome"]["decision"]=="HOLD" for r in fixtures),"Five labelled policy fixtures")
print(f"PASS: {len(manifest)} file hashes; native SIGKILL→resume→exact Sonar REVIEW projection; prior 36 checks linked; 5 labelled HOLD fixtures.")
