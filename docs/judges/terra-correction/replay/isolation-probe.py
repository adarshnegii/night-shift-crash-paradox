"""Readiness test using only a trusted generated probe, never a model candidate."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

def probe():
    if not shutil.which("bwrap") or not shutil.which("prlimit"):
        return {"ok":False,"reason":"bubblewrap or prlimit not installed"}
    net_id = os.readlink("/proc/self/ns/net")
    with tempfile.TemporaryDirectory(prefix="crash-paradox-probe-") as run:
        root=Path(run)
        (root/"scratch").mkdir()
        (root/"not-mounted").write_text("local-only probe marker")
        script=r'''
import json,os,socket,sys
from pathlib import Path
before, marker = sys.argv[1:]
assert os.readlink("/proc/self/ns/net") != before, "network namespace is shared"
assert os.environ.get("HOME")=="/tmp" and not Path(marker).exists()
assert Path("/proc/net/route").read_text().strip().count("\n") == 0
try:
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
        sock.connect(("192.0.2.1",9))
    raise AssertionError("unexpected network route")
except OSError: pass
Path("/work/marker").write_text("probe passed")
print(json.dumps({"ok":True,"network_namespace_distinct":True}))
'''
        cmd = ["/usr/bin/prlimit","--as=268435456","--cpu=4","--fsize=8388608",
               "--nofile=64","--core=0","--","/usr/bin/bwrap","--unshare-all",
               "--die-with-parent","--new-session","--ro-bind","/usr","/usr",
               "--symlink","usr/lib","/lib","--symlink","usr/lib64","/lib64",
               "--dev","/dev","--proc","/proc","--tmpfs","/tmp",
               "--bind",str(root/"scratch"),"/work","--chdir","/work","--clearenv",
               "--setenv","PATH","/usr/bin","--setenv","TMPDIR","/work",
               "--setenv","HOME","/tmp","/usr/bin/python3","-IB","-c",
               script,net_id,str(root/"not-mounted")]
        result=subprocess.run(cmd,capture_output=True,text=True,timeout=10)
        if result.returncode!=0:
            e=result.stderr
            return {"ok":False,"reason":
                    "managed network namespace setup denied (NETLINK_ROUTE)" if "NETLINK_ROUTE" in e
                    else "namespace or independent probe assertion failed"}
        record=json.loads(result.stdout)
        if record.get("ok") is not True or (root/"scratch"/"marker").read_text()!="probe passed":
            return {"ok":False,"reason":"independent host output check failed"}
        return record

if __name__=="__main__":
    try:r=probe()
    except (OSError,ValueError,subprocess.TimeoutExpired):
        r={"ok":False,"reason":"probe failed to complete"}
    print(json.dumps(r))
    raise SystemExit(0 if r.get("ok") is True else 3)
