#!/usr/bin/env python3
"""Private FF-only Git receiver policy. No status writes, no merge API, no model."""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import time
from pathlib import Path

PIN = "dc46ae44a4e3fe059630d3c00035d1eddeed8d28a84ea21812f1cb447ce13e10"
SHA = re.compile(r"[0-9a-f]{40}")
CTX = "Crash Paradox / explicit Sonar approval"
REF = "refs/heads/main"
ZERO = "0" * 40
MAX_POLICY_BYTES = 4096

class Deny(Exception):
    pass

def must(ok, why):
    if not ok:
        raise Deny(why)

def sha(s):
    return type(s) is str and SHA.fullmatch(s) and s != ZERO

def unique(pairs):
    result = {}
    for key, value in pairs:
        must(key not in result, "duplicate policy field")
        result[key] = value
    return result

def bound_update(policy, update):
    must(type(policy) is dict and set(policy) == {"pr","base","head"}, "invalid administrator policy")
    pr, base, head = (policy[k] for k in ("pr","base","head"))
    must(type(pr) is int and 0 < pr < 2**31 and sha(base) and sha(head) and base != head,
         "invalid administrator pins")
    must(type(update) is bytes and len(update) <= 256, "unexpected ref transaction")
    fields = update.decode("ascii").splitlines()
    must(len(fields) == 1, "one exact ref transaction required")
    must(fields[0] == f"{base} {head} {REF}", "not the reviewed base/head/ref transaction")
    return pr, base, head

def git_ff(base, head):
    def run(*args):
        return subprocess.run(["git", "--no-replace-objects", *args], stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=8, check=True).stdout.strip()
    return (run("cat-file", "-t", base) == b"commit" and run("cat-file", "-t", head) == b"commit"
            and run("merge-base", "--is-ancestor", base, head) == b"")

def evaluate_sponsor(pr, head):
    # Read once, verify and load the very same bytes, from outside the candidate checkout.
    raw = Path(__file__).resolve().with_name("sponsor_gate.py").read_bytes()
    must(hashlib.sha256(raw).hexdigest() == PIN, "independent evaluator pin mismatch")
    namespace = {"__name__": "private_pinned_sponsor"}
    exec(compile(raw, "<reviewed sponsor gate>", "exec"), namespace)  # trusted immutable program only
    return namespace["evaluate"](pr, head)

def admit(update, policy, read=evaluate_sponsor, fast_forward=git_ff, clock=time.time, monotonic=time.monotonic):
    start = monotonic()
    pr, base, head = bound_update(policy, update)
    must(fast_forward(base, head), "exact fast-forward not established")
    observation = read(pr, head)
    must(type(observation) is dict and observation.get("decision") == "REVIEW"
         and observation.get("expected_head") == head and type(observation.get("pr")) is int
         and observation["pr"] == pr and observation.get("sonar_app") == 12526,
         "no independent exact-head quality verdict")
    must(observation.get("current_base_sha") == observation.get("pr_reported_base_sha") == base
         and observation.get("pr_draft") is False and observation.get("github_mergeable") is True
         and observation.get("github_mergeable_state") == "clean"
         and sha(observation.get("github_test_merge_sha"))
         and observation.get("comparison_status") == "ahead" and type(observation.get("ahead_by")) is int
         and observation["ahead_by"] > 0 and type(observation.get("behind_by")) is int
         and observation["behind_by"] == 0, "protected base, draft or PR eligibility mismatch")
    must(observation.get("suggested_commit_status") == {"context": CTX, "state": "success"}
         and observation.get("blockers_outside_quality") == []
         and type(observation.get("check_id")) is int and observation["check_id"] > 0
         and observation.get("merge_authority") is False and observation.get("status_write") is False,
         "no explicit positive independent companion decision")
    stamp = dt.datetime.fromisoformat(observation["observed_at"].replace("Z", "+00:00"))
    must(stamp.tzinfo is not None and 0 <= clock() - stamp.timestamp() <= 30
         and 0 <= monotonic() - start <= 30, "observation is not fresh")
    return head, observation["check_id"]

def policy_bytes(path):
    # Git starts receive hooks in $GIT_DIR, not necessarily beside this module.
    # The CLI confirms the location; it never supplies a path to open.
    target = Path("hooks/target.json")
    must(Path(path) in (target, Path.cwd() / target), "unexpected administrator policy location")
    git_dir = subprocess.run(["git", "--no-replace-objects", "rev-parse", "--absolute-git-dir"],
                             stdin=subprocess.DEVNULL, capture_output=True, timeout=8, check=True).stdout
    must(git_dir == os.getcwdb() + b"\n", "not in the receiver Git directory")

    def check_owner(info):
        must(info.st_uid in (0, os.geteuid()) and not info.st_mode & (stat.S_IWGRP | stat.S_IWOTH),
             "unsafe administrator policy ownership or permissions")

    check_owner(os.stat("."))
    hooks = os.open("hooks", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        check_owner(os.fstat(hooks))
        fd = os.open("target.json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY,
                     dir_fd=hooks)
        try:
            info = os.fstat(fd)
            check_owner(info)
            must(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                 and 0 < info.st_size <= MAX_POLICY_BYTES, "invalid administrator policy file")
            raw = os.read(fd, MAX_POLICY_BYTES + 1)
            after = os.fstat(fd)
            must(len(raw) == info.st_size == after.st_size and info.st_ctime_ns == after.st_ctime_ns,
                 "administrator policy changed during read")
            return raw
        finally:
            os.close(fd)
    finally:
        os.close(hooks)

def perform(args, data, **kwargs):
    try:
        policy = json.loads(policy_bytes(args.policy), object_pairs_hook=unique)
        head, check = admit(data, policy, **kwargs)
        print(f"ALLOW LOCAL FF ONLY: {head}, Sonar check {check}", file=sys.stderr)
        return 0
    except Exception as e:
        print("HOLD: " + (str(e) if isinstance(e, Deny) else type(e).__name__), file=sys.stderr)
        return 1

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy", required=True, help="administrator-owned JSON OUTSIDE candidate repository")
    args = parser.parse_args()
    return perform(args, sys.stdin.buffer.read(257))

if __name__ == "__main__":
    raise SystemExit(main())
