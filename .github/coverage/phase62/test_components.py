"""Offline component checks against reviewed exhibit code and disposable files."""
import contextlib
import hashlib
import json
import os
from pathlib import Path
import runpy
import sqlite3
import subprocess
import sys
import tempfile
import unittest

ROOT = Path.cwd()
EXHIBIT = ROOT / "docs/judges/reliability-expansion"
BENCH = EXHIBIT / "dispatch-replay/bench"
ADOPT = EXHIBIT / "adoption"

def run_main(file, argv):
    old = sys.argv
    try:
        sys.argv = [str(file), *map(str, argv)]
        runpy.run_path(str(file), run_name="__main__")
    finally:
        sys.argv = old

class Checks(unittest.TestCase):
    def test_real_sandboxed_worker_through_independent_checker(self):
        import contextlib
        import io
        with tempfile.TemporaryDirectory(prefix="cp-check-", dir=Path.home()) as work:
            base = Path(work)
            source, effects = base/"source", base/"effects"
            source.mkdir(mode=0o700)
            effects.mkdir(mode=0o700)
            manifest = (ADOPT/"bundle/manifest.json").read_bytes()
            self.assertEqual(hashlib.sha256(manifest).hexdigest(), "2a1466a001fbc403c8d589a3f08cbd5902e7f66b6f9b4633e7dc62ac8910f54d")
            expected = json.loads(manifest)
            for name,key in (("candidate.py","workerSha256"),("database.py","helperSha256")):
                data = (ADOPT/"bundle"/name).read_bytes()
                self.assertEqual(hashlib.sha256(data).hexdigest(), expected[key])
                p = source/name
                p.write_bytes(data)
                p.chmod(0o600)
            saved = Path.cwd()
            output = io.StringIO()
            try:
                os.chdir(effects)
                with contextlib.redirect_stdout(output):
                    run_main(ADOPT/"screen/bench/check.py", [source, "--sandbox"])
            finally:
                os.chdir(saved)
            result = json.loads(output.getvalue())
            self.assertTrue(result["ok"], result)
            self.assertEqual(len(result["completed"]), 36)
            with contextlib.closing(sqlite3.connect((effects/"sample.db").as_uri()+"?mode=ro",uri=True)) as db:
                self.assertEqual(db.execute("PRAGMA integrity_check").fetchall(), [("ok",)])
                ids = db.execute("SELECT delivery_key FROM inbox_events").fetchall()
                self.assertEqual(len(set(ids)), len(ids))
                self.assertGreater(len(ids), 0)

    def test_test_only_ledger_persists_and_refuses_second_charge_for_same_attempt(self):
        m = runpy.run_path(str(BENCH/"request-budget.py"))
        with tempfile.TemporaryDirectory(prefix="cp-ledger-", dir=Path.home()) as temp:
            ledger = Path(temp)/"TEST-ONLY.sqlite3"
            c = m["db_open"](ledger, True)
            try:
                self.assertEqual(m["stats"](c)["reserved"], 0)
                self.assertEqual(m["reserve"](c, "LOCAL-no-model", "first", 1)["reserved"], 1)
            finally:
                c.close()
            c = m["db_open"](ledger)
            try:
                with self.assertRaises(m["Hold"]):
                    m["reserve"](c, "LOCAL-no-model", "first", 1)
                self.assertEqual(m["reserve"](c, "LOCAL-no-model", "second", 1)["reserved"], 2)
                with self.assertRaises(m["Hold"]):
                    m["reserve"](c, "LOCAL-no-model", "third", 1)
                self.assertEqual(c.execute("SELECT count(*), sum(request_bound) FROM reservations").fetchone(), (2,2))
            finally:
                c.close()

    def test_local_dispatch_accepts_once_and_records_normal_completion(self):
        import time
        plan = hashlib.sha256(b"offline-component-control").hexdigest()
        op = hashlib.sha256(("offline-dispatch:"+plan).encode("ascii")).hexdigest()
        with tempfile.TemporaryDirectory(prefix="cp-receiver-", dir=Path.home()) as tmp:
            root = Path(tmp)
            def put(path, data):
                path.write_text(json.dumps(data))
                path.chmod(0o600)
            put(root/"plan.json", {"plan":plan,"live":False,"extra":False})
            put(root/"delegate1.intent", {"plan":plan})
            argv = [sys.executable,"-m","coverage","run",str(BENCH/"local-dispatch-witness.py"),str(root),plan]
            child = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            transport = root/"offline-transport"
            try:
                deadline = time.monotonic()+8
                while not (transport/"accepted.json").is_file():
                    if time.monotonic() >= deadline or child.poll() is not None:
                        raise AssertionError("local receiver never accepted the durable operation")
                    time.sleep(0.025)
                self.assertEqual(json.loads((transport/"accepted.json").read_text())["operation"],op)
                self.assertFalse((transport/"finished.json").exists())
                (transport/"release").touch(exist_ok=False, mode=0o600)
                _,err = child.communicate(timeout=8)
                self.assertEqual(child.returncode,0,err)
                self.assertEqual(json.loads((transport/"finished.json").read_text())["modelCalls"],0)
            finally:
                if child.poll() is None:
                    child.kill()
                    child.communicate(timeout=3)
            with contextlib.closing(sqlite3.connect((transport/"TEST-ONLY.sqlite3").as_uri()+"?mode=ro",uri=True)) as db:
                self.assertEqual(db.execute("SELECT defect,attempt,request_bound FROM reservations").fetchall(),[("LOCAL-no-model",op,1)])
            # Separate offline receiver control: trace a trusted function on
            # a new completed local input, not the sealed child from the run.
            fn = runpy.run_path(str(BENCH/"local-dispatch-witness.py"))
            component = root/"receiver-control"
            component.mkdir(mode=0o700)
            put(component/"reserved.json",{"operation":op,"testLedger":True,"reserved":1})
            (component/"release").touch(mode=0o600)
            fd = os.open(component, os.O_RDONLY|os.O_DIRECTORY)
            try:
                self.assertEqual(fn["receiver"](fd,op),0)
            finally:
                os.close(fd)
            self.assertEqual(json.loads((component/"finished.json").read_text())["operation"],op)

    def test_journal_read_recovery_after_empty_wal_bootstrap(self):
        base = EXHIBIT/"integration-event-reconciler"
        module = runpy.run_path(str(base/"reconcile.py"))
        with tempfile.TemporaryDirectory(prefix="cp-journal-",dir=Path.home()) as tmp:
            p = Path(tmp)/"state.db"
            self.assertEqual(module["show"](str(p))["generation"],0)
            self.assertFalse(p.exists())
            with contextlib.closing(sqlite3.connect(p)) as seed:
                self.assertEqual(seed.execute("PRAGMA journal_mode=WAL").fetchone(),("wal",))
                self.assertEqual(seed.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall(),[])
            repo = {"full_name":module["REPO"]}
            event = {"repository":repo,"number":4,"action":"synchronize","pull_request":{"state":"open","draft":False,"base":{"repo":repo,"ref":"main","sha":"b"*40},"head":{"repo":repo,"sha":"c"*40}}}
            ident = "f5dc0038-a991-4ec1-bba6-57d4c8244983"
            with contextlib.closing(module["db"](str(p))) as conn:
                self.assertEqual(module["ingest"](conn,ident,"pull_request",event)["generation"],1)
            self.assertEqual(module["show"](str(p))["generation"],1)
            with contextlib.closing(module["db"](str(p))) as conn:
                self.assertEqual(module["ingest"](conn,ident,"pull_request",event)["generation"],1)
            self.assertEqual(module["show"](str(p))["decision"],"HOLD")

    def test_unreadable_journal_is_not_overwritten_or_approved(self):
        import io
        base = EXHIBIT/"integration-event-reconciler"
        with tempfile.TemporaryDirectory(prefix="cp-bad-journal-",dir=Path.home()) as tmp:
            p = Path(tmp)/"state.db"
            initial = b"interrupted non-database backup"
            p.write_bytes(initial)
            p.chmod(0o600)
            output = io.StringIO()
            with contextlib.redirect_stdout(output), self.assertRaises(SystemExit) as stopped:
                run_main(base/"reconcile.py", [p,"show"])
            self.assertEqual(stopped.exception.code, 2)
            self.assertEqual(json.loads(output.getvalue())["decision"],"HOLD")
            self.assertEqual(p.read_bytes(),initial)
            self.assertEqual(list(Path(tmp).iterdir()),[p])

    def test_reconciler_compatibility_adapters_preserve_offline_decisions(self):
        main = EXHIBIT/"integration-event-reconciler"
        canonical = EXHIBIT/"strict-local-gate"
        enforce = runpy.run_path(str(main/"enforce.py"))
        evaluator = runpy.run_path(str(main/"sponsor_gate.py"))
        direct = runpy.run_path(str(canonical/"sponsor_gate.py"))
        fixture = runpy.run_path(str(canonical/"test_private_receiver.py"))
        base, head, now = (fixture[k] for k in ("BASE","HEAD","NOW"))
        policy = {"pr":4,"head":head,"base":base}
        payload = f"{base} {head} {enforce['REF']}\n".encode()
        def unavailable(_):
            raise OSError("simulated service unavailable")
        pair = [m["evaluate"](4,head,read=unavailable,now=lambda:now,elapsed=lambda:0) for m in (direct,evaluator)]
        self.assertEqual(pair[0],pair[1])
        self.assertEqual(pair[1]["decision"],"HOLD")
        def result(mode):
            return enforce["admit"](payload,policy,read=lambda n,h:fixture["observations"](n,base,h,mode),fast_forward=lambda *_:True,clock=lambda:now)
        self.assertEqual(result("success"),(head,19))
        with self.assertRaises(enforce["Deny"]):
            result("outage")

if __name__ == "__main__":
    unittest.main()
