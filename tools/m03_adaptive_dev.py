"""Adapt one synthetic service plan after an already authorized discovery check."""
from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path
import tempfile

from jarvis.core import canonical, digest
from jarvis.document_batch_fixture import FixtureBatch
from jarvis.document_bundle_fixture import Authorization, encoded, oid
from jarvis.document_findings_policy import ConditionalPrerequisite
from tools.m03_autonomy_dev import Scenario


LAYOUT = {"analysis": (100, 90, 80), "integration": (50, 10), "operations": (20,)}


def fixture(root, mode):
    if mode not in {"required", "not_required", "unknown"}:
        raise ValueError("USE_FIXED_DISCOVERY_CASE")
    s = Scenario(root, layout=LAYOUT)
    extra, dependent, detector = s.orders[:3]
    literal = "action" if mode == "not_required" else "confirmed"
    if mode == "unknown":
        key = detector.project, detector.task_id
        a = s.authorizations[key]
        envelope = json.loads(a.envelope)
        envelope["sources"][1]["queries"] = ["annex"]
        req = encoded(dict(json.loads(a.request), manifest=envelope["sources"]))
        envelope = encoded(dict(envelope, request_digest=digest(req),
                                manifest_blob=oid(encoded(envelope["sources"]))))
        s.authorizations[key] = Authorization(req, envelope)
        detector = s.orders[2] = replace(detector, request_digest=digest(req), envelope_sha256=digest(envelope))
    rule = ConditionalPrerequisite(detector.task_id, literal, extra.task_id, "confirmed", dependent.task_id)
    return s, rule


def run(mode):
    with tempfile.TemporaryDirectory(prefix="jarvis-d04-refine-") as directory:
        s, rule = fixture(Path(directory), mode)
        with s.store:
            b = FixtureBatch(s.supervisor, tuple(s.orders), conditional_prerequisites=(rule,))
            report = b.advance()
            n = s.store.status()["event_count"]
            duplicate = b.advance()
            if duplicate["steps"] or n != s.store.status()["event_count"]:
                raise RuntimeError("DEV_DISCOVERY_REPEATED")
            a, z = (s.store.db.execute(
                    "SELECT COUNT(*) FROM events WHERE task_id=? AND kind='LEASED'", (ident,)
                    ).fetchone()[0] for ident in (rule.source_task_id, rule.dependent_task_id))
            return {"report": report, "extra_leases": a, "dependent_leases": z,
                    "detector": rule.detector_task_id, "extra": rule.source_task_id,
                    "dependent": rule.dependent_task_id, "app_in_control": True,
                    "real_service": False, "scope_expanded": False}


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(canonical({case: run(case) for case in ("required", "not_required", "unknown")}))
