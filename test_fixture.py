import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from pathlib import Path

ENTRY = Path(__file__).resolve().parent


def run(args, cwd=ENTRY, timeout=10):
    return subprocess.run(
        [sys.executable, str(ENTRY / args[0])] + args[1:],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def query(db, sql, params=()):
    conn = sqlite3.connect(db)
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


class FixtureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.db = self.tmp.name

    def tearDown(self):
        os.unlink(self.db)

    def test_crash_no_ack_then_retry_ack_yields_two_a_rows(self):
        # Spawn fixture.py DB ID [--crash]: exit 75 without ACK after commit,
        # then retry ACK yields two A rows.
        r1 = run(["fixture.py", self.db, "A", "--crash"])
        self.assertEqual(r1.returncode, 75)
        self.assertEqual(r1.stdout, "")

        r2 = run(["fixture.py", self.db, "A"])
        self.assertEqual(r2.returncode, 0)
        self.assertEqual(r2.stdout, "ACK\n")

        self.assertEqual(query(self.db, "SELECT job_id FROM receipts"), [("A",), ("A",)])


class CandidateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.db = self.tmp.name

    def tearDown(self):
        os.unlink(self.db)

    def _spawn(self, *args):
        return run(["candidate.py", self.db] + list(args))

    def test_after_exit75_no_ack_one_a_replay_no_duplicate(self):
        # --after: exit 75 with no ACK; leaves one A and replay ACK does not duplicate.
        r1 = self._spawn("A", "payload", "--after")
        self.assertEqual(r1.returncode, 75)
        self.assertEqual(r1.stdout, "")
        self.assertEqual(query(self.db, "SELECT job_id, payload FROM receipts"), [("A", "payload")])

        r2 = self._spawn("A", "payload")
        self.assertEqual(r2.returncode, 0)
        self.assertEqual(r2.stdout, "ACK\n")
        self.assertEqual(query(self.db, "SELECT job_id, payload FROM receipts"), [("A", "payload")])

    def test_before_exit75_zero_replay_ack_creates_one(self):
        # --before: exit 75 with no ACK; leaves zero and replay ACK creates one.
        r1 = self._spawn("A", "payload", "--before")
        self.assertEqual(r1.returncode, 75)
        self.assertEqual(r1.stdout, "")
        self.assertEqual(query(self.db, "SELECT job_id, payload FROM receipts"), [])

        r2 = self._spawn("A", "payload")
        self.assertEqual(r2.returncode, 0)
        self.assertEqual(r2.stdout, "ACK\n")
        self.assertEqual(query(self.db, "SELECT job_id, payload FROM receipts"), [("A", "payload")])

    def test_distinct_b_same_payload_survives(self):
        # distinct B with same payload survives.
        r1 = self._spawn("A", "payload")
        self.assertEqual(r1.returncode, 0)
        self.assertEqual(r1.stdout, "ACK\n")

        r2 = self._spawn("B", "payload")
        self.assertEqual(r2.returncode, 0)
        self.assertEqual(r2.stdout, "ACK\n")
        self.assertEqual(
            query(self.db, "SELECT job_id, payload FROM receipts ORDER BY job_id"),
            [("A", "payload"), ("B", "payload")],
        )

    def test_lost_reply_with_intervening_same_payload_job(self):
        # Each call is a fresh process; query the database after each one.
        both = [("A", "payload"), ("B", "payload")]
        cases = (
            (("A", "payload", "--after"), 75, "", both[:1]),
            (("B", "payload"), 0, "ACK\n", both),
            (("A", "payload"), 0, "ACK\n", both),
            (("A", "different"), 65, "", both),
            (("B", "payload"), 0, "ACK\n", both),
        )
        for args, status, stdout, rows in cases:
            with self.subTest(args=args):
                result = self._spawn(*args)
                self.assertEqual(result.returncode, status)
                self.assertEqual(result.stdout, stdout)
                if status:
                    self.assertNotIn("ACK", result.stderr)
                self.assertEqual(
                    query(self.db, "SELECT job_id, payload FROM receipts ORDER BY job_id"),
                    rows,
                )

    def test_reuse_a_different_payload_exit65_no_ack(self):
        # reuse A with different payload exits 65 without ACK.
        r1 = self._spawn("A", "payload")
        self.assertEqual(r1.returncode, 0)
        self.assertEqual(r1.stdout, "ACK\n")

        r2 = self._spawn("A", "other")
        self.assertEqual(r2.returncode, 65)
        self.assertEqual(r2.stdout, "")
        self.assertEqual(query(self.db, "SELECT job_id, payload FROM receipts"), [("A", "payload")])


if __name__ == "__main__":
    unittest.main()
