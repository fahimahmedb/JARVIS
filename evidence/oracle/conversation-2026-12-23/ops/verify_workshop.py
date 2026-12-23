"""Recompute the bounded candidate and its readback hashes, without a model or network."""

import hashlib
import json
from pathlib import Path
import sys

evidence = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(evidence.parents[2] / "deploy/conversation"))
import workshop
import skills_runtime as runtime


def check(ok):
    if not ok:
        raise ValueError("Écart entre le code, la règle et le reçu")


def verify(proof):
    for env in ["preproduction", "service"]:
        record = proof[env]
        plan = record["plan"]
        sample, stage = workshop.preview(plan)
        answer = hashlib.sha256(sample.encode()).hexdigest()
        trial = record["trial"]
        report = trial["report"]
        check(
            trial["events"]
            == ["queued", "building", "testing", "staging", "ready", "live"]
        )
        check(trial["target"] == plan["target"] == "bilan")
        check(trial["auto"] == 1 and trial["status"] == "live")
        check(report["version"] == runtime.release_id())
        check(
            report["judge"]
            == hashlib.sha256(
                (runtime.BASE / "evaluate_skill.py").read_bytes()
            ).hexdigest()
        )
        check(report["candidate"] == runtime.fingerprint(plan))
        check(report["stage_hash"] == stage and report["example"] == sample)
        check(
            report["comparison"]["candidate_digest"]
            == record["readback_sha256"]
            == answer
        )
        check(
            report["valid"] == 6
            and report["refused"] == 24
            and workshop.improved(report)
        )
        check(report["comparison"]["expected_fields"] == 2)
    check(proof["service"]["mac_readback_sha256"] == answer)
    check(proof["preproduction"]["undo_stop"] is True)
    return answer


if __name__ == "__main__":
    proof = json.loads((evidence / "code-pilot.json").read_text())
    print("Bilan M05 reproduit", verify(proof))
    proof["service"]["plan"]["blocks"].reverse()
    try:
        verify(proof)
    except ValueError:
        print("Permutation non approuvée refusée")
    else:
        sys.exit("Une autre composition a été acceptée")
