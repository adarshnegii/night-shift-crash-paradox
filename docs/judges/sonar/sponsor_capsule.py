#!/usr/bin/env python3
"""Read-only provenance for one pinned Crash Paradox candidate."""
import argparse
import base64
import binascii
import hashlib
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, build_opener

import sonar_feedback as sonar

P = 1
SHA = sonar.DEFAULT_SHA
PARENT = "8650b69d871ec8bde549ead5fcc1d6072d218279"
DIGEST = "3ef174f80d0e120e6f024f3fb73ce391b8bc706569cdc0e6a1bd9fec4fd616dc"
APP = 12526
CHECK = 154985070809
NAME = "SonarCloud Code Analysis"
GIT = "https://api.github.com/repos/adarshnegii/night-shift-crash-paradox"
PR = sonar.REPO + "/pull/1"
RUN = sonar.REPO + f"/runs/{CHECK}"
VERSION = "0.5.0.983"
TIRION = "https://github.com/tirioncode/tirion/releases/tag/v" + VERSION
DASHBOARD = sonar.BASIS + "/dashboard?" + urlencode(dict(id=sonar.KEY,pullRequest=P))
SCOPE = dict(repository=sonar.REPO, projectKey=sonar.KEY, base="main", baseSha=PARENT,
             candidateSha=SHA, candidateSha256=DIGEST, pullRequest=P, pullRequestUrl=PR)
REPAIR = dict(receiptMode="guided-edits-project-reported",
              publicStatement=PR, officialVersion=VERSION, releaseUrl=TIRION,
              rawReceiptExported=False, nativeVortexVerified=False)
LIMITS = dict(mainGateVerified=False, qualifyingRunVerified=False,
              behaviorVerifiedByCapsule=False, releaseApproval=False)
SOURCES = dict(analysis=f"{sonar.BASIS}/api/project_pull_requests/list?"+urlencode(dict(project=sonar.KEY)),
               gate=f"{sonar.BASIS}/api/qualitygates/project_status?"+urlencode(dict(projectKey=sonar.KEY,pullRequest=P)),
               gitHubCheck=f"{GIT}/check-runs/{CHECK}", gitHubPR=f"{GIT}/pulls/{P}", gitHubCommit=f"{GIT}/commits/{SHA}",
               candidateSource=f"{GIT}/contents/candidate.py?"+urlencode(dict(ref=SHA)))
SCHEMA = "crash-paradox.sponsor-capsule.v1"

class Hold(Exception):
    pass

def req(condition, reason):
    if not condition:
        raise Hold(reason)

def utc(value):
    t = datetime.fromisoformat(value.replace("Z","+00:00"))
    req(t.tzinfo is not None, "Missing timezone")
    return t.astimezone(timezone.utc)

def iso(value):
    return utc(value).isoformat(timespec="seconds").replace("+00:00","Z")

def transport(url):
    req(url in set(SOURCES.values()), "Unlisted API endpoint")
    reqst = Request(url, headers={"Accept":"application/json","Cache-Control":"no-cache","User-Agent":"crash-paradox-public-provenance/1"})
    with build_opener(sonar.NoRedirect()).open(reqst,timeout=16) as obj:
        req(obj.headers.get_content_type() == "application/json", "Invalid response type")
        raw = obj.read(2_000_001)
        req(len(raw) <= 2_000_000, "Response too large")
    return json.loads(raw)

def pr_view(g):
    req((g['number'],g['html_url'],g['state'],g['draft']) == (P,PR,'open',True), "PR identity, state or draft changed")
    req(g['head']['repo']['full_name']==g['base']['repo']['full_name']=="adarshnegii/night-shift-crash-paradox","Wrong GitHub repository")
    req((g['head']['sha'],g['base']['sha'],g['base']['ref']) == (SHA,PARENT,'main'), "PR revision or base changed")
    return True

def git_view(g,commit,candidate):
    req((g['id'],g['name'],g['app']['id'],g['head_sha'],g['html_url'],g['details_url'])
        == (CHECK,NAME,APP,SHA,RUN,DASHBOARD), "Wrong check or provider identity")
    req((g['status'],g['conclusion']) == ('completed','success'), "GitHub sponsor check not successful")
    req(len(g['pull_requests'])==1,"Check must identify one PR")
    pr = g['pull_requests'][0]
    req((pr['number'],pr['head']['sha'],pr['base']['sha'],pr['base']['ref'])==(P,SHA,PARENT,'main'),"Check PR or base mismatch")
    req(commit['sha']==SHA and [p['sha'] for p in commit['parents']]==[PARENT]
        and [x['filename'] for x in commit['files']]==["candidate.py"],"Not the expected one-file candidate")
    req((candidate['path'],candidate['type'],candidate['encoding']) == ('candidate.py','file','base64'),"Candidate path or encoding mismatch")
    req(type(candidate['size']) is int and 0 < candidate['size'] <= 100_000,"Invalid candidate byte count")
    data = base64.b64decode(''.join(candidate['content'].split()),validate=True)
    req(len(data)==candidate['size'] and hashlib.sha256(data).hexdigest()==DIGEST,"Candidate bytes mismatch")
    return {"checkId":CHECK,"appId":APP,"name":NAME,"status":"completed","conclusion":"success",
            "startedAt":iso(g['started_at']),"completedAt":iso(g['completed_at']),"checkUrl":RUN,
            "draft":True,"changedFile":"candidate.py","byteCount":len(data)}

def check_public_sonar(get=transport, observe=sonar.observe):
    with ThreadPoolExecutor(max_workers=1) as pool:
        gate = pool.submit(get,SOURCES["gate"])
        recorded = observe()
        req(gate.result()['projectStatus']['status']=="OK","Separate Sonar gate does not report a pass")
    req(recorded["scope"] == dict(project=sonar.KEY,pr=P,base="main",sha=SHA), "Wrong Sonar scope")
    req(recorded["reported_gate"]=="OK","Sonar PR analysis does not report a pass")
    req(type(recorded["open_issues"]) is int and recorded["open_issues"]==0 and recorded["observation"]=="NO_OPEN_FINDINGS",
        "The issue-free observation no longer holds; inspect the Sonar findings")
    req(get(SOURCES["gate"])["projectStatus"]["status"]=="OK", "Sonar gate changed during collection")
    return {"analysisAt":iso(recorded["analysis_at"]),"qualityGate":"OK","openIssueCount":0,
            "dashboardUrl":DASHBOARD,"result":"NO_OPEN_FINDINGS","action":"NO_SONAR_REPAIR_REQUEST"}

def check_public_github(get=transport):
    with ThreadPoolExecutor(max_workers=4) as pool:
        fs = {k:pool.submit(get,SOURCES[k]) for k in ("gitHubCheck","gitHubPR","gitHubCommit","candidateSource")}
        view = {k:v.result() for k,v in fs.items()}
    gh = git_view(view["gitHubCheck"],view["gitHubCommit"],view["candidateSource"])
    pr_view(view["gitHubPR"])
    pr_view(get(SOURCES["gitHubPR"]))
    return gh

# Values actually observed through GitHub's public Check Runs and Pull Requests APIs.
# The file bytes were separately verified from the exact cloud Git object.
GITHUB_OBSERVATION = {"checkId":CHECK,"appId":APP,"name":NAME,"status":"completed","conclusion":"success",
                      "startedAt":"2026-12-18T07:44:43Z","completedAt":"2026-12-18T07:45:05Z","checkUrl":RUN,
                      "draft":True,"changedFile":"candidate.py","byteCount":1653}

def verify_git_object(checkout):
    def git(*argv):
        return subprocess.run(["git","--no-optional-locks","-C",str(checkout),*argv],check=True,
                              stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=8).stdout
    req(git("rev-list","--parents","-n","1",SHA).decode().split()==[SHA,PARENT],"Wrong candidate parent")
    changed=git("diff-tree","--no-commit-id","--name-only","-r",SHA).decode().splitlines()
    req(changed==["candidate.py"],"Wrong candidate changes")
    content=git("show",SHA+":candidate.py")
    req(len(content)==GITHUB_OBSERVATION["byteCount"] and hashlib.sha256(content).hexdigest()==DIGEST,
        "Local candidate bytes mismatch")

def collect():
    r={"schema":SCHEMA,"scope":SCOPE,
       "sonar":check_public_sonar(),"gitHub":GITHUB_OBSERVATION,"tirion":REPAIR,"limitations":LIMITS,"sources":SOURCES,
       "interpretation":"PR_GATE_SUPPORTS_HUMAN_REVIEW_ONLY"}
    r["observedAt"]=datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00','Z')
    verify_shape(r)
    return r

def exact(obj, template, why):
    req(isinstance(obj,dict) and obj.keys()==template.keys(),"Unexpected " + why + " fields")
    for k,v in template.items():
        req(type(obj[k]) is type(v) and obj[k]==v,"Unexpected "+why+" value: "+k)

def verify_shape(r):
    req(isinstance(r,dict) and r.keys()=={"schema","scope","observedAt","sonar","gitHub","tirion","limitations","sources","interpretation"},
        "Unexpected capsule fields")
    req(r["schema"]==SCHEMA and r["interpretation"]=="PR_GATE_SUPPORTS_HUMAN_REVIEW_ONLY","Wrong schema or interpretation")
    exact(r["scope"],SCOPE,"scope");exact(r["tirion"],REPAIR,"Tirion")
    exact(r["limitations"],LIMITS,"limitations");exact(r["sources"],SOURCES,"source")
    s=r["sonar"]; g=r["gitHub"]
    exact(s,dict(analysisAt=iso(s["analysisAt"]),qualityGate="OK",openIssueCount=0,dashboardUrl=DASHBOARD,
                 result="NO_OPEN_FINDINGS",action="NO_SONAR_REPAIR_REQUEST"),"Sonar")
    exact(g,dict(checkId=CHECK,appId=APP,name=NAME,status="completed",conclusion="success",draft=True,
                 changedFile="candidate.py",checkUrl=RUN,byteCount=g["byteCount"],
                 startedAt=iso(g["startedAt"]),completedAt=iso(g["completedAt"])),"GitHub")
    req(type(g["byteCount"]) is int and 0 < g["byteCount"] <=100_000,"Invalid byte count")
    req(utc(g["startedAt"])<=utc(s["analysisAt"])<=utc(g["completedAt"])<=utc(r["observedAt"]),"Impossible timestamp ordering")
    req(iso(r["observedAt"])==r["observedAt"],"Non-canonical timestamp")

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--verify",metavar="CAPSULE")
    p.add_argument("--live",action="store_true",help="Re-read the exact public Sonar analysis, gate, and issue count")
    p.add_argument("--live-github",action="store_true",help="Re-read the exact GitHub API checks and bytes (additional)")
    p.add_argument("--checkout",type=Path,help="Read and verify Git objects from an existing Clone without a network request")
    a=p.parse_args(argv)
    try:
        if a.checkout:
            verify_git_object(a.checkout)
        if not a.verify:
            req(a.checkout is not None,"New capture requires a local exact Git object")
            print(json.dumps(collect(),indent=2,sort_keys=True));return 0
        path=Path(a.verify)
        req(path.stat().st_size <= 100_000,"Capsule too large")
        r=json.loads(path.read_text(encoding="utf-8"));verify_shape(r)
        if a.live:
            req(r["sonar"]==check_public_sonar(),"Current public Sonar evidence does not match capsule")
        if a.live_github:
            req(r["gitHub"]==check_public_github(),"Current public GitHub evidence does not match capsule")
        results=["STRUCTURE VALID"]
        if a.checkout: results.append("EXACT LOCAL GIT OBJECT MATCHES")
        if a.live: results.append("LIVE SONAR SOURCES MATCH")
        if a.live_github: results.append("LIVE GITHUB SOURCES MATCH")
        print("; ".join(results)+" (PR only; no release approval)")
        return 0
    except (Hold,sonar.Hold,KeyError,TypeError,ValueError,AttributeError,OSError,binascii.Error,subprocess.SubprocessError) as e:
        print("HOLD: "+(str(e) if type(e) in (Hold,sonar.Hold) else "Public evidence missing, malformed or unavailable"),file=sys.stderr)
        return 2

if __name__=="__main__":
    sys.exit(main())
