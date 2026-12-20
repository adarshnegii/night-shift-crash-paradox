"""Fail-closed review-only Sonar coverage admission. No credentials, network, or test execution."""
import argparse
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys
from xml.etree import ElementTree
from zipfile import ZipFile, ZIP_DEFLATED, ZIP_STORED

FILES = {"coverage.xml", "lcov.info", "inventory.json", "adoption-summary.json",
         "adoption-negative-summary.json", "dispatch-summary.json", "provenance.json", "versions.txt", "SHA256SUMS"}
MAX = 2_000_000
def need(ok, why):
    if not ok:
        raise ValueError(why)

def git(repo, *args):
    return subprocess.check_output(["git", "--no-replace-objects", "-C", str(repo), *args], timeout=15)

def parse_json(raw):
    def pairs(items):
        out = {}
        for key, val in items:
            need(key not in out, "duplicate JSON field")
            out[key] = val
        return out
    return json.loads(raw, object_pairs_hook=pairs)

def control_dir():
    info = Path(".").stat()
    need(info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode)==0o700,
         "work from a new, private admission directory")

def archive(digest):
    path = Path("reports.zip")
    info = path.lstat()
    need(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= MAX, "invalid archive file")
    with path.open("rb") as stream:
        raw=stream.read(MAX+1)
    need(len(raw)==info.st_size and len(raw)<=MAX, "invalid archive size")
    need(re.fullmatch(r"[0-9a-f]{64}",digest) and hashlib.sha256(raw).hexdigest() == digest, "archive digest mismatch")
    with ZipFile(BytesIO(raw)) as z:
        infos = z.infolist()
        need(len(infos) == len(FILES) and {f.filename for f in infos} == FILES, "unexpected ZIP inventory")
        need(sum(f.file_size for f in infos) <= MAX, "uncompressed limit")
        for f in infos:
            mode = (f.external_attr >> 16) & 0o170000
            need(not f.is_dir() and mode in (0, stat.S_IFREG) and f.compress_type in (ZIP_DEFLATED, ZIP_STORED) and not f.flag_bits & 1, "unexpected ZIP member type")
        return {f.filename:z.read(f) for f in infos}

def verify_manifest(data):
    got = {}
    for line in data["SHA256SUMS"].decode().splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  ([a-zA-Z0-9_.-]+)", line)
        need(match is not None, "invalid manifest entry")
        h,name = match.groups()
        need(name not in got, "duplicated manifest entry")
        got[name] = h
    need(got == {k:hashlib.sha256(v).hexdigest() for k,v in data.items() if k != "SHA256SUMS"}, "manifest mismatch")

def sources(repo):
    rows = git(repo,"ls-files","-s","-z").split(b"\0")
    res = {"python":{}, "javascript":{}}
    for row in filter(None,rows):
        meta, rawpath = row.split(b"\t",1)
        path = rawpath.decode()
        p = PurePosixPath(path)
        group = "python" if p.suffix == ".py" and not p.name.startswith("test_") else (
            "javascript" if p.suffix in {".mjs",".js",".cjs"} and not p.name.endswith((".test.mjs",".test.js",".test.cjs")) else None)
        if group:
            mode, blob, stage = meta.decode().split()
            need(mode in ("100644","100755") and stage == "0" and re.fullmatch(r"[0-9a-f]{40}",blob), "source is not an exact regular index blob")
            bs=git(repo,"cat-file","blob",blob)
            res[group][path] = len(bs.splitlines())
    return res

def py_report(raw, paths):
    need(b"<!DOCTYPE" not in raw.upper() and b"<!ENTITY" not in raw.upper(), "unsupported XML declaration")
    r = ElementTree.fromstring(raw)
    need(r.tag=="coverage" and all((s.text or "").strip() in ("",".") for s in r.findall("./sources/source")), "invalid XML source root")
    totals = [0]*4
    seen = set()
    for c in r.findall(".//class"):
        name = c.attrib["filename"]
        need(name in paths and name not in seen, "invalid Python file mapping")
        seen.add(name)
        lines=set()
        for line in c.findall("./lines/line"):
            number=int(line.attrib["number"]); hits=int(line.attrib["hits"])
            need(0 < number <= paths[name] and number not in lines and hits >= 0, "invalid Python line")
            lines.add(number); totals[0]+=hits>0; totals[1]+=1
            if line.get("branch")=="true":
                m=re.fullmatch(r"[0-9]+(?:\.[0-9]+)?% \(([0-9]+)/([0-9]+)\)",line.attrib["condition-coverage"])
                need(m is not None, "invalid Python branch row")
                h,n=map(int,m.groups())
                need(0 <= h <= n and n > 0, "invalid Python branch count")
                totals[2]+=h; totals[3]+=n
    need(seen == set(paths), "missing Python source mapping")
    keys=("lines-covered","lines-valid","branches-covered","branches-valid")
    need(totals == [int(r.attrib[k]) for k in keys], "inconsistent Python totals")
    return totals

def js_report(raw, paths):
    totals=[0]*4
    seen=set()
    records=raw.decode().split("end_of_record")
    need(records[-1].strip()=="", "incomplete LCOV record")
    for record in records[:-1]:
        kv={}
        branches={}
        lines={}
        names=[]
        for line in record.strip().splitlines():
            k,sep,val=line.partition(":")
            need(sep and k in {"TN","SF","FN","FNDA","FNF","FNH","BRDA","BRF","BRH","DA","LF","LH"}, "unknown LCOV field")
            if k == "SF": names.append(val)
            elif k=="DA":
                pieces=val.split(",")
                need(len(pieces) in (2,3), "malformed LCOV line")
                number,count=map(int,pieces[:2])
                need(number>0 and number not in lines and count>=0, "invalid LCOV line")
                lines[number]=count
            elif k=="BRDA":
                line_no,block,branch,taken=val.split(",")
                key=tuple(map(int,(line_no,block,branch)))
                need(key not in branches and all(v>=0 for v in key) and (taken=="-" or int(taken)>=0), "invalid LCOV branch")
                branches[key]=taken!="-" and int(taken)>0
            elif k in {"BRF","BRH","LF","LH"}:
                need(k not in kv, "duplicate LCOV total")
                kv[k]=int(val)
        need(len(names)==1 and names[0] in paths and names[0] not in seen, "invalid JavaScript file mapping")
        name=names[0];seen.add(name)
        need(lines and max(lines)<=paths[name] and all(0<k[0]<=paths[name] for k in branches), "LCOV row outside file")
        actual=(sum(v>0 for v in lines.values()),len(lines),sum(branches.values()),len(branches))
        need(actual==tuple(kv[k] for k in ("LH","LF","BRH","BRF")), "inconsistent JavaScript totals")
        totals=[a+b for a,b in zip(totals,actual)]
    need(seen == set(paths),"missing JavaScript source mapping")
    return totals

def validate(a):
    control_dir()
    repo=a.repo.resolve(strict=True)
    need(re.fullmatch(r"[0-9a-f]{40}",a.source) and re.fullmatch(r"[0-9a-f]{40}",a.controller), "invalid SHA")
    need(a.run.isdecimal() and a.attempt.isdecimal(), "invalid workflow identity")
    need(git(repo,"rev-parse","HEAD").decode().strip() == a.source, "source HEAD mismatch")
    need(git(repo,"rev-parse","--is-shallow-repository").strip()==b"false", "shallow history")
    need(not git(repo,"status","--porcelain","--untracked-files=all"), "dirty checkout")
    data=archive(a.digest)
    verify_manifest(data)
    expected=dict(source=a.source,controller=a.controller,run=a.run,attempt=a.attempt)
    if a.use_target:
        target=Path("target.json")
        info=target.lstat()
        need(stat.S_ISREG(info.st_mode) and 0<info.st_size<=4096, "invalid target receipt file")
        t=parse_json(target.read_bytes())
        need(t["head"]==a.source and re.fullmatch(r"[a-f0-9]{40}",t["base"]), "invalid target receipt")
        if t["pr"]:
            expected.update(pr=t["pr"],base=t["base"],branch=t["branch"])
    need(parse_json(data["provenance.json"])==expected, "provenance mismatch")
    need(parse_json(data["adoption-summary.json"])==dict(decision="COMPATIBLE_UNDER_TEST", workerExecuted=True, cases=36, providerRequests=0), "adoption outcome missing")
    need(parse_json(data["adoption-negative-summary.json"])==dict(decision="UNSUPPORTED", providerRequests=0), "negative adoption outcome missing")
    need(parse_json(data["dispatch-summary.json"])==dict(coordinatorSignal="SIGKILL",localTestReservations=1,realModelCalls=0,realRepairReservationsConsumed=0,reviewDecision="HOLD"), "offline recovery outcome missing")
    inventory=parse_json(data["inventory.json"])
    need(inventory["revision"]==a.source and inventory["tree"]==git(repo,"rev-parse","HEAD^{tree}").decode().strip(), "inventory revision or tree mismatch")
    all_sources=sources(repo)
    measured={}
    for lang,reader,file in (("python",py_report,"coverage.xml"),("javascript",js_report,"lcov.info")):
        totals=reader(data[file],all_sources[lang])
        keys=("lines_hit","lines_found","branches_hit","branches_found")
        measured[lang]=dict(zip(keys,totals))
        got=inventory[lang]
        need(got=={**measured[lang],"mapped":sorted(all_sources[lang]),"unmapped":[]} and totals[0]>0 and totals[2]>0, "reported inventory disagrees with measured rows")
    if a.emit:
        output=Path("admitted-coverage")
        output.mkdir(mode=0o700,exist_ok=False)
        (output/"coverage.xml").write_bytes(data["coverage.xml"])
        (output/"lcov.info").write_bytes(data["lcov.info"])
    print(json.dumps({"source":a.source,"tree":inventory["tree"],**measured},sort_keys=True))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--repo",type=Path,required=True)
    p.add_argument("--use-target",action="store_true")
    p.add_argument("--emit",action="store_true")
    for name in ("digest","source","controller","run","attempt"):
        p.add_argument("--"+name,required=True)
    try:
        validate(p.parse_args())
    except (ValueError, KeyError, OSError, ElementTree.ParseError, subprocess.SubprocessError) as e:
        sys.exit("HOLD: "+str(e))
