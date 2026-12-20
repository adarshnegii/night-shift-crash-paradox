#!/usr/bin/env python3
"""Private opaque-generation reconciliation. No receiver, credentials, remote status writes or merge."""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sqlite3
import stat
import sys
import time
from contextlib import closing, contextmanager
from pathlib import Path
from uuid import UUID

REPO = "adarshnegii/night-shift-crash-paradox"
APP = 12526
CTX = "Crash Paradox / explicit Sonar approval"
GATE = "dc46ae44a4e3fe059630d3c00035d1eddeed8d28a84ea21812f1cb447ce13e10"
ALWAYS = {"remoteWrites":False,"mergeAllowed":False,"deployableStatus":False}
TTL = 30

def need(ok, why):
    if not ok: raise ValueError(why)

def valid_sha(v):
    return isinstance(v,str) and re.fullmatch("[a-f0-9]{40}",v) and v != "0"*40

def norm(event,p):
    need(p["repository"]["full_name"]==REPO,"unbound repository")
    if event=="pull_request":
        pr=p["pull_request"]
        if (p["action"] in ("opened","synchronize","reopened","ready_for_review","edited")
            and pr["state"]=="open" and pr["draft"] is False
            and pr["base"]["ref"]=="main" and pr["base"]["repo"]["full_name"]==REPO
            and pr["head"]["repo"]["full_name"]==REPO):
            n=p["number"]; base,head=pr["base"]["sha"],pr["head"]["sha"]
            need(type(n) is int and 0<n<2**31 and valid_sha(base) and valid_sha(head) and head!=base,"unbound PR tuple")
            return {"kind":"pr-head","pr":n,"base":base,"head":head}
        return {"kind":"noneligible-pr"}
    if event=="check_run":
        # Reconcile, never endorse the status reported in the event.
        if p["check_run"]["app"]["id"]==APP:
            return {"kind":"sonar-changed"}
        return {"kind":"ignore"}
    if event=="push":
        return {"kind":"base-changed" if p["ref"]=="refs/heads/main" else "ignore"}
    if event=="merge_group":return {"kind":"merge-group-unsupported"}
    return {"kind":"unsupported-event"}

SCHEMA = (
    "CREATE TABLE deliveries (id TEXT PRIMARY KEY, digest TEXT NOT NULL, generation INTEGER)",
    "CREATE TABLE generations (gen INTEGER PRIMARY KEY, target TEXT NOT NULL, result TEXT NOT NULL, expires REAL NOT NULL, ticket INTEGER NOT NULL DEFAULT 0)",
)

def journal_files(path):
    raw = os.fspath(path)
    need(isinstance(raw, str) and re.fullmatch(r"[\w./ +@-]+", raw)
         and not raw.startswith("//") and ".." not in raw.split("/"), "invalid local path")
    name = raw.rsplit("/", 1)[-1]
    need(re.fullmatch(r"\.?\w[\w. +@-]*", name)
         and not name.lower().endswith(("-wal", "-shm", "-journal")), "invalid journal name")
    path = Path(raw).absolute()
    uid = os.geteuid()
    # Only root or the operator may replace a component. Allow sticky ancestors
    # such as /tmp, but require the containing directory itself to be private.
    for parent in reversed(path.parents):
        directory = parent.lstat()
        need(stat.S_ISDIR(directory.st_mode) and directory.st_uid in (0, uid)
             and (not directory.st_mode & 0o022 or directory.st_mode & stat.S_ISVTX),
             "unsafe journal ancestor")
    need(directory.st_uid == uid and not directory.st_mode & 0o077, "private journal directory required")

    def local_file(suffix):
        try:
            info = path.with_name(name + suffix).lstat()
        except FileNotFoundError:
            return None
        need(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == uid
             and not info.st_mode & 0o022, "unsafe journal file")
        return info

    main = local_file("")
    wal = local_file("-wal")
    shm = local_file("-shm")
    need(local_file("-journal") is None, "unexpected rollback journal")
    need((main and main.st_size) or (wal is None and shm is None), "orphan journal files")
    return path, main, wal is not None

def connect_journal(path, options):
    # Encode the approved absolute filename separately from SQLite's options.
    c = sqlite3.connect(path.as_uri() + options, uri=True, timeout=5, isolation_level=None)
    try:
        c.execute("PRAGMA trusted_schema=OFF")
        if hasattr(sqlite3, "SQLITE_DBCONFIG_DEFENSIVE"):
            c.setconfig(sqlite3.SQLITE_DBCONFIG_DEFENSIVE, True)
        return c
    except BaseException:
        c.close(); raise

def initialized(c):
    # Reject unrelated databases, extra objects (including triggers), and partial schemas.
    rows = c.execute("SELECT sql FROM main.sqlite_master WHERE sql IS NOT NULL ORDER BY name LIMIT 3").fetchall()
    if not rows: return False
    def tokens(sql):
        return re.findall(r"\w+|\S", sql.lower())
    need([tokens(sql) for sql, in rows] == [tokens(sql) for sql in SCHEMA], "unexpected journal schema")
    return True

@contextmanager
def journal_reader(path, main, live_wal):
    # A live WAL needs SQLite locking and its committed frames. For a standalone
    # file, avoid creating WAL/SHM on read and discard a racing snapshot.
    options = "?mode=ro" if live_wal else "?mode=ro&immutable=1"
    with closing(connect_journal(path, options)) as c:
        yield c
    if not live_wal:
        _, current, wal = journal_files(path)
        def version(info):
            return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns
        need(current and not wal and version(current) == version(main), "journal changed during read")

def db(path):
    path, main, live_wal = journal_files(path)
    if main is None:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_RDWR, 0o600)
        except FileExistsError:
            pass  # Another initializer won; validate its file too.
        else:
            os.close(fd)
        path, main, live_wal = journal_files(path)
        need(main is not None, "missing journal")
    ready = False
    if main.st_size:
        # Check before a writable open can recover or change a foreign database.
        with journal_reader(path, main, live_wal) as reader:
            ready = initialized(reader)
        if not ready:
            # WAL mode can persist before the first schema transaction commits.
            # Check it with normal locking because immutable readers ignore WAL.
            with closing(connect_journal(path, "?mode=ro")) as reader:
                need(reader.execute("PRAGMA journal_mode").fetchone() == ("wal",), "not a reconciliation journal")
    c = connect_journal(path, "?mode=rw")
    try:
        need(c.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",), "WAL required")
        c.execute("PRAGMA synchronous=FULL")
        if not ready:
            c.execute("BEGIN IMMEDIATE")
            if not initialized(c):
                for statement in SCHEMA:
                    c.execute(statement)
            c.commit()
        else:
            need(initialized(c), "not a reconciliation journal")
        return c
    except BaseException:
        c.close(); raise

def empty_state():
    return dict(generation=0,target=None,decision="HOLD",**ALWAYS)

def show(path):
    try:
        path, main, live_wal = journal_files(path)
    except FileNotFoundError:
        return empty_state()
    if not main or not main.st_size: return empty_state()
    with journal_reader(path, main, live_wal) as c:
        return state(c) if initialized(c) else empty_state()

def state(c, now=time.time):
    row=c.execute("SELECT gen,target,result,expires FROM generations ORDER BY gen DESC LIMIT 1").fetchone()
    if not row:return empty_state()
    gen,target,result,expires=row
    return dict(generation=gen,target=json.loads(target),decision=result if 0 < expires-now() <= TTL else "HOLD",**ALWAYS)

def ingest(c, delivery, event, payload, now=time.time):
    need(str(UUID(delivery))==delivery,"invalid delivery id")
    # Hash complete event, not just its PR/head or claimed outcome.
    digest=hashlib.sha256(json.dumps([event,payload],sort_keys=True,separators=(",",":")).encode()).hexdigest()
    target=norm(event,payload)
    c.execute("BEGIN IMMEDIATE")
    try:
        old=c.execute("SELECT digest FROM deliveries WHERE id=?",(delivery,)).fetchone()
        if old:
            need(old[0]==digest,"conflicting delivery id")
        else:
            previous=state(c,now)
            kind=target["kind"]
            if kind!="ignore":
                if kind=="sonar-changed" and (previous["target"] or {}).get("kind")=="pr-head":
                    target=previous["target"]
                txt=json.dumps(target,sort_keys=True)
                c.execute("INSERT INTO generations(target,result,expires) VALUES(?,?,?)",(txt,"HOLD",0))
            c.execute("INSERT INTO deliveries VALUES(?,?,?)",(delivery,digest,state(c,now)["generation"]))
        result=state(c,now); c.commit(); return result
    except BaseException:
        c.rollback(); raise

def pinned_read(pr,head):
    # Pin the evaluator itself, not the reconciler's compatibility entry point.
    evaluator = Path(__file__).resolve().parent.parent / "strict-local-gate" / "sponsor_gate.py"
    raw=evaluator.read_bytes()
    need(hashlib.sha256(raw).hexdigest()==GATE,"pinned sponsor evaluator changed")
    ns={"__name__":"pinned_sponsor"}
    exec(compile(raw,"<reviewed evaluator>","exec"),ns)
    return ns["evaluate"](pr,head)

def refresh(c,generation,read=pinned_read,now=time.time,monotonic=time.monotonic):
    before=state(c,now); target=before["target"]
    if before["generation"]!=generation or not target or target["kind"]!="pr-head":
        return dict(attempt="not-current-or-unsupported",**before)
    # Reserve an evaluation ticket and invalidate the cached result before I/O.
    # A slower earlier read cannot restore green after a newer read has started.
    c.execute("BEGIN IMMEDIATE")
    try:
        current=state(c,now)
        if current["generation"]!=generation:
            c.commit(); return dict(attempt="superseded",**current)
        c.execute("UPDATE generations SET ticket=ticket+1,result='HOLD',expires=0 WHERE gen=?",(generation,))
        ticket=c.execute("SELECT ticket FROM generations WHERE gen=?",(generation,)).fetchone()[0]
        c.commit()
    except BaseException:
        c.rollback(); raise
    started=monotonic()
    # Read from trusted service adapter, never a client/event-supplied quality result.
    try:
        o=read(target["pr"],target["head"])
        stamp=dt.datetime.fromisoformat(o["observed_at"].replace("Z","+00:00"))
        positive=(o["decision"]=="REVIEW" and o["pr"]==target["pr"] and
          o["expected_head"]==target["head"] and o["current_base_sha"]==o["pr_reported_base_sha"]==target["base"]
          and o["sonar_app"]==APP and type(o["check_id"]) is int and o["check_id"]>0
          and o["pr_draft"] is False and o["github_mergeable"] is True and o["github_mergeable_state"]=="clean"
          and o["comparison_status"]=="ahead" and o["behind_by"]==0 and o["ahead_by"]>0
          and not o["blockers_outside_quality"] and o["merge_authority"] is False and o["status_write"] is False
          and o["suggested_commit_status"]=={"context":CTX,"state":"success"} and stamp.tzinfo is not None
          and 0<=now()-stamp.timestamp()<=TTL and 0<=monotonic()-started<=TTL)
        until=stamp.timestamp()+TTL if positive else 0
    except Exception:
        positive=False; until=0
    c.execute("BEGIN IMMEDIATE")
    try:
        current=state(c,now)
        if current["generation"]!=generation or c.execute("SELECT ticket FROM generations WHERE gen=?",(generation,)).fetchone()[0]!=ticket:
            c.commit(); return dict(attempt="superseded",**current)
        decision="PR_HEAD_QUALITY_REVIEW_ONLY" if positive else "HOLD"
        c.execute("UPDATE generations SET result=?,expires=? WHERE gen=?",(decision,until,generation))
        result=state(c,now); c.commit(); return dict(attempt="recorded",**result)
    except BaseException:
        c.rollback(); raise

def unique(pairs):
    d={}
    for k,v in pairs:
        need(k not in d,"duplicate JSON field")
        d[k]=v
    return d

def cli():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("journal"); sub=p.add_subparsers(dest="cmd",required=True)
    a=sub.add_parser("event");a.add_argument("delivery");a.add_argument("event_name")
    a=sub.add_parser("quality");a.add_argument("generation",type=int);a.add_argument("--live-read",action="store_true",required=True)
    sub.add_parser("show"); a=p.parse_args()
    if a.cmd=="show":
        out=show(a.journal)
    else:
        with closing(db(a.journal)) as c:
            if a.cmd=="event":
                raw=sys.stdin.buffer.read(524289); need(len(raw)<=524288,"oversize event")
                out=ingest(c,a.delivery,a.event_name,json.loads(raw,object_pairs_hook=unique))
            else:out=refresh(c,a.generation)
    print(json.dumps(out,sort_keys=True)); return 0 if out["decision"]=="PR_HEAD_QUALITY_REVIEW_ONLY" else 2

if __name__=="__main__":
    try:sys.exit(cli())
    except Exception as e:
        print(json.dumps(dict(decision="HOLD",reason=type(e).__name__,**ALWAYS)));sys.exit(2)
