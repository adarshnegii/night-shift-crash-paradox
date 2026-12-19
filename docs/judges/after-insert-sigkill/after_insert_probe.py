"""Trusted test adapter. Run an unchanged worker and block only after its real SQLite INSERT."""
import json
import os
from pathlib import Path
import re
import runpy
import sqlite3
import sys
from datetime import datetime, timezone

if len(sys.argv)!=7:
    raise SystemExit("expected worker witness database job payload mode")
worker,witness,database,job,payload,mode=sys.argv[1:]
if mode not in {"armed","disarmed"}: raise SystemExit("bad mode")
original_connect=sqlite3.connect

def stamp(): return datetime.now(timezone.utc).isoformat()

class Probe(sqlite3.Connection):
    def execute(self, sql, parameters=(), /):
        cursor=super().execute(sql,parameters)
        if mode=="armed" and re.match(r"\s*INSERT\s+INTO\s+receipts\b",sql,re.IGNORECASE):
            # super().execute returned: SQLite really did insert. Read on that writer.
            inserted=super().execute("SELECT job_id,payload FROM receipts WHERE job_id=?",(job,)).fetchall()
            if inserted!=[(job,payload)] or not self.in_transaction or cursor.rowcount!=1:
                raise RuntimeError("not paused after one real uncommitted insert")
            proof={"at":stamp(),"insert_rowcount":cursor.rowcount,
                   "writer_in_transaction":self.in_transaction,"writer_rows":[list(row) for row in inserted],
                   "barrier":"after real sqlite3 execute returned, before the worker regained control"}
            with open(witness,"x",encoding="utf-8") as f:
                json.dump(proof,f)
                f.write("\n"); f.flush(); os.fsync(f.fileno())
            fd=os.open(Path(witness).parent,os.O_DIRECTORY)
            try:os.fsync(fd)
            finally:os.close(fd)
            print("AFTER_INSERT_BEFORE_COMMIT",flush=True)
            # Never return to worker. Parent SIGKILLs the blocked process; a broken
            # pipe is not a success and must not accidentally permit COMMIT.
            while sys.stdin.buffer.read(1): pass
            os._exit(89)
        return cursor

def connect(*args, **kwargs):
    if "factory" in kwargs: raise RuntimeError("unexpected connection factory")
    return original_connect(*args,**kwargs,factory=Probe)

sqlite3.connect=connect
sys.path.insert(0,str(Path(worker).resolve().parent))
sys.argv=[worker,database,job,payload]
runpy.run_path(worker,run_name="__main__")
