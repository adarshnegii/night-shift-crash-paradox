#!/usr/bin/env python3
"""Check the fresh reports and bind them to this clean checkout."""
import json, re, hashlib, subprocess, sys
from pathlib import Path
from xml.etree import ElementTree as ET
def need(ok, reason):
    if not ok:
        raise SystemExit("HOLD: "+reason)
def git(*args):
    return subprocess.check_output(["git",*args])
def sha(data):
    return hashlib.sha256(data).hexdigest()
out,label,py=Path(sys.argv[1]),sys.argv[2],int(sys.argv[3])
check="--check" in sys.argv
need(label in {"main","pr7","combined"}, "unknown layout")
base="docs/judges/reliability-expansion/"
names={"candidate.py","fixture.py","database.py"}
if label!="main":
    names.update(base+p for p in ("integration-event-reconciler/reconcile.py","strict-local-gate/enforce.py","strict-local-gate/sponsor_gate.py"))
    p=base+"strict-local-gate/pre-receive"
    need(git("ls-files","--stage","--",p).startswith(b"100755 ") and bool(Path(p).stat().st_mode&0o111),"hook not executable in tree or checkout")
need(not git("status","--porcelain=v1","--untracked-files=all"),"dirty checkout")
files={p:sha(Path(p).read_bytes()) for p in sorted(names|{"sonar-gate.mjs"})}
need(all(d==sha(git("show","HEAD:"+p)) for p,d in files.items()),"source differs from HEAD")
counts=(out/"counts.txt").read_text().splitlines()
need(counts==[f"python={py}","node=12"],"unexpected test count")
xml,lcov=(out/n for n in ("coverage.xml","lcov.info"))
need(all(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<1_000_000 for p in (xml,lcov)),"invalid report files")
root=ET.fromstring(xml.read_bytes())
classes=list(root.iter("class"))
need(root.tag=="coverage" and len(classes)==len(names) and {c.get("filename") for c in classes}==names,"wrong Python sources")
need([x.text or "" for x in root.findall("sources/source")] and all((x.text or "") in {"","."} for x in root.findall("sources/source")),"unexpected Python report source root")
actual=[0,0,0,0]
for c in classes:
    p=c.get("filename")
    max_line=len(Path(p).read_bytes().splitlines())
    seen=set()
    covered=0
    for x in c.findall("lines/line"):
        n=int(x.get("number")); hits=int(x.get("hits"))
        need(0<n<=max_line and n not in seen and hits>=0,"invalid Python line record")
        seen.add(n)
        actual[0]+=hits>0; actual[1]+=1; covered+=hits>0
        if x.get("branch")=="true":
            m=re.fullmatch(r"\d+% \((\d+)/(\d+)\)",x.get("condition-coverage",""))
            need(m is not None and 0<=int(m[1])<=int(m[2]) and int(m[2])>0,"invalid Python branches")
            actual[2]+=int(m[1]); actual[3]+=int(m[2])
    if p in {"candidate.py","database.py","fixture.py"}:
        need(covered>0,"no child-worker hits")
need(actual==[int(root.get(k)) for k in ("lines-covered","lines-valid","branches-covered","branches-valid")],"Python totals conflict")
lines=lcov.read_text().splitlines()
need([l for l in lines if l.startswith("SF:")]==["SF:sonar-gate.mjs"] and lines.count("end_of_record")==1,"wrong Node source")
def field(key):
    fs=[int(x.split(":",1)[1]) for x in lines if x.startswith(key+":")]
    need(len(fs)==1,f"invalid LCOV {key}")
    return fs[0]
da={}; branches={}
source_len=len(Path("sonar-gate.mjs").read_bytes().splitlines())
for line in lines:
    if line.startswith("DA:"):
        t,c,*_=line[3:].split(",")
        key=int(t); count=int(c)
        need(0<key<=source_len and key not in da and count>=0,"bad Node line count")
        da[key]=count
    if line.startswith("BRDA:"):
        t,b,i,c=line[5:].split(",")
        key=(int(t),b,i); count=0 if c=="-" else int(c)
        need(0<key[0]<=source_len and key not in branches and count>=0,"bad Node branch count")
        branches[key]=count
node=[sum(i>0 for i in da.values()),len(da),sum(i>0 for i in branches.values()),len(branches)]
need(node==[field(k) for k in ["LH","LF","BRH","BRF"]],"Node totals conflict")
ans={
    "layout":label,
    "revision":git("rev-parse","HEAD").decode().strip(),
    "tree":git("rev-parse","HEAD^{tree}").decode().strip(),
    "sha256":files,
    "reports":{p.name:sha(p.read_bytes()) for p in (xml,lcov)},
    "python_lines":actual[:2],"python_branches":actual[2:],
    "node_lines":node[:2],"node_branches":node[2:],
    "python_tests":py,"node_tests":12,
    "scope":"selected executable sources; no Sonar scanner or credential"
}
target=out/"identity.json"
if check:
    need(json.loads(target.read_text())==ans,"wrong revision, stale reports or edited metrics")
else:
    with target.open("x") as f:
        json.dump(ans,f,indent=2,sort_keys=True)
        f.write("\n")
print(json.dumps({k:v for k,v in ans.items() if k not in {"sha256","reports"}}))
