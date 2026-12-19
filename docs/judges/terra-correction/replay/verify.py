"""Separate the independent controller from generated worker processes."""
from hashlib import sha256
from pathlib import Path
import argparse, os, shutil, subprocess, sys, tempfile

p = argparse.ArgumentParser()
p.add_argument("worker", type=Path)
p.add_argument("--sandbox", action="store_true")
p.add_argument("--reproduce", action="store_true")
args = p.parse_args()
base = Path(__file__).resolve().parent
worker, helper = args.worker.read_bytes(), (base.parent / "database.py").read_bytes()
fixture = "a6c06e51831563ddfcd88ea78ee2e5aba80435af0911b0342af9f15a563243a1"
frozen = "3ef174f80d0e120e6f024f3fb73ce391b8bc706569cdc0e6a1bd9fec4fd616dc"
digest = sha256(worker).hexdigest()
if sha256(helper).hexdigest() != "1866a33df0291fe42fe716b1c1ea6e9348ddeec066c88e8890e015e45f9b8eb3":
    sys.exit("database.py changed")
if args.reproduce and digest != fixture:
    sys.exit("only the pinned original can enter the baseline reproduction")
with tempfile.TemporaryDirectory(prefix="receipt-verify-") as temp:
    root = Path(temp)
    path = root / "source"
    work = root / "database"
    path.mkdir()
    work.mkdir()
    (path / "candidate.py").write_bytes(worker)
    (path / "database.py").write_bytes(helper)
    sandbox = args.sandbox or digest not in {fixture, frozen}
    if sandbox and (not shutil.which("bwrap") or not shutil.which("prlimit")):
        sys.exit("sandbox unavailable; no generated worker executed")
    argv = [sys.executable, "-IB", str(base / "check.py"), str(path)]
    argv += ["--sandbox"] if sandbox else []
    argv += ["--reproduce"] if args.reproduce else []
    subprocess.run(argv, cwd=work, timeout=120, check=True, env={
        "PATH":"/usr/bin:/bin", "TMPDIR":str(work), "HOME":str(root),
        "LC_ALL":"C", "PYTHONDONTWRITEBYTECODE":"1"
    })
