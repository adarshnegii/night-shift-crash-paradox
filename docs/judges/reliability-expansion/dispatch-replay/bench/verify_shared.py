"""Private controller storage and receipt-verifier input policy. Never mounted in /src."""
from contextlib import contextmanager
from hashlib import sha256
import os
from pathlib import Path
import shutil
import stat
import tempfile


FIXTURE = "a6c06e51831563ddfcd88ea78ee2e5aba80435af0911b0342af9f15a563243a1"
FROZEN = "3ef174f80d0e120e6f024f3fb73ce391b8bc706569cdc0e6a1bd9fec4fd616dc"
DATABASE = "1866a33df0291fe42fe716b1c1ea6e9348ddeec066c88e8890e015e45f9b8eb3"


def sandbox_required(worker, helper, sandbox, reproduce):
    if sha256(helper).hexdigest() != DATABASE:
        raise SystemExit("database.py changed")
    digest = sha256(worker).hexdigest()
    if reproduce and digest != FIXTURE:
        raise SystemExit("only the pinned original can enter the baseline reproduction")
    sandbox = sandbox or digest not in {FIXTURE, FROZEN}
    if sandbox and (not shutil.which("/usr/bin/bwrap") or not shutil.which("/usr/bin/prlimit")):
        raise SystemExit("sandbox unavailable; no generated worker executed")
    return sandbox


def private_directory(path):
    info = path.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) != 0o700):
        raise PermissionError("expected a private controller directory")


def scratch_parent():
    # Never let tempfile search TMPDIR, shared directories or the process cwd.
    home = Path.home()
    if not home.is_absolute() or ".." in home.parts:
        raise PermissionError("invalid scratch parent")
    for path in (*reversed(home.parents), home):
        info = path.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid not in {0, os.geteuid()}:
            raise PermissionError("untrusted scratch path")
        # A sticky ancestor can protect an owned child, but is not our workspace.
        if info.st_mode & 0o022 and (path == home or not info.st_mode & stat.S_ISVTX):
            raise PermissionError("writable scratch path")
    if info.st_uid != os.geteuid():
        raise PermissionError("scratch parent not owned by this user")
    return home


@contextmanager
def scratch(prefix):
    parent = scratch_parent()
    with tempfile.TemporaryDirectory(prefix=prefix, dir=parent) as name:
        root = Path(name)
        if root.parent != parent:
            raise PermissionError("unexpected scratch location")
        private_directory(root)
        yield root


def subdirectory(root, name):
    path = root / name
    path.mkdir(mode=0o700)
    private_directory(path)
    return path


def private_file(info, links):
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) != 0o600 or info.st_nlink != links):
        raise PermissionError("expected a private controller file")


def read_input(path, maximum=65536, *, private=False):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(path, flags), "rb") as stream:
        info = os.fstat(stream.fileno())
        if private:
            private_file(info, 1)
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= maximum:
            raise ValueError("expected a bounded regular file")
        data = stream.read(maximum + 1)
        if len(data) != info.st_size:
            raise ValueError("input changed while reading")
        return data


def stage(root, name, data):
    path = root / name
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    with os.fdopen(os.open(path, flags, 0o600), "wb") as stream:
        private_file(os.fstat(stream.fileno()), 1)
        stream.write(data)
    if read_input(path, private=True) != data:
        raise ValueError("staged input differs from captured bytes")
    return path
