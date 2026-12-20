"""Run the dispatch receipt checks against the adoption trace."""
from pathlib import Path
from runpy import run_path


if __name__ == "__main__":
    bench = Path(__file__).resolve().parent
    # verify.py uses -I: load the checker by path, not from the worker's cwd.
    checker = bench.parents[2] / "dispatch-replay" / "bench" / "check.py"
    main = run_path(str(checker))["main"]
    main(bench / "calls.json")
