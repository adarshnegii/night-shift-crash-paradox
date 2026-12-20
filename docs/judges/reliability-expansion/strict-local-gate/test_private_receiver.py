"""Network-free controls. Sponsor API responses are synthetic; Git pushes are real and local."""
import datetime as dt
import importlib.util
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HERE=Path(__file__).resolve().parent

def load(name, path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module

E=load("private_receiver", HERE/"enforce.py")
G=load("pinned_public_gate", HERE/"sponsor_gate.py")
BASE="1"*40
HEAD="2"*40
MERGE="3"*40
NOW=1797706800

def observations(pr,base,head,mode):
    def stamp(seconds):
        return dt.datetime.fromtimestamp(NOW+seconds,dt.timezone.utc).isoformat()
    run=dict(id=19,head_sha=head,app={"id":G.APP},name=G.CHECK,status="completed",
        conclusion="success",started_at=stamp(-20),completed_at=stamp(-5),
        details_url="https://sonarcloud.io/dashboard?id="+G.PROJECT+"&pullRequest="+str(pr))
    data={
       "pr":{"number":pr,"head":{"sha":head},"base":{"sha":base,"ref":"main","repo":{"full_name":G.FULL_NAME}},
             "state":"open","merged":False,"draft":False,"mergeable":True,"mergeable_state":"clean","merge_commit_sha":MERGE},
       "current_base":{"ref":"refs/heads/main","object":{"type":"commit","sha":base}},
       "compare":{"base_commit":{"sha":base},"merge_base_commit":{"sha":base},"status":"ahead","ahead_by":1,"behind_by":0},
       "checks":{"total_count":1,"check_runs":[run]},
       "sonar_prs":{"pullRequests":[{"key":str(pr),"commit":{"sha":head},"status":{"qualityGateStatus":"OK"},"analysisDate":stamp(-7)}]},
       "gate":{"projectStatus":{"status":"OK","ignoredConditions":False,"conditions":[
            {"metricKey":k,"status":"OK","actualValue":"0","errorThreshold":"1","comparator":"GT"} for k in sorted(G.GATES)]}},
    }
    if mode in ("neutral","skipped","failure"):run["conclusion"]=mode
    elif mode=="pending":run["status"]="in_progress"
    elif mode=="superseded":
        data["checks"]["total_count"]=2
        data["checks"]["check_runs"].append(dict(run,id=20,conclusion="failure",started_at=stamp(-4),completed_at=stamp(-1)))
    elif mode=="missing":data["checks"]={"check_runs":[],"total_count":0}
    elif mode=="wrongsource":run["app"]={"id":999}
    elif mode=="draft":data["pr"]["draft"]=True
    elif mode=="blocked":data["pr"]["mergeable_state"]="blocked"
    elif mode=="drift":data["pr"]["base"]["sha"]="a"*40
    elif mode=="sonar_wrong_sha":data["sonar_prs"]["pullRequests"][0]["commit"]["sha"]="a"*40
    elif mode=="error":data["gate"]["projectStatus"]["status"]="ERROR"
    elif mode=="ignored":data["gate"]["projectStatus"]["ignoredConditions"]=True
    uris={v:k for k,v in G.endpoints(pr,head).items()}
    uris[G.GH+f"/compare/{base}...{head}"]="compare"
    def read(uri):
        if mode=="outage":raise OSError("fixture provider unavailable")
        return data[uris[uri]]
    return G.evaluate(pr,head,read,now=lambda:NOW,elapsed=lambda:0)

def fixture_entry(path):
    cfg=json.loads(Path(path).read_text())
    args=type("Args",(),{"policy":str(Path(path).with_name("target.json"))})()
    return E.perform(args,sys.stdin.buffer.read(257),read=lambda n,h:observations(n,cfg["base"],h,cfg["mode"]),
                     clock=lambda:NOW)

class Receiver(unittest.TestCase):
    def policy(self, base=BASE, head=HEAD):
        return {"pr":4,"head":head,"base":base}
    def run_case(self, mode="success", data=None, tt=0):
        p=self.policy()
        return E.admit(data if data is not None else f"{BASE} {HEAD} {E.REF}\n".encode(),p,
                      read=lambda n,h:observations(n,p["base"],h,mode),fast_forward=lambda *_:True,clock=lambda:NOW+tt)
    def test_positive_and_explicit_nonpositive(self):
        self.assertEqual(self.run_case(),(HEAD,19))
        for mode in ("neutral","skipped","failure","pending","superseded","missing","wrongsource","draft","drift","blocked","sonar_wrong_sha","error","ignored","outage"):
            with self.subTest(mode=mode), self.assertRaises(E.Deny):self.run_case(mode)
    def test_wrong_ref_sha_or_atomic_multi_update(self):
        for line in (f"{BASE} {MERGE} {E.REF}",f"{E.ZERO} {HEAD} {E.REF}",f"{BASE} {E.ZERO} {E.REF}",f"{BASE} {HEAD} refs/heads/other",f"{BASE} {HEAD} {E.REF}\n{BASE} {HEAD} refs/tags/test"):
            with self.subTest(line=line),self.assertRaises(E.Deny):self.run_case(data=(line+"\n").encode())
    def test_expired_and_future_observation(self):
        for tt in (-1,31):
            with self.subTest(tt=tt),self.assertRaises(E.Deny):self.run_case(tt=tt)
    def test_draft_quality_review_not_local_admission(self):
        obs=observations(4,BASE,HEAD,"draft")
        self.assertEqual(obs["decision"],"REVIEW")
        self.assertEqual(obs["suggested_commit_status"]["state"],"failure")
        with self.assertRaises(E.Deny):self.run_case("draft")
    def test_real_git_receive(self):
        with tempfile.TemporaryDirectory() as raw:
            d=Path(raw); src=d/"author"; bare=d/"private.git"
            env=dict(os.environ,GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL=os.devnull,
                     GIT_AUTHOR_NAME="Test",GIT_COMMITTER_NAME="Test",
                     GIT_AUTHOR_EMAIL="example@invalid.test",GIT_COMMITTER_EMAIL="example@invalid.test")
            def g(*cmd,cwd=d,ok=True):
                p=subprocess.run(["git",*map(str,cmd)],cwd=cwd,env=env,capture_output=True,text=True,timeout=10)
                if ok:self.assertEqual(p.returncode,0,p.stderr)
                return p
            g("init","-q","-b","main",src); g("init","-q","--bare","-b","main",bare)
            g("commit","--allow-empty","-qm","seed",cwd=src);g("push",bare,"HEAD:main",cwd=src)
            base=g("rev-parse","HEAD",cwd=src).stdout.strip()
            g("commit","--allow-empty","-qm","candidate",cwd=src);head=g("rev-parse","HEAD",cwd=src).stdout.strip()
            hooks=bare/"hooks"; (hooks/"target.json").write_text(json.dumps(self.policy(base,head)))
            hook=hooks/"pre-receive"; modefile=hooks/"fixture-only.json"
            hook.write_text("#!/bin/sh\nexec "+shlex.join([sys.executable,"-IB",str(Path(__file__).resolve()),"--fixture-entry",str(modefile)])+"\n");hook.chmod(0o755)
            for mode in ("draft","neutral","superseded","outage"):
                modefile.write_text(json.dumps({"base":base,"mode":mode}))
                rejected=g("push",bare,"HEAD:main",cwd=src,ok=False)
                self.assertNotEqual(rejected.returncode,0);self.assertIn("HOLD",rejected.stderr)
                self.assertEqual(g("rev-parse","refs/heads/main",cwd=bare).stdout.strip(),base)
            modefile.write_text(json.dumps({"base":base,"mode":"success"}))
            accepted=g("push",bare,"HEAD:main",cwd=src)
            self.assertIn("ALLOW LOCAL FF ONLY",accepted.stderr);self.assertEqual(g("rev-parse","refs/heads/main",cwd=bare).stdout.strip(),head)
            # A new commit with identical tree still does not share the pinned HEAD.
            g("commit","--allow-empty","-qm","same content, new SHA",cwd=src)
            other=g("push",bare,"HEAD:main",cwd=src,ok=False)
            self.assertNotEqual(other.returncode,0);self.assertEqual(g("rev-parse","refs/heads/main",cwd=bare).stdout.strip(),head)
            # Install actual production-mode hook ONLY on this same throwaway private repository.
            # Never replace its network reader. A stale pinned candidate must fail before any lookup.
            for filename in ("enforce.py","sponsor_gate.py","pre-receive"):
                shutil.copy2(HERE/filename,hooks/filename)
            actual=g("push",bare,"HEAD:main",cwd=src,ok=False)
            self.assertNotEqual(actual.returncode,0,actual.stderr)
            self.assertIn("HOLD: not the reviewed base/head/ref transaction",actual.stderr)
            self.assertEqual(g("rev-parse","refs/heads/main",cwd=bare).stdout.strip(),head)
    def test_shipped_entry_refuses_missing_policy_before_external_read(self):
        result=subprocess.run([sys.executable,"-IB",str(HERE/"enforce.py"),"--policy",str(HERE/"NO-SUCH-POLICY.json")],
                              input=b"",capture_output=True,timeout=3)
        self.assertEqual(result.returncode,1);self.assertIn(b"HOLD",result.stderr)
if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--fixture-entry":raise SystemExit(fixture_entry(sys.argv[2]))
    unittest.main()
