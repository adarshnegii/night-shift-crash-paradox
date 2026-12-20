"""Persistent reservation accounting; does not start Tirion or contact a provider.

A reservation is charged before launch and never refunded, including an unknown
request after restart. A separately established transport upper bound is still
required; this file cannot restrict network requests inside Tirion.
"""
from pathlib import Path
import argparse
import json
import os
import re
import sqlite3

TOTAL = 12
PER_DEFECT = 2

class Hold(Exception):
    pass

def db_open(path, create=False):
    path = Path(path).absolute()
    if create:
        if not path.parent.is_dir(): raise Hold("private budget directory missing")
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        os.close(fd)
    if path.is_symlink() or not path.is_file(): raise Hold("budget ledger missing or not a regular file")
    st = path.stat()
    if st.st_uid != os.getuid() or st.st_mode & 0o077:
        raise Hold("budget ledger must be private and user-owned")
    conn = sqlite3.connect(path.as_uri()+"?mode=rw", uri=True, timeout=10)
    conn.execute("PRAGMA synchronous=FULL")
    if create:
        conn.execute("CREATE TABLE reservations (defect TEXT NOT NULL, attempt TEXT NOT NULL UNIQUE, request_bound INTEGER NOT NULL CHECK(request_bound BETWEEN 1 AND 12))")
        conn.commit()
        fd=os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try: os.fsync(fd)
        finally: os.close(fd)
    return conn

def stats(conn):
    units,n = conn.execute("SELECT COALESCE(SUM(request_bound),0), COUNT(*) FROM reservations").fetchone()
    if not 0 <= units <= TOTAL or not 0 <= n <= units: raise Hold("inconsistent ledger totals")
    return {"authorized":TOTAL,"reserved":units,"remaining":TOTAL-units,"proposal_reservations":n}

def reserve(conn, defect, attempt, request_bound, *, diagnosed_cli_launch=None):
    if not all(isinstance(x,str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,99}',x) for x in (defect,attempt)):
        raise Hold("invalid reservation identity")
    if type(request_bound) is not int or not 1 <= request_bound <= TOTAL:
        raise Hold("no valid transport request bound")
    conn.execute("BEGIN IMMEDIATE")
    try:
        row=conn.execute("SELECT 1 FROM reservations WHERE attempt=?", (attempt,)).fetchone()
        if row: raise Hold("attempt already reserved; never replay an ambiguous request")
        if diagnosed_cli_launch is not None:
            if (defect, diagnosed_cli_launch) != ("receipt-atomic-retry-v1","receipt-atomic-retry-v1-first"):
                raise Hold("invalid CLI-only reservation classification")
            count=conn.execute("SELECT COUNT(*) FROM reservations WHERE defect=? AND attempt!=?", (defect,diagnosed_cli_launch)).fetchone()[0]
        else:
            count=conn.execute("SELECT COUNT(*) FROM reservations WHERE defect=?", (defect,)).fetchone()[0]
        if count>=PER_DEFECT or stats(conn)["remaining"]<request_bound: raise Hold("budget exhausted")
        conn.execute("INSERT INTO reservations VALUES (?,?,?)", (defect,attempt,request_bound))
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    return stats(conn)

if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("action", choices=["initialize","status"])
    p.add_argument("ledger", type=Path)
    args=p.parse_args()
    try:
        with db_open(args.ledger, args.action=="initialize") as conn:
            print(json.dumps(stats(conn)))
    except (Hold,OSError,sqlite3.Error) as e:
        print(json.dumps({"decision":"HOLD","reason":type(e).__name__}))
        raise SystemExit(3)
