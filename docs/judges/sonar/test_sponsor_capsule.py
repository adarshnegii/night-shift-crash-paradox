"""Negative controls mutate a recorded packet; this never touches the APIs."""
import base64
import copy
import hashlib
import json
import unittest
from pathlib import Path
from unittest.mock import patch
import sponsor_capsule as c

class Capsule(unittest.TestCase):
    def setUp(self):
        self.r=json.loads(Path(__file__).with_name("sonar.capsule.json").read_text())
    def mutate(self,section,key,value):
        r=copy.deepcopy(self.r);r[section][key]=value;return r
    def fail(self,section,key,value):
        with self.assertRaises(c.Hold):
            c.verify_shape(self.mutate(section,key,value))
    def test_observed_capsule_is_allowlisted(self): c.verify_shape(self.r)
    def test_stale_sha(self): self.fail("scope","candidateSha","a"*40)
    def test_different_parent(self): self.fail("scope","baseSha","a"*40)
    def test_base_is_not_final_main_attestation(self): self.fail("limitations","mainGateVerified",True)
    def test_raw_receipts_not_attested(self): self.fail("tirion","rawReceiptExported",True)
    def test_native_vortex_not_attested(self): self.fail("tirion","nativeVortexVerified",True)
    def test_reject_extra_material(self): self.fail("sonar","rawLogs","not allowed")
    def test_wrong_app(self): self.fail("gitHub","appId",12527)
    def test_wrong_check(self): self.fail("gitHub","checkId",22)
    def test_wrong_pr(self): self.fail("scope","pullRequest",2)
    def test_no_disguised_boolean_count(self): self.fail("sonar","openIssueCount",False)
    def test_out_of_order_analysis(self): self.fail("sonar","analysisAt","2026-12-18T00:00:00Z")
    def test_review_does_not_treat_report_exhaustive(self): self.fail("limitations","releaseApproval",True)
    def test_candidate_bytes_checked_independently(self):
        body=b"a controlled different body"
        candidate={"path":"candidate.py","type":"file","encoding":"base64",
            "content":base64.b64encode(body).decode(),"size":len(body)}
        commit={"sha":c.SHA,"parents":[{"sha":c.PARENT}],"files":[{"filename":"candidate.py"}]}
        gh={"id":c.CHECK,"name":c.NAME,"app":{"id":c.APP},"head_sha":c.SHA,"html_url":c.RUN,
            "details_url":c.DASHBOARD,"status":"completed","conclusion":"success","pull_requests":[
                {"number":c.P,"head":{"sha":c.SHA}, "base":{"sha":c.PARENT,"ref":"main"}}],
            "started_at":"2026-12-18T07:44:43Z","completed_at":"2026-12-18T07:45:05Z"}
        with self.assertRaisesRegex(c.Hold,"bytes mismatch"): c.git_view(gh,commit,candidate)
        with patch.object(c,"DIGEST",hashlib.sha256(body).hexdigest()):
            self.assertEqual(c.git_view(gh,commit,candidate)["byteCount"],len(body))
            gh["pull_requests"][0]["base"]["sha"]="a"*40
            with self.assertRaisesRegex(c.Hold,"base mismatch"): c.git_view(gh,commit,candidate)
