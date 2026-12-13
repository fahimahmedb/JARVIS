"""Runnable integration examples on frozen DEV fixtures. No user or service input."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from prototypes.feedback import assess, seal
from prototypes.information import advise
from prototypes.paired import summarize
from tests.test_dev import sample_rows
from tests.vectors import info_examples
from replay import FEEDBACK_SHA
from hashlib import sha256


def mission_fields(report):
    """Subset for a complete one-mission M01 report. No inferred success or human cost."""
    if (report.get("scope") != "archived_phase_and_wire_metrics_only"
            or report.get("status") == "PARTIAL_FAILED_ARCHIVE"
            or not report.get("native_totals") or not report.get("requests")
            or report.get("cleanup_marker") is not True):
        return None  # keep the assignment pending reconciliation, never count missing as zero
    t = report["native_totals"]
    return dict(wall=report["wall_s"], calls=len(report["requests"]),
                tokens=(t["fresh_tokens"],t["cached_tokens"],t["generated_tokens"]))


def examples():
    trace = json.loads((HERE/"evidence/replay.json").read_text())
    archive = trace["archive_only"]
    fields = mission_fields(archive)
    if mission_fields(dict(archive,status="PARTIAL_FAILED_ARCHIVE")) is not None:
        raise ValueError("partial report")
    # Independent simulation: these six pairs do NOT describe the archived mission.
    pairs = summarize(sample_rows(), "E", expected=[f"d{i}" for i in range(6)])
    raw = (HERE/"fixtures/m02-feedback-7678932841.py.txt").read_bytes()
    if sha256(raw).hexdigest()!=FEEDBACK_SHA:
        raise ValueError("M02 source drift")
    ns = {}
    exec(compile(raw,"<M02-7678932841>","exec"),ns)
    rows = {"X":(1,1,(),True,True,False), "Y":(1,6,("X",),True,True,False),
            "Z":(1,5,(),True,True,False)}
    # Optima by inspection for this tiny example only. Never pass them to a model.
    stale = (seal(rows,1,"v1"),5)
    valid = (seal(rows,2,"v1"),7)
    statuses = [assess(ns["project_feedback"],rows,2,"v1",reference,proposal)["status"]
                for reference,proposal in [(stale,["Z"]),(valid,["Z"]),(valid,["X","Y"])]]
    args = next(args for name,*args in info_examples() if name=="synergy")
    flags = dict(current=True,confirmed=True,running=True,objective="maximin")
    adv = [advise(*args,**flags,depth=i) for i in range(3)]
    d04 = json.loads((HERE/"evidence/transfer-dev.json").read_text())[3]
    view = trace["transfer_dev_search_only"][3]
    # Display only what was already visible in a synthetic M04 search. No controller context.
    lines = [m["excerpt"] for m in view["matches"]]
    if (fields["tokens"]!=(927,871,86) or fields["calls"]!=2 or statuses!=["UNKNOWN","REVISE","ACCEPT"]
            or [a["guarantee"] for a in adv]!=[4,4,8] or any(a["execution_authorized"] for a in adv)
            or pairs["mean_cluster_delta"]>=0 or pairs["per_pair_delta"]<=0
            or d04["id"]!="D04" or lines!=d04["document"].splitlines()
            or d04["authority_granted"] is not False or d04["claim_status"]!="UNKNOWN"):
        raise ValueError("example drift")
    return {
        "M01_archive_only":dict(fields,success=None,human=None),
        "M01_simulated_only":{k:pairs[k] for k in ("per_pair_delta","mean_cluster_delta","promotion")},
        "M02_stale_suboptimal_optimal":statuses,
        "M03_guarantee_by_depth":[a["guarantee"] for a in adv],
        "M04_M05_M06_D04_synthetic_view":{
            "id":d04["id"],"blob":d04["blob"],"excerpts":lines,
            "reported":"Le lanceur s’est terminé, le traitement enfant a échoué avant contrôle.",
            "claim_status":d04["claim_status"],"authority_granted":d04["authority_granted"],
            "next_evidence":"Résultat indépendant du traitement enfant. Aucune action déclenchée."}}


if __name__ == "__main__":
    print(json.dumps(examples(),indent=2,ensure_ascii=False))
