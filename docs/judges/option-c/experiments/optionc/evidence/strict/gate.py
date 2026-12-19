#!/usr/bin/env python3
"""Read-only companion commit-status prototype. Zero remote writes."""
import argparse
import datetime as dt
import json
import re
import subprocess
import time
import urllib.parse as url
import urllib.request as http
from concurrent.futures import ThreadPoolExecutor

GH = "https://api.github.com/repos/adarshnegii/night-shift-crash-paradox"
SONAR = "https://sonarcloud.io"
PROJECT = "adarshnegii_night-shift-crash-paradox"
FULL_NAME = "adarshnegii/night-shift-crash-paradox"
CONTEXT = "Crash Paradox / explicit Sonar approval"
APP = 12526
CHECK = "SonarCloud Code Analysis"
BASE = "main"
MAX_OBS_SECONDS = 30
MAX_BODY = 1048576
SHA = re.compile("[0-9a-f]{40}")
GATES = {"new_reliability_rating", "new_security_rating", "new_maintainability_rating",
         "new_duplicated_lines_density", "new_security_hotspots_reviewed"}

class Hold(Exception):
    pass

def require(b, reason):
    if not b:
        raise Hold(reason)

def iso(value):
    try:
        d = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        return d.timestamp() if d.tzinfo else None
    except (TypeError, AttributeError, ValueError, OverflowError):
        return None

def parse_json(raw):
    def unique(pairs):
        result = {}
        for k, v in pairs:
            require(k not in result, "duplicate JSON field")
            result[k] = v
        return result
    return json.loads(raw, object_pairs_hook=unique)

class NoRedirect(http.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise Hold("unexpected redirect")

def readonly(uri, use_gh=False):
    if use_gh and uri.startswith(GH + "/"):
        cp = subprocess.run(
            ["gh", "api", "--hostname", "github.com", "--method", "GET",
             uri.removeprefix("https://api.github.com/")],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            check=True, timeout=8)
        raw = cp.stdout
    else:
        request = http.Request(uri, headers={"Accept": "application/json",
                                   "Cache-Control": "no-cache, no-store",
                                   "User-Agent": "Crash-Paradox-Read-Only-Quality-Review"})
        with http.build_opener(NoRedirect()).open(request, timeout=8) as response:
            require(response.status == 200 and not response.headers.get("Warning"),
                    "fresh HTTPS response required")
            age = response.headers.get("Age")
            require(age is None or (age.isdigit() and int(age) <= MAX_OBS_SECONDS), "stale cached response")
            raw = response.read(MAX_BODY + 1)
    require(len(raw) <= MAX_BODY, "response exceeds maximum bound")
    return parse_json(raw)

def endpoints(number, sha):
    return {
        "pr": GH + f"/pulls/{number}",
        "current_base": GH + f"/git/ref/heads/{BASE}",
        "checks": GH + f"/commits/{sha}/check-runs?per_page=100&filter=all",
        "sonar_prs": SONAR + "/api/project_pull_requests/list?" + url.urlencode({"project": PROJECT}),
        "gate": SONAR + "/api/qualitygates/project_status?" + url.urlencode(
            {"projectKey": PROJECT, "pullRequest": number}),
    }

def pr_fingerprint(doc, number, sha):
    require(type(doc["number"]) is int and doc["number"] == number, "wrong PR")
    require(doc["state"] == "open" and doc["merged"] is False, "PR not open and unmerged")
    require(doc["head"]["sha"] == sha, "candidate SHA no longer at PR head")
    require(doc["base"]["ref"] == BASE and doc["base"]["repo"]["full_name"] == FULL_NAME, "wrong base")
    base = doc["base"]["sha"]
    require(isinstance(base, str) and SHA.fullmatch(base), "missing base SHA")
    merge = doc["merge_commit_sha"]
    require(merge is None or (isinstance(merge, str) and SHA.fullmatch(merge)), "bad merge snapshot SHA")
    require(type(doc["draft"]) is bool and doc["mergeable"] in [None, True, False] and
            isinstance(doc["mergeable_state"], str), "ambiguous PR state")
    return (base, merge, doc["draft"], doc["mergeable"], doc["mergeable_state"])

def check_fingerprint(doc, number, sha, now):
    require(isinstance(doc["check_runs"], list) and type(doc["total_count"]) is int and
            doc["total_count"] == len(doc["check_runs"]) and 0 < doc["total_count"] <= 100, "missing/incomplete check list")
    require(all(isinstance(r, dict) and type(r.get("id")) is int and r["id"] > 0 and
                isinstance(r.get("name"), str) and r.get("head_sha") == sha and
                isinstance(r.get("app"), dict) and type(r["app"].get("id")) is int
                for r in doc["check_runs"]), "malformed exact-SHA check list")
    runs = [r for r in doc["check_runs"] if r["app"]["id"] == APP and r["name"] == CHECK]
    require(runs and len({r["id"] for r in runs}) == len(runs), "no trusted check or duplicate run IDs")
    started = [(iso(r.get("started_at")), r) for r in runs]
    require(all(ts is not None and ts <= now + 5 for ts, _ in started), "missing/invalid check timestamp")
    require(all(r["status"] == "completed" for _, r in started), "trusted check pending or in progress")
    started.sort(key=lambda p:p[0])
    require(len(started) == 1 or started[-2][0] < started[-1][0], "ambiguous latest trusted check")
    ts, newest = started[-1]
    require(newest.get("conclusion") == "success", "latest trusted check is not explicit success")
    completed = iso(newest.get("completed_at"))
    require(completed is not None and ts <= completed <= now + 5, "invalid check completion")
    details = url.urlsplit(newest["details_url"])
    require(details.scheme == "https" and details.netloc == "sonarcloud.io" and
            details.path == "/dashboard" and not details.fragment and
            url.parse_qs(details.query) == {"id": [PROJECT], "pullRequest": [str(number)]},
            "trusted check details do not identify this Sonar project and PR")
    return newest["id"], ts, completed, tuple(sorted(
        (r["id"], r["status"], r.get("conclusion"), r.get("started_at"), r.get("completed_at"))
        for r in runs))

def sonar_fingerprint(prs, gate, number, sha, check_completed, now):
    require(isinstance(prs["pullRequests"], list), "malformed Sonar PR list")
    candidates = [r for r in prs["pullRequests"] if str(r["key"]) == str(number)]
    require(len(candidates) == 1, "missing or ambiguous Sonar PR record")
    pr = candidates[0]
    require(pr["commit"]["sha"] == sha and pr["status"]["qualityGateStatus"] == "OK",
            "Sonar PR record is wrong revision or not explicitly OK")
    analyzed = iso(pr.get("analysisDate"))
    require(analyzed is not None and analyzed <= now + 5 and analyzed <= check_completed + 5,
            "Sonar analysis is newer than trusted check or has invalid date")
    proj = gate["projectStatus"]
    require(proj["status"] == "OK" and proj.get("ignoredConditions") is False,
            "Sonar gate is not explicit non-ignored OK")
    conditions = proj["conditions"]
    require(isinstance(conditions, list) and len(conditions) == len(GATES) and
            {c["metricKey"] for c in conditions} == GATES and
            all(c["status"] == "OK" and isinstance(c.get("actualValue"), str) and
                isinstance(c.get("errorThreshold"), str) and c.get("comparator") in {"GT","LT"}
                for c in conditions), "missing, changed, or non-OK Sonar conditions")
    # Different PR analyses with same SHA/status are caught when analysisDate differs.
    return (analyzed, tuple(sorted((c["metricKey"], c["status"], c["actualValue"],
                                   c["comparator"], c["errorThreshold"]) for c in conditions)))

def snapshot(read, number, sha, now):
    uris = endpoints(number, sha)
    with ThreadPoolExecutor(max_workers=len(uris)) as pool:
        answers = dict(zip(uris, pool.map(read, uris.values()), strict=True))
    pr = pr_fingerprint(answers["pr"], number, sha)
    branch = answers["current_base"]
    require(branch["ref"] == f"refs/heads/{BASE}" and branch["object"]["type"] == "commit",
            "wrong or malformed protected base ref")
    base = branch["object"]["sha"]
    require(isinstance(base, str) and SHA.fullmatch(base), "bad protected base SHA")
    compare = read(GH + f"/compare/{base}...{sha}")
    compare_bases = (compare["base_commit"]["sha"], compare["merge_base_commit"]["sha"])
    require(all(isinstance(s, str) and SHA.fullmatch(s) for s in compare_bases) and
            compare_bases[0] == base, "comparison did not describe exact protected base")
    comparison = (compare["status"], compare["ahead_by"], compare["behind_by"])
    require(comparison[0] in {"identical", "ahead", "behind", "diverged"} and
            all(type(v) is int and v >= 0 for v in comparison[1:]), "invalid comparison")
    up_to_date = comparison[0] == "ahead" and comparison[1] > 0 and comparison[2] == 0 and compare_bases[1] == base
    github = check_fingerprint(answers["checks"], number, sha, now())
    sonar = sonar_fingerprint(answers["sonar_prs"], answers["gate"], number, sha, github[2], now())
    return pr, base, comparison, up_to_date, github, sonar

def evaluate(number, sha, read=readonly, now=time.time, elapsed=time.monotonic):
    """No status posting. Map only stable verified REVIEW to proposed status success."""
    output = {"decision": "HOLD", "merge_authority": False, "status_write": False,
              "suggested_commit_status": {"context": CONTEXT, "state": "failure"},
              "pr": number, "expected_head": sha, "sonar_app": APP}
    try:
        require(type(number) is int and 0 < number < 2**31 and isinstance(sha, str)
                and SHA.fullmatch(sha), "require fixed PR number and full lowercase SHA")
        start = elapsed()
        a = snapshot(read, number, sha, now)
        b = snapshot(read, number, sha, now)
        require(elapsed() - start <= MAX_OBS_SECONDS, "observation window exceeded")
        require(a == b, "PR, latest check, or Sonar state changed during observation")
        pr, current_base, comparison, up_to_date, github, sonar = b
        pr_base, merge, draft, mergeable, state = pr
        blockers = (["draft PR"] if draft else []) + (
            ["PR-reported base differs from live protected branch"] if pr_base != current_base else []
        ) + (["head is not ahead of the exact current base"] if not up_to_date else []) + (
            ["no clean/testable merge snapshot"] if not merge or mergeable is not True
            or state not in {"clean", "blocked"} else []
        )
        # "blocked" may simply be waiting for this very companion status. GitHub keeps
        # authority over all other required checks; this app is not a merge broker.
        move = "failure" if blockers else "success"
        output.update({"decision": "REVIEW", "reason": "explicit Sonar success confirmed twice",
                       "suggested_commit_status": {"context": CONTEXT, "state": move},
                       "check_id": github[0], "pr_reported_base_sha": pr_base,
                       "current_base_sha": current_base, "comparison_status": comparison[0],
                       "ahead_by": comparison[1], "behind_by": comparison[2],
                       "github_test_merge_sha": merge, "pr_draft": draft,
                       "github_mergeable": mergeable, "github_mergeable_state": state,
                       "blockers_outside_quality": blockers,
                       "analysis_time": dt.datetime.fromtimestamp(sonar[0], dt.timezone.utc).isoformat()})
    except Hold as e:
        output["reason"] = str(e)
    except (KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError, AttributeError, OverflowError):
        output["reason"] = "read failure or malformed/ambiguous response"
    if isinstance(sha, str) and SHA.fullmatch(sha) and type(number) is int and 0 < number < 2**31:
        output["advisory_status_sequence"] = [
            {"target_sha": sha, "context": CONTEXT, "state": "pending"},
            {"target_sha": sha, **output["suggested_commit_status"]},
        ]
    output["observed_at"] = dt.datetime.fromtimestamp(now(), dt.timezone.utc).isoformat()
    return output

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pr", required=True, type=int)
    parser.add_argument("--sha", required=True)
    parser.add_argument("--github-readonly-gh", action="store_true",
                        help="use existing GitHub CLI sign-in for fixed public GET endpoints only")
    args = parser.parse_args()
    out = evaluate(args.pr, args.sha, lambda uri: readonly(uri, args.github_readonly_gh))
    print(json.dumps(out, sort_keys=True, indent=2))
    return 0 if out["decision"] == "REVIEW" else 2

if __name__ == "__main__":
    raise SystemExit(main())

