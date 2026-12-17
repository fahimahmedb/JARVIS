"""A reserved document request stays unclaimed if its controller stops early.

Run only on this command's scratch Git/SQLite fixtures and child processes.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

from jarvis.core import Store, canonical, digest, _D04_CATALOG
from jarvis.document_batch_fixture import FixtureBatch
from tools.m03_autonomy_dev import Scenario
from tools.m03_document_cycle_dev import git
from jarvis.memory import GitMemory
from jarvis.supervisor import Supervisor


def _reserve_then_exit(base):
    s = Scenario(base)
    with s.store:
        # Keep the actual supervisor/store admission. Stop at receipt of the
        # call for the next stage, before the document consumer takes a lease.
        with patch.object(s.supervisor, "cycle", side_effect=lambda **_: os._exit(74)):
            FixtureBatch(s.supervisor, tuple(s.orders)).advance()
    raise RuntimeError("DEV_NO_PRECLAIM_BOUNDARY")


def run():
    with tempfile.TemporaryDirectory(prefix="jarvis-d04-pending-") as directory:
        root = Path(directory)
        code = ("import sys; from pathlib import Path; "
                "from tools.m03_preclaim_dev import _reserve_then_exit; "
                "_reserve_then_exit(Path(sys.argv[1]))")
        proc = subprocess.run([sys.executable, "-S", "-B", "-c", code, str(root)], timeout=25,
                              capture_output=True, text=True)
        if proc.returncode != 74:
            raise RuntimeError("DEV_CHILD_EXIT_NOT_OBSERVED")
        with Store(root / "state.sqlite", root / "cache") as reopened:
            before = reopened.status()
            if len(before["tasks"]) != 1 or before["receipts"]:
                raise RuntimeError("DEV_RESERVATION_NOT_OBSERVED")
            protected = before["tasks"][0]
            initial = reopened.run_once()
            if initial["status"] != "IDLE_NO_ADMISSIBLE_WORK" or before != reopened.status():
                raise RuntimeError("DEV_UNEXPECTED_DEFAULT_EFFECT")
            raw = b"ordinary independent fixture\n"
            repo = root / "repos" / "ordinary"
            repo.mkdir()
            (repo / "ordinary.txt").write_bytes(raw)
            manifest = dict(project="ordinary", tasks=[dict(op="line_count", name="ordinary.txt", expected=1,
                           source_sha=digest(raw), label="independent data", priority=1, capability="local")])
            (repo / "jarvis.json").write_text(canonical(manifest))
            git(repo, "init", "-q", "-b", "main")
            git(repo, "add", "-A")
            git(repo, "commit", "-qm", "ordinary synthetic fixture")
            memories = [GitMemory(path.parent, path.name, path.name) for path in sorted(repo.parent.iterdir())]
            ordinary = Supervisor(reopened, memories).cycle()
            result = ordinary["execution"]
            state = reopened.status()
            pending = next(r for r in state["tasks"] if r["id"] == protected["id"])
            trace = [r[0] for r in reopened.db.execute(
                "SELECT kind FROM events WHERE task_id=? ORDER BY seq", (protected["id"],))]
            if (trace != ["SUBMITTED", "D04_FIXTURE_QUEUE_ENROLLED"] or pending != protected
                    or ordinary["admission"]["status"] != "ADMITTED"
                    or ordinary["admission"]["task_id"] != result["task_id"] or result["status"] != "DONE_VERIFIED"):
                raise RuntimeError("DEV_PRECLAIM_FENCE_DRIFT")
            return dict(original_exit=proc.returncode, reopened_default=initial["status"],
                        document_status=pending["status"], document_attempts=pending["attempts"],
                        document_receipts=0, events=trace,
                        held_catalogues=reopened.db.execute("SELECT COUNT(*) FROM events WHERE kind=?",
                                                           (_D04_CATALOG,)).fetchone()[0],
                        ordinary_admission=ordinary["admission"]["status"], ordinary_result=result["status"],
                        ordinary_receipts=len(state["receipts"]), real_service=False)


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(canonical(run()))
