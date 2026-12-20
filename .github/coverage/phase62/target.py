"""Resolve a maintainer-selected scan target from trusted GitHub API data."""
import argparse
import json
import re
import sys

SHA = re.compile("[0-9a-f]{40}")
BRANCH = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,127}")
REPO_ID = 1501149136

def require(ok, why):
    if not ok:
        raise ValueError(why)

def target(head, base, live_main, number=0, pr=None):
    require(all(SHA.fullmatch(x) for x in (head, base, live_main)), "invalid expected Git revision")
    require(base == live_main, "base moved")
    if number == 0:
        require(head == base and pr is None, "main target differs from protected main")
        return dict(head=head, base=base, branch="main", pr=0)
    require(pr is not None and 0 < number <= 99999999 and pr["number"] == number, "wrong PR")
    require(pr["state"] == "open" and pr["draft"] is False and pr["merged"] is False, "PR is not open and ready")
    h,b=pr["head"],pr["base"]
    require(h["repo"]["id"] == b["repo"]["id"] == REPO_ID, "fork or wrong repository")
    require(h["sha"] == head and b["sha"] == base and b["ref"] == "main", "PR source or target changed")
    ref=h["ref"]
    require(isinstance(ref,str) and BRANCH.fullmatch(ref) and ref != "main", "unsupported PR branch")
    require(not any(x in ref for x in ("..","//","@{")) and not ref.endswith(("/",".",".lock")), "unsupported PR branch")
    return dict(head=head,base=base,branch=ref,pr=number)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--head",required=True)
    p.add_argument("--base",required=True)
    p.add_argument("--main",required=True)
    p.add_argument("--pr",type=int,default=0)
    a=p.parse_args()
    try:
        print(json.dumps(target(a.head,a.base,a.main,a.pr,json.load(sys.stdin) if a.pr else None),sort_keys=True))
    except (ValueError,KeyError,TypeError) as e:
        sys.exit("HOLD: "+str(e))
