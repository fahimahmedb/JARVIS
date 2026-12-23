"""Recompute the bounded candidate and its readback hashes, without a model or network."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys

HISTORICAL_COMMIT = "0c57b2e90722a6a3683d6b596cb720ffe166e2c5"
evidence = Path(__file__).resolve().parents[1]
repo_root = evidence.parents[2]
sys.path.insert(0, str(repo_root / "deploy/conversation"))
import workshop
import skills_runtime as runtime


def check(ok):
    if not ok:
        raise ValueError("Écart entre le code, la règle et le reçu")


def historical_release_id(commit=HISTORICAL_COMMIT):
    hashes = {}
    for name in runtime.VERSIONED:
        blob = subprocess.check_output(
            ["git", "-C", str(repo_root), "cat-file", "blob", f"{commit}:deploy/conversation/{name}"],
            env={"PATH": "/usr/bin:/bin", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null"},
        )
        hashes[name] = hashlib.sha256(blob).hexdigest()
    return runtime.fingerprint(hashes)


def verify(proof):
    current_version = runtime.release_id()
    historical_mode = False
    hist_version = None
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
        if report["version"] != current_version:
            if hist_version is None:
                hist_version = historical_release_id()
            check(report["version"] == hist_version)
            historical_mode = True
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
    return answer, historical_mode, current_version


if __name__ == "__main__":
    proof = json.loads((evidence / "code-pilot.json").read_text())
    answer, historical_mode, current_version = verify(proof)
    if historical_mode:
        print(
            f"Bilan M05 historique vérifié contre {HISTORICAL_COMMIT[:8]} ({answer}); "
            f"nouvelle release_id={current_version[:12]} exige une requalification Atelier sur Oracle ARM"
        )
    else:
        print("Bilan M05 reproduit", answer)
    proof["service"]["plan"]["blocks"].reverse()
    try:
        verify(proof)
    except ValueError:
        print("Permutation non approuvée refusée")
    else:
        sys.exit("Une autre composition a été acceptée")
