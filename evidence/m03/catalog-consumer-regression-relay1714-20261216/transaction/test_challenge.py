from __future__ import annotations

import json
import sqlite3
from contextlib import closing
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from jarvis.core import Store, Refusal, digest, observe

ROOT = Path(__file__).resolve().parent.parent


class ChallengeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="jarvis-challenge-")
        self.base = Path(self.temp.name)
        self.fixtures = self.base / "fixtures"
        self.fixtures.mkdir()
        data = b"one\ntwo\n"
        (self.fixtures / "a.txt").write_bytes(data)
        self.db = self.base / "state.sqlite"
        self.store = Store(self.db, self.fixtures, create=True)
        self.task = self.store.submit("p", "line_count", "a.txt", 2, digest(data))

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def test_receipt_content_corruption_refused(self):
        self.assertEqual(self.store.run_once()["status"], "DONE_VERIFIED")
        self.store.close()
        with closing(sqlite3.connect(self.db)) as tamper, tamper:
            tamper.execute("UPDATE receipts SET evidence=?", (json.dumps({
                "op": "line_count", "input": "a.txt", "expected": 2,
                "result": 2, "source_sha256": "0"*64, "source_bytes": 8
            }),))
        with self.assertRaisesRegex(Refusal, "RECEIPT_EVIDENCE_INVARIANT"):
            with Store(self.db, self.fixtures):
                pass

    def test_T14_crash_after_receipt_insert_before_commit(self):
        child_code = """
import json, os, sys
from pathlib import Path
from jarvis.core import Store, observe
with Store(Path(sys.argv[1]), Path(sys.argv[2])) as s:
    lease = s.claim('crashed-finalizer', seconds=1)
    proposal = observe(s.fixtures, lease['op'], lease['input'])
    print(json.dumps({'lease':lease,'proposal':proposal}), flush=True)
    original_event = s.event
    def crash_before_commit(kind, task_id=None, **detail):
        if kind == 'DONE_VERIFIED':
            # Real production finish has updated task and inserted receipt
            # in this transaction. Exit before event and COMMIT.
            assert s.db.execute('SELECT count(*) FROM receipts').fetchone()[0] == 1
            assert s.db.execute('SELECT status FROM tasks').fetchone()[0] == 'DONE_VERIFIED'
            os._exit(74)
        original_event(kind, task_id, **detail)
    s.event = crash_before_commit
    s.finish(lease, proposal)
"""
        proc = subprocess.run([sys.executable, "-c", child_code, str(self.db), str(self.fixtures)],
                              cwd=ROOT, capture_output=True, text=True, timeout=20)
        self.assertEqual(proc.returncode, 74, proc.stderr)
        previous = json.loads(proc.stdout)
        self.store.close()
        self.store = Store(self.db, self.fixtures)
        snapshot = self.store.status()
        self.assertEqual(snapshot["tasks"][0]["status"], "LEASED")
        self.assertEqual(snapshot["receipts"], [])
        now = previous["lease"]["lease_until"] + 1
        lease = self.store.claim("replacement", seconds=30, now=now)
        self.assertGreater(lease["generation"], previous["lease"]["generation"])
        with self.assertRaisesRegex(Refusal, "STALE"):
            self.store.finish(previous["lease"], previous["proposal"], now=now)
        self.assertEqual(self.store.finish(lease, previous["proposal"], now=now)["status"], "DONE_VERIFIED")
        self.assertEqual(len(self.store.status()["receipts"]), 1)


if __name__ == "__main__":
    unittest.main()
