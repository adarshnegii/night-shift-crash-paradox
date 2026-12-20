"""Offline receiver boundary instrument. Fixed local subprocess, no network or model."""
from contextlib import ExitStack, contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import stat
import subprocess
import sys
import time

HERE = Path(__file__).absolute().parent
SCRIPT = HERE / "local-dispatch-witness.py"
BUDGET = HERE / "request-budget.py"
PYTHON = "/usr/bin/python3"
TRANSPORT = "offline-transport"
DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def private_directory(fd):
    info = os.fstat(fd)
    require(info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o700,
            "expected a private owned directory")


@contextmanager
def directory(path: Path):
    # The coordinator chooses a new run location. Walk from the system root,
    # trusting ownership and permissions, not a caller-supplied base or HOME.
    require(path.anchor == "/" and path != Path("/"), "absolute directory required")
    fd = os.open("/", DIR_FLAGS)
    try:
        for part in path.parts[1:]:
            leaf = re.fullmatch(r"[\w .@+-]{1,255}", part)
            require(leaf and part not in {".", ".."}, "invalid directory component")
            child = os.open(leaf[0], DIR_FLAGS, dir_fd=fd)
            os.close(fd)
            fd = child
            info = os.fstat(fd)
            require(info.st_uid in (0, os.geteuid()), "untrusted directory owner")
            # A sticky ancestor can protect an owned child, never be the workspace.
            require(not info.st_mode & 0o022 or info.st_mode & stat.S_ISVTX,
                    "writable directory ancestor")
        require(not info.st_mode & 0o022, "writable directory")
        yield fd
    finally:
        os.close(fd)


def regular(fd, name):
    info = os.stat(name, dir_fd=fd, follow_symlinks=False)
    require(stat.S_ISREG(info.st_mode) and not info.st_mode & 0o022, "untrusted file")
    return info


def check_bound_interpreter(target: Path):
    # run.mjs starts this witness with PYTHON. An unmapped UID is not an
    # identity: require that same running executable on the read-only /usr bind.
    running = os.stat("/proc/self/exe")
    mapped = []
    with open("/proc/self/uid_map", encoding="ascii") as uid_map:
        for line in uid_map:
            start, _, size = map(int, line.split())
            mapped.append(range(start, start + size))
    require(any(os.geteuid() in ids for ids in mapped)
            and not any(running.st_uid in ids for ids in mapped), "expected unmapped runtime owner")
    with ExitStack() as opened:
        fd = None
        for name, flags in (("/usr", DIR_FLAGS), ("bin", DIR_FLAGS),
                            (target.name, os.O_PATH | os.O_NOFOLLOW)):
            fd = os.open(name, flags, dir_fd=fd)
            opened.callback(os.close, fd)
            info = os.fstat(fd)
            require(info.st_uid == running.st_uid and not info.st_mode & 0o022
                    and os.fstatvfs(fd).f_flag & os.ST_RDONLY, "untrusted runtime bind")
        if target != Path(PYTHON):
            require(target.parent / os.readlink(PYTHON) == target, "indirect interpreter link")
        require(stat.S_ISREG(info.st_mode) and os.path.samestat(info, running)
                and os.path.samestat(info, os.stat(PYTHON)) and os.access(PYTHON, os.X_OK),
                "untrusted interpreter")


def check_programs():
    require(Path(__file__).absolute() == SCRIPT, "unexpected witness script")
    with directory(HERE) as bench:
        for program in (SCRIPT, BUDGET):
            require(regular(bench, program.name).st_uid in (0, os.geteuid()), "untrusted local code")
    # The system python3 link must terminate at a protected system executable.
    target = Path(PYTHON).resolve(strict=True)
    require(target.parent == Path("/usr/bin") and re.fullmatch(r"python3(?:\.\d+)?", target.name),
            "unexpected interpreter")
    if target.lstat().st_uid != 0:
        check_bound_interpreter(target)
        return
    with directory(target.parent) as system:
        require(regular(system, target.name).st_uid == 0 and os.access(PYTHON, os.X_OK),
                "untrusted interpreter")


def state_file(fd, name):
    info = regular(fd, name)
    require(info.st_uid == os.geteuid() and info.st_nlink == 1, "untrusted drill state")
    return info


def read_state(fd, name):
    info = state_file(fd, name)
    require(0 < info.st_size <= 4096, "invalid drill record size")
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(name, flags, dir_fd=fd), "rb") as stream:
        require(os.path.samestat(info, os.fstat(stream.fileno())), "drill record replaced")
        data = stream.read(4097)
        require(len(data) == info.st_size, "drill record changed")
    record = json.loads(data)
    require(isinstance(record, dict), "invalid drill record")
    return record


def operation(run, expected_plan):
    cfg = read_state(run, "plan.json")
    plan = cfg.get("plan")
    require(cfg.get("live") is False and cfg.get("extra", False) is False, "offline drill required")
    require(isinstance(plan, str) and re.fullmatch("[0-9a-f]{64}", plan), "invalid plan identity")
    require(expected_plan is None or plan == expected_plan, "local drill plan mismatch")
    require(read_state(run, "delegate1.intent").get("plan") == plan, "local drill intent mismatch")
    return hashlib.sha256(("offline-dispatch:" + plan).encode("ascii")).hexdigest()


def event(fd, name, body):
    tmp = name + ".new"
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW
    with os.fdopen(os.open(tmp, flags, 0o600, dir_fd=fd), "w", encoding="utf8") as stream:
        json.dump(body, stream, sort_keys=True)
        stream.flush()
        os.fsync(stream.fileno())
    os.link(tmp, name, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
    os.unlink(tmp, dir_fd=fd)
    os.fsync(fd)


def receiver(fd, op):
    reservation = read_state(fd, "reserved.json")
    require(reservation.get("operation") == op and reservation.get("testLedger") is True
            and type(reservation.get("reserved")) is int and reservation["reserved"] == 1,
            "missing local reservation")
    event(fd, "accepted.json", {"operation": op, "result": None, "provider": "LOCAL_TEST_RECEIVER",
                                "at_ns": time.time_ns()})
    until = time.monotonic() + 18
    while True:
        try:
            state_file(fd, "release")
            break
        except FileNotFoundError:
            if time.monotonic() > until:
                return 3
            time.sleep(.02)
    event(fd, "finished.json", {"operation": op, "outcome": "control-completed",
                                "modelCalls": 0, "at_ns": time.time_ns()})
    return 0


def dispatch(fd: int, folder: Path, op: str, budget) -> int:
    conn = budget["db_open"](folder / "TEST-ONLY.sqlite3", True)
    try:
        reservation = budget["reserve"](conn, "LOCAL-no-model", op, 1)
    finally:
        conn.close()
    require(reservation["reserved"] == 1 and reservation["proposal_reservations"] == 1,
            "unexpected local reservation count")
    event(fd, "reserved.json", {"operation": op, "testLedger": True, "reserved": reservation["reserved"],
                                "at_ns": time.time_ns()})
    argv: list[str] = [PYTHON, "-IB", str(SCRIPT), "receiver", str(folder), op]
    result = subprocess.run(argv, cwd=folder, shell=False, stdin=subprocess.DEVNULL,
                            env={"PATH": "/usr/bin:/bin", "LANG": "C"}, timeout=21)
    return result.returncode


def main():
    os.umask(0o077)
    receiving = len(sys.argv) == 4 and sys.argv[1] == "receiver"
    if receiving:
        cwd = Path.cwd()
        require(cwd.name == TRANSPORT and str(cwd) == sys.argv[2], "receiver directory mismatch")
        path = cwd.parent
    else:
        require(len(sys.argv) == 3, "expected run and plan")
        path = Path(sys.argv[1]).absolute()
    with directory(path) as run:
        private_directory(run)
        op = operation(run, None if receiving else sys.argv[2])
        if not receiving:
            check_programs()
            budget = runpy.run_path(str(BUDGET))
            os.mkdir(TRANSPORT, mode=0o700, dir_fd=run)
            os.fsync(run)
        fd = os.open(TRANSPORT, DIR_FLAGS, dir_fd=run)
        try:
            private_directory(fd)
            # Use the kernel's name for this opened child, not argv, for SQLite and exec.
            folder = Path(os.readlink(f"/proc/self/fd/{fd}"))
            require(folder == path / TRANSPORT, "transport directory changed")
            if receiving:
                require(os.path.samestat(os.fstat(fd), os.stat(".")) and sys.argv[3] == op,
                        "receiver handoff mismatch")
                return receiver(fd, op)
            return dispatch(fd, folder, op, budget)
        finally:
            os.close(fd)


if __name__ == "__main__":
    raise SystemExit(main())
