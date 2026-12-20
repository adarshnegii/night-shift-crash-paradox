"""Separate the independent controller from generated worker processes."""
import argparse
from pathlib import Path
from runpy import run_path
import subprocess
import sys

BENCH = Path(__file__).resolve().parent
REPOSITORY = BENCH.parents[4]
support = run_path(str(BENCH / "verify_shared.py"))


def main(bench):
    parser = argparse.ArgumentParser()
    parser.add_argument("worker", type=Path)
    parser.add_argument("--sandbox", action="store_true")
    parser.add_argument("--reproduce", action="store_true")
    args = parser.parse_args()
    worker = support["read_input"](args.worker)
    helper = support["read_input"](REPOSITORY / "database.py")
    sandbox = support["sandbox_required"](worker, helper, args.sandbox, args.reproduce)

    with support["scratch"]("receipt-verify-") as root:
        source = support["subdirectory"](root, "source")
        work = support["subdirectory"](root, "database")
        support["stage"](source, "candidate.py", worker)
        support["stage"](source, "database.py", helper)
        argv = [sys.executable, "-IB", str(bench / "check.py"), str(source)]
        if sandbox:
            argv.append("--sandbox")
        if args.reproduce:
            argv.append("--reproduce")
        subprocess.run(argv, cwd=work, timeout=120, check=True, env={
            "PATH": "/usr/bin:/bin", "TMPDIR": str(work), "HOME": str(root),
            "LC_ALL": "C", "PYTHONDONTWRITEBYTECODE": "1"
        })


if __name__ == "__main__":
    main(BENCH)
