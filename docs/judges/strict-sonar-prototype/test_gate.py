import copy
import unittest
from gate import APP, CHECK, FULL_NAME, GATES, PROJECT, evaluate, endpoints, parse_json

NUM=4
SH="a"*40
OTHER="b"*40
NOW=1797706800
BASE_SHA="c"*40
COMPARE_KEY="compare"
uris=endpoints(NUM, SH)
names={v:k for k,v in uris.items()}
names[next(x for x in uris.values() if "/pulls/" in x).rsplit("/pulls/",1)[0]+f"/compare/{BASE_SHA}...{SH}"]=COMPARE_KEY

def evidence():
    r={"id":1,"name":CHECK,"head_sha":SH,"started_at":"2026-12-19T18:30:00Z",
       "completed_at":"2026-12-19T18:32:00Z","conclusion":"success","status":"completed",
       "app":{"id":APP},"details_url":"https://sonarcloud.io/dashboard?id="+PROJECT+"&pullRequest=4"}
    return {
        "pr":{"number":NUM,"state":"open","merged":False,"draft":False,"mergeable":True,
              "mergeable_state":"clean","merge_commit_sha":"d"*40,"head":{"sha":SH},
              "base":{"ref":"main","sha":"c"*40,"repo":{"full_name":FULL_NAME}}},
        "current_base":{"ref":"refs/heads/main","object":{"type":"commit","sha":BASE_SHA}},
        COMPARE_KEY:{"base_commit":{"sha":BASE_SHA},"merge_base_commit":{"sha":BASE_SHA},
                     "status":"ahead","ahead_by":1,"behind_by":0},
        "checks":{"total_count":1,"check_runs":[r]},
        "sonar_prs":{"pullRequests":[{"key":"4","commit":{"sha":SH},"status":{"qualityGateStatus":"OK"},
                                     "analysisDate":"2026-12-19T18:31:00+0000"}]},
        "gate":{"projectStatus":{"status":"OK","ignoredConditions":False,
               "conditions":[{"metricKey":m,"status":"OK","actualValue":"0","errorThreshold":"1",
                              "comparator":"GT"} for m in sorted(GATES)]}},
    }

class StrictGate(unittest.TestCase):
    def outcome(self, d=None, second=None, elapsed=None):
        if d is None: d=evidence()
        counts={}
        def read(uri):
            key=names[uri]
            counts[key]=counts.get(key,0)+1
            value=(second if second is not None and counts[key]>1 else d)[key]
            if isinstance(value,Exception): raise value
            return value
        return evaluate(NUM, SH, read, now=lambda:NOW, elapsed=elapsed or (lambda:100))

    def hold(self, d, contains=None):
        out=self.outcome(d)
        self.assertEqual(out["decision"],"HOLD",out)
        self.assertEqual(out["suggested_commit_status"]["state"],"failure")
        self.assertFalse(out["merge_authority"])
        if contains: self.assertIn(contains,out["reason"])

    def test_positive(self):
        out=self.outcome()
        self.assertEqual(out["decision"],"REVIEW",out)
        self.assertEqual(out["suggested_commit_status"]["state"],"success")
        self.assertEqual(out["check_id"],1)
        self.assertFalse(out["merge_authority"])
        self.assertFalse(out["status_write"])

    def test_draft_and_behind_are_quality_positive_but_not_mergeable(self):
        d=evidence()
        d["pr"].update(draft=True,mergeable_state="behind")
        out=self.outcome(d)
        self.assertEqual(out["decision"],"REVIEW")
        self.assertEqual(len(out["blockers_outside_quality"]),2)
        self.assertEqual(out["suggested_commit_status"]["state"],"failure")
        self.assertFalse(out["merge_authority"])

    def test_base_drift_blocks_positive_status_not_quality_review(self):
        d=evidence(); d["pr"]["base"]["sha"]="f"*40
        result=self.outcome(d)
        self.assertEqual(result["decision"],"REVIEW")
        self.assertEqual(result["pr_reported_base_sha"],"f"*40)
        self.assertEqual(result["current_base_sha"],BASE_SHA)
        self.assertEqual(result["advisory_status_sequence"][-1]["state"],"failure")
        self.assertIn("differs",result["blockers_outside_quality"][0])

    def test_diverged_head_blocks_positive_status_even_if_pr_base_matches(self):
        d=evidence(); d[COMPARE_KEY].update(status="diverged",behind_by=2)
        self.assertEqual(self.outcome(d)["suggested_commit_status"]["state"],"failure")

    def test_waiting_on_other_required_rules_does_not_deadlock_companion(self):
        d=evidence(); d["pr"]["mergeable_state"]="blocked"
        result=self.outcome(d)
        self.assertEqual(result["suggested_commit_status"]["state"],"success")
        self.assertFalse(result["merge_authority"])
        self.assertEqual(result["advisory_status_sequence"],
            [{"target_sha":SH,"context": result["suggested_commit_status"]["context"],"state":x}
             for x in ["pending","success"]])

    def test_nonconflict_free_unknown_snapshot_does_not_emit_success(self):
        for change in ({"mergeable":None},{"merge_commit_sha":None},{"mergeable":False}):
            with self.subTest(change=change):
                d=evidence(); d["pr"].update(change)
                self.assertEqual(self.outcome(d)["suggested_commit_status"]["state"],"failure")

    def test_missing(self):
        d=evidence(); d["checks"]={"total_count":0,"check_runs":[]}
        self.hold(d,"incomplete")

    def test_truncated(self):
        d=evidence(); d["checks"]["total_count"]=2
        self.hold(d,"incomplete")

    def test_wrong_head(self):
        d=evidence(); d["pr"]["head"]["sha"]=OTHER
        self.hold(d,"no longer")

    def test_wrong_base(self):
        d=evidence(); d["pr"]["base"]["ref"]="other"
        self.hold(d,"wrong base")

    def test_wrong_app_and_check_name(self):
        for update in [{"app":{"id":42}},{"name":"Arbitrary CI"}]:
            with self.subTest(update=update):
                d=evidence(); d["checks"]["check_runs"][0].update(update); self.hold(d,"no trusted")

    def test_check_for_other_head(self):
        d=evidence(); d["checks"]["check_runs"][0]["head_sha"]=OTHER
        self.hold(d,"malformed exact-SHA")

    def test_nonpositive_conclusions(self):
        for conclusion in ("neutral","skipped","failure","cancelled","stale","action_required","timed_out",None):
            with self.subTest(conclusion=conclusion):
                d=evidence(); d["checks"]["check_runs"][0]["conclusion"]=conclusion
                self.hold(d,"not explicit success")

    def successor(self, **kw):
        d=evidence()
        checks=d["checks"]
        newer=dict(checks["check_runs"][0],id=2,
                   started_at="2026-12-19T18:35:00Z",completed_at="2026-12-19T18:37:00Z")
        newer.update(kw)
        checks.update(total_count=2,check_runs=[newer,*checks["check_runs"]])
        return d

    def test_later_pending_blocks_older_success(self):
        self.hold(self.successor(status="in_progress",conclusion=None,completed_at=None),"in progress")

    def test_later_failure_supersedes_success(self):
        self.hold(self.successor(conclusion="failure"),"not explicit success")

    def test_later_positive_supersedes_failure(self):
        d=self.successor(); d["checks"]["check_runs"][1]["conclusion"]="failure"
        self.assertEqual(self.outcome(d)["check_id"],2)

    def test_ambiguous_latest_and_duplicate_id(self):
        self.hold(self.successor(started_at="2026-12-19T18:30:00Z"),"ambiguous latest")
        self.hold(self.successor(id=1),"duplicate")

    def test_wrong_check_project(self):
        d=evidence(); d["checks"]["check_runs"][0]["details_url"]="https://sonarcloud.io/dashboard?id=imposter&pullRequest=4"
        self.hold(d,"identify")

    def test_sonar_unknown_or_failed(self):
        for gate in ("ERROR","NONE","WARN",None):
            with self.subTest(gate=gate):
                d=evidence(); d["gate"]["projectStatus"]["status"]=gate
                self.hold(d,"non-ignored OK")

    def test_failed_ignored_and_missing_conditions(self):
        for change in ({"ignoredConditions":True},{"conditions":[]},
                       {"conditions":[{"metricKey":"forged","status":"OK"}]*5}):
            with self.subTest(change=change):
                d=evidence(); d["gate"]["projectStatus"].update(change); self.hold(d)

    def test_conflicting_or_missing_sonar_pr(self):
        d=evidence(); d["sonar_prs"]["pullRequests"].append(copy.deepcopy(d["sonar_prs"]["pullRequests"][0]))
        self.hold(d,"missing or ambiguous")
        d["sonar_prs"]["pullRequests"]=[]
        self.hold(d,"missing or ambiguous")

    def test_stale_revision_despite_success(self):
        d=evidence(); d["sonar_prs"]["pullRequests"][0]["commit"]["sha"]=OTHER
        self.hold(d,"wrong revision")

    def test_same_sha_older_check_than_analysis(self):
        d=evidence(); d["sonar_prs"]["pullRequests"][0]["analysisDate"]="2026-12-19T18:33:00Z"
        self.hold(d,"newer than trusted check")

    def test_second_snapshot_different_base_or_analysis_is_hold(self):
        for k in ("pr","sonar_prs","gate"):
            with self.subTest(k=k):
                d=evidence(); other=copy.deepcopy(d)
                if k=="pr": other[k]["base"]["sha"]="f"*40
                if k=="sonar_prs": other[k]["pullRequests"][0]["analysisDate"]="2026-12-19T18:31:05Z"
                if k=="gate": other[k]["projectStatus"]["conditions"][0]["actualValue"]="0.1"
                out=self.outcome(d,other)
                self.assertEqual(out["decision"],"HOLD",out)
                self.assertIn("changed",out["reason"])

    def test_stale_observation_window(self):
        ticks=iter((10,41))
        out=self.outcome(elapsed=lambda:next(ticks))
        self.assertEqual(out["decision"],"HOLD")
        self.assertIn("observation window",out["reason"])

    def test_read_error_fails_closed(self):
        for name in uris:
            with self.subTest(name=name):
                d=evidence(); d[name]=TimeoutError("unavailable"); self.hold(d,"read failure")

    def test_bad_cli_argument_never_reads(self):
        out=evaluate(NUM,"not-a-full-sha",lambda uri:self.fail("network read"))
        self.assertEqual(out["decision"],"HOLD")

    def test_duplicate_json_keys_rejected(self):
        with self.assertRaisesRegex(Exception,"duplicate JSON field"):
            parse_json(b'{"conclusion":"failure","conclusion":"success"}')

if __name__ == "__main__":
    unittest.main()

