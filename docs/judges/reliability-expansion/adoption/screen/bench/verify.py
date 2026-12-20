"""Use the common receipt verifier with the adoption checker and trace."""
from pathlib import Path
from runpy import run_path


if __name__ == "__main__":
    bench = Path(__file__).resolve().parent
    verifier = bench.parents[2] / "dispatch-replay" / "bench" / "verify.py"
    run_path(str(verifier))["main"](bench)
