"""Exercise an evidence prerequisite through the existing DEV supervisor."""
from __future__ import annotations

import argparse
from pathlib import Path
import tempfile

from jarvis.core import canonical
from jarvis.document_batch_fixture import FixtureBatch
from jarvis.document_findings_policy import RequiresFinding
from tools.m03_autonomy_dev import Scenario


def run(literal):
    # Both terms are synthetically authorized before the experiment. No free
    # queries or arbitrary source/project input through this entry point.
    if literal not in ("confirmed", "action"):
        raise ValueError("USE_FIXED_FIXTURE_CASE")
    with tempfile.TemporaryDirectory(prefix="jarvis-d04-policy-") as directory:
        s = Scenario(Path(directory))
        with s.store:
            child, parent = s.orders[:2]
            rule = RequiresFinding(parent.task_id, child.task_id, literal)
            batch = FixtureBatch(s.supervisor, tuple(s.orders), requirements=(rule,))
            report = batch.advance()
            n = s.store.status()["event_count"]
            second = batch.advance()
            if second["steps"] or n != s.store.status()["event_count"]:
                raise RuntimeError("PASS_REPLAYED")
            history = [r[0] for r in s.store.db.execute(
                "SELECT kind FROM events WHERE task_id=? ORDER BY seq", (child.task_id,))]
            return {"report": report, "dependent": child.task_id, "prerequisite": parent.task_id,
                    "dependent_admissions": history.count("SUBMITTED"),
                    "dependent_leases": history.count("LEASED"), "second_pass_effects": len(second["steps"]),
                    "synthetic_only": True, "real_service": False}


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(canonical(dict(sufficient=run("confirmed"), insufficient=run("action"))))
