#!/usr/bin/env python3
"""Public, read-only SonarQube observation; never changes an issue, repo or gate."""
import argparse
import json
import re
import sys
from datetime import datetime, timezone
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

KEY = "adarshnegii_night-shift-crash-paradox"
REPO = "https://github.com/adarshnegii/night-shift-crash-paradox"
BASIS = "https://sonarcloud.io"
SHA = re.compile(r"[0-9a-f]{40}")
ID = re.compile(r"[A-Za-z0-9_-]{5,100}")
RULE = re.compile(r"python:S[0-9]+")
DEFAULT_SHA = "d4d2b6c76d1d05893df0375686a74ccb2b8f8ba1"
MAX_ISSUES = 100

class Hold(Exception):
    """Insufficient or inconsistent evidence."""

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise Hold("Unexpected API redirect")

def api(path, query):
    # Fixed host + path. No Authorization, cookies or direct model execution.
    url = BASIS + "/api/" + path + "?" + urlencode(query)
    req = Request(url, headers={"Accept":"application/json","Cache-Control":"no-cache","User-Agent":"crash-paradox-public-read/1"})
    with build_opener(NoRedirect()).open(req, timeout=12) as stream:
        if stream.headers.get_content_type() != "application/json":
            raise Hold("Unexpected content type")
        data = stream.read(4 * 1024 * 1024 + 1)
        if len(data) > 4 * 1024 * 1024:
            raise Hold("Result too large")
    return json.loads(data)

def frame(data, pr, sha):
    rs = [r for r in data["pullRequests"] if r.get("key") == str(pr)]
    if len(rs) != 1:
        raise Hold("Requested PR not uniquely identified")
    r = rs[0]
    if (r["commit"]["sha"] != sha or r["url"] != f"{REPO}/pull/{pr}" or
            r.get("base") != "main" or r.get("target") != "main"):
        raise Hold("Candidate or PR identity mismatch")
    gate = r["status"]["qualityGateStatus"]
    t = r["analysisDate"]
    if gate not in ("OK","ERROR","WARN","NONE") or not isinstance(t,str):
        raise Hold("Missing analysis state")
    dt = datetime.fromisoformat(t)
    if dt.tzinfo is None:
        raise Hold("Analysis date missing timezone")
    return (r["commit"]["sha"], t, gate)

def observe(get=api, pr=1, sha=DEFAULT_SHA):
    if type(pr) is not int or not 0 < pr <= 999999 or not SHA.fullmatch(sha):
        raise Hold("Invalid exact revision or PR")
    def snapshot():
        return frame(get("project_pull_requests/list",{"project":KEY}),pr,sha)
    a = snapshot()
    result = get("issues/search",dict(componentKeys=KEY,pullRequest=pr,resolved="false",p=1,ps=MAX_ISSUES))
    page = result["paging"]
    total = page["total"]
    rows = result["issues"]
    if (type(total) is not int or total < 0 or total > MAX_ISSUES or
        page["pageIndex"] != 1 or page["pageSize"] != MAX_ISSUES or
        not isinstance(rows,list) or len(rows) != total or
        ("total" in result and (type(result["total"]) is not int or result["total"] != total))):
        raise Hold("Incomplete or inconsistent issue page")
    seen, packets = set(), []
    for it in rows:
        k = it["key"]
        if not isinstance(k,str) or not ID.fullmatch(k) or k in seen or it["project"] != KEY:
            raise Hold("Untrusted or inconsistent issue identity")
        seen.add(k)
        component = it["component"]
        if not isinstance(component,str) or not component.startswith(KEY + ":"):
            raise Hold("Unexpected issue component")
        if not (component == KEY + ":candidate.py" and it.get("type") == "CODE_SMELL"
                and isinstance(it.get("rule"),str) and RULE.fullmatch(it["rule"])
                and it.get("status") in ("OPEN","CONFIRMED","REOPENED") and not it.get("resolution")):
            continue
        if type(it.get("line")) is not int or not 0 < it["line"] <= 1000000:
            continue
        # Omit untrusted free-text messages, snippets, authors and raw logs.
        packets.append({"issue":k,"rule":it["rule"],"path":"candidate.py","line":it["line"],
                        "source":BASIS+"/project/issues?"+urlencode(dict(id=KEY,pullRequest=pr,issues=k))})
    if a != snapshot():
        raise Hold("Analysis changed during observation")
    status = "NO_OPEN_FINDINGS" if total == 0 else ("FINDINGS_FOR_REVIEW" if packets else "NO_IN_SCOPE_FINDINGS")
    return {"schema":"crash-paradox.sonar-feedback.v1","observation":status,
            "observed_at":datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "scope":{"project":KEY,"pr":pr,"base":"main","sha":sha},
            "analysis_at":a[1],"reported_gate":a[2],"open_issues":total,
            "eligible":packets,"out_of_scope":total-len(packets),
            "action":"Review candidate.py findings against their official Sonar rules before sending a bounded edit request." if packets
                     else "No Sonar repair request. Preserve the separate behavioral and quality-gate decisions.",
            "not_authority_for":"accept, merge, submit, close issue or initiate paid calls"}

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--pr',type=int,default=1)
    p.add_argument('--sha',default=DEFAULT_SHA)
    args=p.parse_args(argv)
    try:
        report=observe(pr=args.pr,sha=args.sha)
    except (Hold,KeyError,ValueError,TypeError,AttributeError,OSError,URLError) as exc:
        print(json.dumps({"schema":"crash-paradox.sonar-feedback.v1","observation":"HOLD","reason":
            str(exc) if isinstance(exc,Hold) else "Public evidence unavailable or malformed","eligible":[]},indent=2))
        return 2
    print(json.dumps(report,indent=2))
    return 0

if __name__ == '__main__':
    sys.exit(main())
