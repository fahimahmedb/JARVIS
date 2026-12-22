"""Spend only an explicit M04 observation allowance on synthetic requests."""
from __future__ import annotations

import argparse
from pathlib import Path
import tempfile

from jarvis.core import canonical
from jarvis.document_batch_fixture import FixtureBatch
from jarvis.document_observation_budget import ObservationBudget
from tools.m03_autonomy_dev import Scenario


def run(total):
    with tempfile.TemporaryDirectory(prefix="jarvis-d04-budget-") as directory:
        s = Scenario(Path(directory), extra_first_annex=81_920)
        with s.store:
            expensive = s.orders[0].task_id
            batch = FixtureBatch(s.supervisor, tuple(s.orders), observation_budget=ObservationBudget(total, 2))
            first = batch.advance(limit=1)
            second = batch.advance()
            n = s.store.status()["event_count"]
            empty = batch.advance()
            if empty["steps"] or n != s.store.status()["event_count"]:
                raise RuntimeError("DEV_BUDGET_REPLAY")
            attempts = s.store.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0]
            reserved = second["observation_budget"]["reserved"]
            charged = second["observation_budget"]["charged"]
            assert reserved == 2 and charged + reserved <= total
            report = {"turns": first["steps"] + second["steps"], "budget": second["observation_budget"],
                      "expensive_task_id": expensive, "leases": attempts, "fresh_after_repeat": len(empty["steps"]),
                      "boundary": second["boundary"], "unattempted": second["unattempted"],
                      "runtime_quota_measured": False, "authority_granted": False}
            return report


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(canonical(dict(local_cap_10=run(10), local_cap_11=run(11))))
