"""Verify the M04 evidence-card CLI with a real, entirely synthetic archive.

Run where M04's jarvis/m04_evidence_cards.py at 8fca35e and the M03 manual
handoff at 2893a90 are present. This does not read a real project or open a service.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import subprocess
import sys

from dev.m04.run_dossier import ANNEX, LOG, DENY, SFD, PATHS
from jarvis.core import canonical, digest
from jarvis.m04_evidence_cards import SCHEMA
from tests.test_m06_literal_archive import archived_fixture


def run():
    with TemporaryDirectory() as work:
        root = Path(work)
        capture, docs, body, raw = archived_fixture(root)
        delivery, log = PATHS[-2:]
        def line(path, term):
            return next(i for i, row in enumerate(docs[path].split(b"\n"), 1)
                        if term.encode() in row)
        def card(card_id, kind, path=None, q=None, i=None):
            return dict(id=card_id, kind=kind, anchor=None if path is None else
                        dict(path=path,query=q,line=i if i is not None else line(path,q)))
        plan_pin = digest(raw)
        policy = dict(schema=SCHEMA, plan_sha256=plan_pin,
                      roles={SFD:"SPECIFICATION", delivery:"DELIVERY_INDEX", log:"TEST_LOG"},
                      cards=[card("spec","REQUIREMENT",SFD,ANNEX),
                             card("archived","ARCHIVED_TEST",log,LOG),
                             card("same_archive","ARCHIVED_TEST",log,LOG),
                             card("wrong_line","ARCHIVED_TEST",log,LOG,line(log,LOG)+1),
                             card("delivery_not_test","ARCHIVED_TEST",delivery,DENY,1),
                             card("absent","ARCHIVED_TEST",log,DENY,1),
                             card("unasked","REQUIREMENT",SFD,DENY,1),
                             card("activation","LIVE_OPERATION")])
        p, w = root / "plan.json", root / "policy.json"
        p.write_bytes(raw)
        w.write_text(canonical(policy),encoding="utf-8")
        command = [sys.executable,"-B","-S","-m","jarvis.m04_evidence_cards",
                   "--dossier",str(p),"--expected-plan-sha256",plan_pin,
                   "--policy",str(w),"--expected-policy-sha256",digest(w.read_bytes()),
                   "--capture",str(capture)]
        cp = subprocess.run(command,check=True,capture_output=True,timeout=10)
        value = json.loads(cp.stdout)
        observed = {c["id"]:c["status"] for c in value["cards"]}
        verified = "LITERAL_ANCHOR_VERIFIED_SEMANTIC_REVIEW_NEEDED"
        expected = dict(spec=verified, archived=verified, same_archive=verified,
                        wrong_line="LINE_NOT_RETAINED",
                        delivery_not_test="SOURCE_KIND_MISMATCH",
                        absent="NO_LITERAL_MATCH", unasked="NOT_REQUESTED",
                        activation="NOT_ESTABLISHED_BY_OFFLINE_EVIDENCE")
        if (observed != expected or value["distinct_matching_log_contents"] != 1
                or value["task_finish"] != "NOT_EXECUTED"
                or value["independent_test_executions"] != "UNKNOWN"
                or value["semantic_claim"] != "UNKNOWN"):
            raise ValueError("archive evidence misclassified")
        coverage = next(x for x in body["sources"] if x["path"] == log)
        (capture / ("github-real-blob-" + coverage["blob_oid"] + ".json")).unlink()
        cp = subprocess.run(command,capture_output=True,timeout=10)
        if cp.returncode != 2 or cp.stdout:
            raise ValueError("missing source emitted evidence cards")
        return {"source_count":len(docs), "bytes":sum(map(len,docs.values())),
                "card_statuses":observed, "distinct_matching_log_contents":1,
                "missing_archive_source_emits_report":False, "task_finish":"NOT_EXECUTED",
                "live_activation":"NOT_ESTABLISHED"}


if __name__ == "__main__":
    print(json.dumps(run(),sort_keys=True))
