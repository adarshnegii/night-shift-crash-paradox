import re
import sqlite3
import tempfile
from pathlib import Path

TRUSTED_ROOT = Path(tempfile.gettempdir()).resolve()
_VALID_BASENAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,120}\.db$")


def open_receipts(path):
    """Open a receipts database only under the trusted temp root.

    Accepts a DB pathname iff its resolved parent equals the trusted root,
    its basename is a simple .db name, and the joined root path is a regular
    nonsymlink file or does not yet exist. A bare basename is interpreted in
    the trusted temporary directory.
    Raises ValueError on invalid inputs.
    """
    candidate = Path(path)
    if not _VALID_BASENAME.fullmatch(candidate.name) or ":" in path:
        raise ValueError("invalid receipts database name")
    if candidate.parent != Path(".") and candidate.parent.resolve() != TRUSTED_ROOT:
        raise ValueError("receipts database must be directly within the trusted temporary directory")
    target = TRUSTED_ROOT / candidate.name
    if target.is_symlink() or (target.exists() and not target.is_file()):
        raise ValueError("receipts database must be a regular nonsymlink file")
    return sqlite3.connect(target, uri=False)
