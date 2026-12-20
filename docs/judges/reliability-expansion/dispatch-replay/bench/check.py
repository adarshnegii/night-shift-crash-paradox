"""Independent process and SQLite checks. Run inside a disposable directory."""
import argparse
import concurrent.futures
import json
from pathlib import Path
from runpy import run_path
import sqlite3
import stat
import subprocess
import sys
from uuid import uuid4


BENCH = Path(__file__).resolve().parent
support = run_path(str(BENCH / "verify_shared.py"))


def make_invoker(source, root, db, sandbox, capture):
    # The verifier and assertions are never mounted inside the worker namespace.
    support["outside_mounts"](capture, source, root, Path("/usr"))
    if sandbox:
        prefix = [*support["sandbox_prefix"](source, root),
                  "/usr/bin/python3", "-B", "/src/candidate.py", "/work/sample.db"]
        env = None  # The shared launcher clears the environment inside bwrap.
    else:
        # Only pinned originals take this path. Keep the database setting local
        # to the child, never the controller or its concurrent capture calls.
        prefix = [sys.executable, "-B", str(source / "candidate.py"), str(db)]
        env = {"PATH": "/usr/bin:/bin", "TMPDIR": str(root), "HOME": str(Path.home()),
               "LC_ALL": "C", "PYTHONDONTWRITEBYTECODE": "1"}

    def invoke(*worker_args):
        return support["run_captured"]([*prefix, *worker_args], capture, timeout=8, env=env)

    return invoke


def reproduce(invoke, db, a):
    first = invoke(a, "--crash")
    retry = invoke(a)
    with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as conn:
        actual = conn.execute("SELECT job_id FROM receipts").fetchall()
    if (first.returncode, first.stdout, retry.returncode, retry.stdout, actual) != (
        75, b"", 0, b"ACK\n", [(a,), (a,)]
    ):
        raise ValueError("the pinned fixture no longer reproduces the defect")
    return {"ok": False, "reproduced": True, "evidence": {
        "commit_then_crash_exit": 75, "crash_ack": False,
        "retry_exit": 0, "retry_ack": True, "receipts_for_same_job": 2
    }, "failure": "Observed: first call exited 75 without ACK after commit; identical retry ACKed and a reopened SQLite database contained two receipts."}


def rows(db, expected):
    for item in (db, Path(str(db)+"-journal"), Path(str(db)+"-wal"), Path(str(db)+"-shm")):
        try:
            mode = item.lstat().st_mode
        except FileNotFoundError:
            continue
        if not stat.S_ISREG(mode):
            raise ValueError("verifier refused a non-regular SQLite artifact")
    with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        actual = conn.execute("SELECT job_id,payload FROM receipts").fetchall()
        if sorted(actual) != sorted(expected):
            # Observer diagnostics only; preserve the existing full-row assertion.
            classes = conn.execute("SELECT typeof(job_id), typeof(payload) FROM receipts").fetchall()
            if any(kind != "text" for row in classes for kind in row):
                observed = ", ".join("/".join(row) for row in sorted(set(classes)))
                raise ValueError(
                    f"expected SQLite TEXT/TEXT for job_id/payload, observed {observed}; "
                    f"expected {len(expected)} exact receipts, observed {len(actual)}"
                )
            raise ValueError(f"expected {len(expected)} exact receipts, observed {len(actual)} with missing, extra or changed data")


def check(invoke, db, job_ids, results, calls_path):
    a, b, c = job_ids
    payload = "--after"

    def expect(label, proc, code):
        if proc.stderr or proc.returncode != code or proc.stdout != (b"ACK\n" if code == 0 else b""):
            raise ValueError(f"{label}: expected exit {code} and {'ACK' if code == 0 else 'silence'}, got exit {proc.returncode}, stdout length {len(proc.stdout)}")
        results.append(label)

    expect("missing payload", invoke(a), 2)
    expect("unknown fault", invoke(a, payload, "--other"), 2)
    expect("precommit", invoke(a, payload, "--before"), 75)
    rows(db, [])
    expect("postcommit", invoke(a, payload, "--after"), 75)
    rows(db, [(a, payload)])
    expect("flag as payload", invoke(a, payload), 0)
    expect("same content different ID", invoke(b, payload), 0)
    expect("conflict", invoke(a, "changed"), 65)
    rows(db, [(a, payload), (b, payload)])
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        for i, proc in enumerate(pool.map(lambda _: invoke(c, "--before"), range(6))):
            expect(f"concurrent {i}", proc, 0)
    rows(db, [(a, payload), (b, payload), (c, "--before")])

    expect("existing identical with --before", invoke(a, payload, "--before"), 0)
    expect("existing identical with --after", invoke(a, payload, "--after"), 0)
    expect("existing conflict with --before", invoke(a, "changed", "--before"), 65)
    expect("existing conflict with --after", invoke(a, "changed", "--after"), 65)
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        jobs = [(payload, "--before", 0), ("changed", "--after", 65),
                (payload, "--after", 0), ("changed", "--before", 65)]
        outputs = list(pool.map(lambda job: invoke(a, job[0], job[1]), jobs))
        for i, (job, proc) in enumerate(zip(jobs, outputs)):
            expect(f"mixed concurrent retry {i}", proc, job[2])
    rows(db, [(a, payload), (b, payload), (c, "--before")])

    expected = [(a, payload), (b, payload), (c, "--before")]
    for release, counts in json.loads(calls_path.read_text()).items():
        for count in counts:
            job = uuid4().hex
            for _ in range(count):
                expect(f"ADK {release} trace", invoke(job, "artifact"), 0)
            expected.append((job, "artifact"))
            rows(db, expected)


def main(calls_path):
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("--sandbox", action="store_true")
    parser.add_argument("--reproduce", action="store_true")
    args = parser.parse_args()
    source = args.source.resolve()
    root = Path.cwd()
    db = root / "sample.db"
    job_ids = [uuid4().hex for _ in range(3)]
    results = []
    # Apply verify.py's input policy even when check.py is invoked directly.
    worker = support["read_input"](source / "candidate.py")
    helper = support["read_input"](source / "database.py")
    sandbox = support["sandbox_required"](worker, helper, args.sandbox, args.reproduce)
    support["outside_mounts"](calls_path, source, root, Path("/usr"))
    with support["scratch"]("receipt-check-", outside=(source, root)) as controller:
        capture = support["subdirectory"](controller, "capture")
        if not sandbox:
            # Run exactly the approved bytes, not an import tree supplied by a caller.
            source = support["subdirectory"](controller, "source")
            support["stage"](source, "candidate.py", worker)
            support["stage"](source, "database.py", helper)
        invoke = make_invoker(source, root, db, sandbox, capture)
        try:
            if args.reproduce:
                print(json.dumps(reproduce(invoke, db, job_ids[0])))
                return
            check(invoke, db, job_ids, results, calls_path)
        except (ValueError, sqlite3.Error, subprocess.TimeoutExpired) as exc:
            print(json.dumps(dict(ok=False, completed=results, failure=str(exc)[:250])))
        else:
            print(json.dumps(dict(ok=True, completed=results)))


if __name__ == "__main__":
    main(BENCH / "calls.json")
