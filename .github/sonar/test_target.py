"""Offline exact-target acceptance; no GitHub or Sonar requests."""
import unittest
from target import target, REPO_ID

H, B = "a"*40, "b"*40
def current():
    repo = {"id":REPO_ID}
    return dict(number=9,state="open",draft=False,merged=False,
                head=dict(sha=H,repo=repo,ref="feature/reviewed"),
                base=dict(sha=B,repo=repo,ref="main"))

class Selection(unittest.TestCase):
    def test_main_and_same_repo_pr(self):
        self.assertEqual(target(B,B,B),dict(head=B,base=B,branch="main",pr=0))
        self.assertEqual(target(H,B,B,9,current()),dict(head=H,base=B,branch="feature/reviewed",pr=9))

    def test_main_and_pr_ref_drift(self):
        for args in ((H,B,B), (B,B,H), (H,B,H,9,current()), (B,B,B,9,current())):
            with self.subTest(args=args),self.assertRaises(ValueError):
                target(*args)

    def test_wrong_repository_or_pr_state_holds(self):
        for edits in (
          dict(head={"sha":H,"repo":{"id":2},"ref":"feature/reviewed"}),
          dict(base={"sha":B,"repo":{"id":2},"ref":"main"}),
          dict(base={"sha":B,"repo":{"id":REPO_ID},"ref":"release"}),
          dict(draft=True),dict(state="closed"),dict(merged=True),dict(number=15)):
            p=current()
            p.update(edits)
            with self.subTest(edits=edits), self.assertRaises(ValueError):
                target(H,B,B,9,p)
