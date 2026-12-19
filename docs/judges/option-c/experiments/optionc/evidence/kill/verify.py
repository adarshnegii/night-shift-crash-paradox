"""Check projected replay observations; does not run or terminate any process."""
from collections import Counter
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
PINS={"frozen":["d4d2b6c76d1d05893df0375686a74ccb2b8f8ba1","3ef174f80d0e120e6f024f3fb73ce391b8bc706569cdc0e6a1bd9fec4fd616dc"],
      "terra":["93eec8959b138e0bf636b2d41e2de6e770d1052a","75f2a578f624c4b4b052eec7aa261e2a44ef9e76198d8791f2194d32e332eccd"]}
DB="1866a33df0291fe42fe716b1c1ea6e9348ddeec066c88e8890e015e45f9b8eb3"
A=["A","correct"]; B=["B","distinct"]; BASE=["control","keep"]
ACK={"exit":0,"stdout":"ACK\n","stderr_empty":True}
REJECT={"exit":65,"stdout":"","stderr_empty":True}
def require(v,m):
    if not v: raise SystemExit(f"FAIL: {m}")
def hash_file(p): return sha256(p.read_bytes()).hexdigest()
if sys.argv[1:]:
    if len(sys.argv)!=2: raise SystemExit("Use verify.py [new-run.json]")
    report=Path(sys.argv[1])
else:
    report=ROOT/"evidence/actual.json"
    text=(ROOT/"SHA256SUMS").read_text()
    hashes={}
    for l in text.splitlines():
        h,p=l.split("  ",1)
        require(p not in hashes and not Path(p).is_absolute() and ".." not in Path(p).parts,"Unsafe or duplicate manifest path")
        hashes[p]=h
    require(set(hashes)=={str(p.relative_to(ROOT)) for p in ROOT.rglob("*") if p.is_file() and p.name!="SHA256SUMS" and "__pycache__" not in p.parts},"Unexpected package manifest")
    for p,h in hashes.items(): require(hash_file(ROOT/p)==h,f"Checksum: {p}")
j=json.loads(report.read_bytes())
require(j["pins"]==PINS and j["database_helper_sha256"]==DB,"Pinned Git SHA and source hashes")
for lane,(_,h) in PINS.items():
    for name,d in (("candidate.py",h),("database.py",DB)): require(hash_file(ROOT/"workers"/lane/name)==d,"Worker bytes")
require(Counter(t["lane"] for t in j["controls"])==Counter(PINS.keys()),"Both controls")
for c in j["controls"]:
    require(c["disarmed_adapter"]==ACK and c["rows"]==[A] and c["integrity"]==["ok"],"Disarmed adapter control")
require(Counter((t["lane"],t["trial"]) for t in j["trials"])==Counter((lane,i) for lane in PINS for i in range(5)),"Expected two lanes × five trials")
for t in j["trials"]:
    f=t["fault"];w=f["writer_witness"];trial=f'{t["lane"]}/{t["trial"]}'
    require(w["insert_rowcount"]==1 and w["writer_in_transaction"] is True and w["writer_rows"]==[A],f"Writer's actual SQL observation {trial}")
    require(f["independent_rows_during_pause"]==f["independent_rows_after_kill"]==[BASE] and f["integrity_after_kill"]==["ok"],f"Reader and recovered state {trial}")
    require(f["signal"]=="SIGKILL" and f["returncode"]==-9 and f["worker_ack_seen"] is False,f"Actual kill signal {trial}")
    stamps=[datetime.fromisoformat(x) for x in (w["at"],f["during_pause_at"],f["signal_at"],f["reaped_at"],f["after_kill_at"])]
    require(stamps==sorted(stamps) and all(x.utcoffset().total_seconds()==0 for x in stamps),f"Chronological UTC witnesses {trial}")
    require(t["simultaneous_identical_retries"]==[ACK]*6 and t["rows_after_identical"]==[A,BASE],f"Same-payload concurrency {trial}")
    mixed=t["simultaneous_mixed_retries"]
    require(Counter(m["payload"] for m in mixed)==Counter({"correct":3,"conflict-A":1,"conflict-B":1,"conflict-C":1}),f"Mixed inputs {trial}")
    for m in mixed:
        require({k:v for k,v in m.items() if k!="payload"}==(ACK if m["payload"]=="correct" else REJECT),f"Mixed conflict/ACK behavior {trial}")
    require(t["rows_after_mixed"]==[A,BASE] and t["distinct"]==ACK and t["final_rows"]==[A,B,BASE] and t["final_integrity"]==["ok"],f"Final persisted data and integrity {trial}")
print("PASS: 10 real SIGKILL observations; both exact workers; 60 simultaneous identical invocations, 60 mixed invocations (30 conflicts), 10 distinct jobs, 2 disarmed controls.")
