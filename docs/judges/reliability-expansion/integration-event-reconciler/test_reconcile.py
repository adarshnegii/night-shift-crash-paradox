import datetime as dt, json, pathlib, sqlite3, subprocess, sys, tempfile, unittest, uuid
import reconcile as r
H,B="c"*40,"b"*40
R={"full_name":r.REPO}
def event(h=H):
    return {"repository":R,"number":4,"action":"synchronize","pull_request":{"state":"open","draft":False,"base":{"repo":R,"ref":"main","sha":B},"head":{"repo":R,"sha":h}}}
def observation(pr,head):
    return dict(observed_at=dt.datetime.fromtimestamp(1000,dt.timezone.utc).isoformat(),decision="REVIEW",pr=pr,expected_head=head,current_base_sha=B,pr_reported_base_sha=B,sonar_app=12526,check_id=4,pr_draft=False,github_mergeable=True,github_mergeable_state="clean",comparison_status="ahead",behind_by=0,ahead_by=1,blockers_outside_quality=[],merge_authority=False,status_write=False,suggested_commit_status={"context":r.CTX,"state":"success"})
class Checks(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.p=pathlib.Path(self.t.name)/"scheduler.sqlite"
        self.c=r.db(self.p);self.addCleanup(self.c.close);self.id=str(uuid.uuid4())
        self.v=r.ingest(self.c,self.id,"pull_request",event())
    def ingest(self,ev,p):return r.ingest(self.c,str(uuid.uuid4()),ev,p,now=lambda:1000)
    def runq(self,f=observation,gen=1):return r.refresh(self.c,gen,f,now=lambda:1000)
    def test_positive_is_never_merge_or_writable_status(self):
        q=self.runq(); self.assertEqual(q["decision"],"PR_HEAD_QUALITY_REVIEW_ONLY")
        self.assertFalse(any(q[k] for k in r.ALWAYS))
        self.assertEqual(r.state(self.c,lambda:1030)["decision"],"HOLD")
        self.assertEqual(r.state(self.c,lambda:999)["decision"],"HOLD")
    def test_duplicate_restart_idempotent_conflict_not_accepted(self):
        self.runq();c2=r.db(self.p)
        try:
            q=r.ingest(c2,self.id,"pull_request",event(),lambda:1000)
            self.assertEqual(q["generation"],1); self.assertEqual(q["decision"],"PR_HEAD_QUALITY_REVIEW_ONLY")
            with self.assertRaises(ValueError):r.ingest(c2,self.id,"pull_request",event("d"*40))
        finally:c2.close()
    def test_new_notice_beats_in_flight_observation(self):
        def slow(pr,h):
            self.ingest("push",{"repository":R,"ref":"refs/heads/main"})
            return observation(pr,h)
        q=self.runq(slow);self.assertEqual((q["generation"],q["decision"],q["attempt"]),(2,"HOLD","superseded"))
    def test_same_generation_later_refresh_holds(self):
        def slow(pr,h):
            def offline(*_):raise OSError()
            self.assertEqual(self.runq(offline)["decision"],"HOLD")
            return observation(pr,h)
        self.assertEqual(self.runq(slow)["attempt"],"superseded"); self.assertEqual(r.state(self.c)["decision"],"HOLD")
    def test_delivered_sonar_success_never_trusted(self):
        self.runq();self.ingest("check_run",{"repository":R,"check_run":{"app":{"id":12526},"conclusion":"success"}})
        self.assertEqual(r.state(self.c)["decision"],"HOLD")
    def test_unsupported_targets_fail_without_external_read(self):
        for name,p in [("merge_group",{"repository":R}),("push",{"repository":R,"ref":"refs/heads/main"}),("not-supported",{"repository":R})]:
            v=self.ingest(name,p); self.assertEqual(self.runq(lambda *_:self.fail(),v["generation"])["attempt"],"not-current-or-unsupported")
    def test_negative_read_decisions(self):
        for fields in [{"sonar_app":22},{"pr":1},{"expected_head":"f"*40},{"pr_draft":True},{"github_mergeable_state":"blocked"},{"current_base_sha":"d"*40},{"observed_at":"1970-01-01T00:00:01+00:00"},{"decision":"HOLD"}]:
            o=observation(4,H);o.update(fields)
            with self.subTest(fields=fields):self.assertEqual(self.runq(lambda *_:o)["decision"],"HOLD")
    def test_cli_event_restart_show(self):
        cmd=[sys.executable,"-IB",str(pathlib.Path(__file__).with_name("reconcile.py")),str(self.p)]
        e=subprocess.run(cmd+["event",str(uuid.uuid4()),"pull_request"],input=json.dumps(event("d"*40)),capture_output=True,text=True)
        self.assertEqual((e.returncode,json.loads(e.stdout)["decision"]),(2,"HOLD"))
        s=subprocess.run(cmd+["show"],text=True,capture_output=True);self.assertEqual(json.loads(s.stdout)["generation"],2)
if __name__=="__main__":unittest.main()
