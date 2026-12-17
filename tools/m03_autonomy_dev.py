"""Exercise an autonomous pass of independent, synthetic service requests.

No arguments, real documents, credentials, network or background tasks.
Run with: python3 -S -B -m tools.m03_autonomy_dev
"""
from __future__ import annotations

import argparse
from pathlib import Path
import tempfile

from jarvis.core import Store, canonical, digest
from jarvis.document_batch_fixture import FixtureBatch
from jarvis.document_bundle_fixture import Authorization, POLICY, encoded, oid
from jarvis.document_service import FixtureMission, read_fixture_receipt
from jarvis.memory import GitMemory
from jarvis.supervisor import Supervisor, task_id
from tools.m03_document_cycle_dev import git


# Each task reads a separate pair of synthetic files. The project at
# priority 20 should get a turn before the first project gets a second.
PLAN = {"analysis": (90, 80), "integration": (50, 10), "operations": (20,)}


class Scenario:
    def __init__(self, base: Path, *, missing_evidence=True, extra_first_annex=0, layout=None):
        if type(extra_first_annex) is not int or not 0 <= extra_first_annex <= 131_072:
            raise ValueError("USE_FIXED_SYNTHETIC_ANNEX")
        layout = PLAN if layout is None else layout
        if (type(layout) is not dict or set(layout) != {"analysis", "integration", "operations"}
                or any(type(v) is not tuple or not 1 <= len(v) <= 5 or any(type(p) is not int or
                       not 1 <= p <= 100 for p in v) or len(set(v)) != len(v) for v in layout.values())):
            raise ValueError("USE_FIXED_SYNTHETIC_LAYOUT")
        self.db = base / "state.sqlite"
        self.cache = base / "cache"
        self.cache.mkdir()
        self.authorizations, self.orders, self.memories = {}, [], []
        for project, priorities in layout.items():
            repo = base / "repos" / project
            repo.mkdir(parents=True)
            git(repo, "init", "-q", "-b", "main")
            specs = []
            for priority in priorities:
                root, extra = f"brief-{priority}.txt", f"annex-{priority}.txt"
                first = f"confirmed action in brief {priority}\n".encode()
                second = f"confirmed in annex {priority}\n".encode()
                if project == "analysis" and priority == 90:
                    second += b"x" * extra_first_annex
                if missing_evidence and priority == 50:
                    second = b"no matching line here\n"
                (repo / root).write_bytes(first)
                (repo / extra).write_bytes(second)
                specs.append(dict(op="sha256", name=root, expected=digest(first), source_sha=digest(first),
                                  label="compare literal evidence", priority=priority, capability="local"))
            (repo / "jarvis.json").write_bytes(encoded(dict(project=project, tasks=specs)))
            git(repo, "add", "-A")
            git(repo, "commit", "-qm", "synthetic service requests")
            memory = GitMemory(repo.parent, project, project)
            self.memories.append(memory)
            for spec in specs:
                ident = task_id(project, spec)
                pair = [spec["name"], f"annex-{spec['priority']}.txt"]
                rows = []
                for name in pair:
                    raw = (repo / name).read_bytes()
                    rows.append(dict(path=name, blob_oid=oid(raw), sha256=digest(raw),
                                     queries=["confirmed", "action"]))
                request = encoded(dict(task="D04-v1", objective="Compare two literal terms", manifest=rows))
                envelope = encoded(dict(project=project, task_id=ident, request_origin="fixture-only",
                                        objective_version=1, commit=memory.head(), citation_policy=POLICY,
                                        sources=rows, manifest_blob=oid(encoded(rows)), request_digest=digest(request)))
                self.authorizations[project, ident] = Authorization(request, envelope)
                self.orders.append(FixtureMission(project=project, task_id=ident, selected_path=pair[0],
                                                  objective_version=1, request_digest=digest(request),
                                                  envelope_sha256=digest(envelope), resolve=self.resolve,
                                                  minimum_contents=2, compare_all=True))
        self.store = Store(self.db, self.cache, create=True)
        self.supervisor = Supervisor(self.store, self.memories)

    def resolve(self, project, ident):
        return self.authorizations.get((project, ident))

    def batch(self):
        return FixtureBatch(self.supervisor, tuple(self.orders))


def run():
    with tempfile.TemporaryDirectory(prefix="jarvis-d04-auto-") as directory:
        s = Scenario(Path(directory))
        with s.store:
            batch = s.batch()
            result = batch.advance()
            n = s.store.status()["event_count"]
            # Another poll must find no eligible work and create no new event.
            again = batch.advance()
            state = s.store.status()
            if again["steps"] or n != state["event_count"]:
                raise RuntimeError("DEV_BATCH_REPEATED")
            leases = s.store.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0]
            reviews = s.store.db.execute(
                "SELECT COUNT(*) FROM events WHERE kind='D04_FIXTURE_REVIEWED'").fetchone()[0]
            if leases != len(s.orders) or reviews != len(state["receipts"]):
                raise RuntimeError("DEV_BATCH_INCOMPLETE")
        verified = []
        with Store(s.db, s.cache) as reopened:
            for step in result["steps"]:
                if step["status"] == "DONE_VERIFIED":
                    obs = read_fixture_receipt(reopened, step["task_id"], expected_anchor=step["archive_sha256"])
                    if obs["attempt_id"] != step["attempt_id"] or obs["replay_allowed"]:
                        raise RuntimeError("DEV_BATCH_REOPEN")
                    verified.append(step["attempt_id"])
            if reopened.status()["event_count"] != n:
                raise RuntimeError("DEV_BATCH_REOPEN_MUTATION")
        return {"result": result, "leases": leases, "verified_after_reopen": len(verified),
                "review_count": reviews, "receipt_count": len(state["receipts"]), "events": n,
                "same_process_second_poll_steps": len(again["steps"]), "real_service": False}


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(canonical(run()))
