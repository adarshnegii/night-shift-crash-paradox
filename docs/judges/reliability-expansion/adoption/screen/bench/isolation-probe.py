"""Readiness test using only a trusted generated probe, never a model candidate."""
import json
import os
from pathlib import Path
from runpy import run_path
import shutil
import subprocess


BENCH = Path(__file__).resolve().parent
SHARED = BENCH.parents[2] / "dispatch-replay" / "bench" / "verify_shared.py"
support = run_path(str(SHARED))


def probe():
    if not shutil.which("/usr/bin/bwrap") or not shutil.which("/usr/bin/prlimit"):
        return {"ok": False, "reason": "bubblewrap or prlimit not installed"}
    net_id = os.readlink("/proc/self/ns/net")
    mount_id = os.readlink("/proc/self/ns/mnt")
    with support["scratch"]("crash-paradox-probe-") as root:
        # Exercise the verifier's mounts without exposing any verifier code.
        source = support["subdirectory"](root, "source")
        work = support["subdirectory"](root, "work")
        capture = support["subdirectory"](root, "capture")
        marker = support["stage"](root, "not-mounted", b"local-only probe marker")
        support["outside_mounts"](BENCH, source, work, Path("/usr"))
        script = r'''
import json, os, socket, stat, sys
from pathlib import Path

before, host_mounts, marker = sys.argv[1:]
assert os.readlink("/proc/self/ns/net") != before, "network namespace is shared"
assert os.readlink("/proc/self/ns/mnt") != host_mounts, "mount namespace is shared"
try:
    os.lstat(marker)
except FileNotFoundError:
    pass
else:
    raise AssertionError("controller marker is visible")

home = Path(os.environ["HOME"])
work = Path("/work")
assert home == Path("/scratch") and os.environ["TMPDIR"] == str(work)
assert Path.cwd() == work and not any(home.iterdir())
for path in (home, work, Path("/src")):
    info = path.lstat()
    assert stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid()
    assert stat.S_IMODE(info.st_mode) == 0o700

mounts = {}
for line in Path("/proc/self/mountinfo").read_text().splitlines():
    fields = line.split()
    mounts[fields[4]] = (fields[5].split(","), fields[fields.index("-") + 1])
options, filesystem = mounts[str(home)]
assert filesystem == "tmpfs" and "rw" in options
assert home.stat().st_dev != work.stat().st_dev and "rw" in mounts[str(work)][0]
assert "ro" in mounts["/src"][0] and "ro" in mounts["/usr"][0]
assert Path("/proc/net/route").read_text().strip().count("\n") == 0
try:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.connect(("192.0.2.1", 9))
    raise AssertionError("unexpected network route")
except OSError:
    pass
with os.fdopen(os.open(work / "marker", os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as output:
    output.write(b"probe passed")
print(json.dumps({"ok": True, "network_namespace_distinct": True}))
'''
        cmd = [*support["sandbox_prefix"](source, work), "/usr/bin/python3", "-IB", "-c",
               script, net_id, mount_id, str(marker)]
        result = support["run_captured"](cmd, capture, timeout=10)
        if result.returncode != 0:
            return {"ok": False, "reason":
                    "managed network namespace setup denied (NETLINK_ROUTE)"
                    if b"NETLINK_ROUTE" in result.stderr
                    else "namespace or independent probe assertion failed"}
        record = json.loads(result.stdout)
        if (not isinstance(record, dict) or record.get("ok") is not True
                or record.get("network_namespace_distinct") is not True
                or support["read_input"](marker, private=True) != b"local-only probe marker"
                or support["read_input"](work / "marker", private=True) != b"probe passed"):
            return {"ok": False, "reason": "independent host output check failed"}
        return record


if __name__ == "__main__":
    try:
        r = probe()
    except (OSError, ValueError, subprocess.TimeoutExpired):
        r = {"ok": False, "reason": "probe failed to complete"}
    print(json.dumps(r))
    raise SystemExit(0 if r.get("ok") is True else 3)
