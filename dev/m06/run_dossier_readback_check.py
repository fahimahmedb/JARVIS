"""M06 independent end-to-end archive and delivery identities, on synthetic data.

Run with M03's jarvis/m03_dossier_delivery.py, m03_manual_review_chain.py and
m03_manual_handoff.py at 04a23697f5b5599e0a5a66d97404108a235490d4 present.

python -B -S -m dev.m06.run_dossier_readback_check
"""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from jarvis.core import canonical, digest
from jarvis.m04_dossier import inspect_dossier
from jarvis.m06_literal_review import review
from tests.test_m06_literal_archive import archived_fixture


def check(ok, label):
    if not ok:
        raise ValueError(label)


def verify_digest(data, field):
    return digest(canonical({k: v for k,v in data.items() if k != field}).encode()) == data[field]


def run():
    with TemporaryDirectory() as work:
        root = Path(work)
        capture, docs, body, raw = archived_fixture(root)
        mode, plan_pin = body["mode"], digest(raw)
        plan = root / "plan.json"
        plan.write_bytes(raw)
        state = root / "delivery-state"
        receipt = inspect_dossier(raw, expected_plan_sha256=plan_pin, root=capture, mode=mode)
        literal_review = review(raw, plan_pin, canonical(receipt).encode(), root=capture, mode=mode)
        review_pin = digest(canonical(literal_review).encode())
        command = [sys.executable, "-B", "-S", "-m", "jarvis.m03_dossier_delivery",
                   "--state-dir", str(state)]

        def invoke(*args):
            return subprocess.run(command + list(args), capture_output=True, timeout=10)
        def accept(*args):
            cp = invoke(*args)
            check(cp.returncode == 0, "CLI returned a refusal")
            return cp.stdout, json.loads(cp.stdout)
        def reject(*args, expected):
            cp = invoke(*args)
            check(cp.returncode == 2 and not cp.stdout
                  and json.loads(cp.stderr)["reason"] == expected, "wrong refusal")

        run_args = ["--plan", str(plan), "--expected-plan-sha256", plan_pin,
                    "--capture", str(capture)]
        first_wire, first = accept("run","--request-id","synthetic-a", *run_args)
        second_wire, second = accept("run","--request-id","synthetic-b", *run_args)

        for out, name in [(first,"synthetic-a"), (second,"synthetic-b")]:
            report = out["report"]
            check(out["request_id"] == name and out["attempt"] == 1, "wrong request")
            check(verify_digest(out,"delivery_sha256") and verify_digest(report,"report_sha256"),
                  "digest")
            check(report["plan_sha256"] == plan_pin
                  and report["source_receipt_sha256"] == receipt["result_sha256"]
                  and report["literal_review_sha256"] == review_pin, "source identity")
            check(report["semantic_claim"] == "UNKNOWN"
                  and report["independent_authorship"] == "UNKNOWN"
                  and report["remote_freshness"] == "NOT_ESTABLISHED_BY_THIS_COMMAND"
                  and report["task_finish"] == "NOT_EXECUTED"
                  and report["model_used"] is False
                  and report["authority_granted"] is False
                  and report["mission_qualified"] is False, "scope promoted")
            check(report["counts"]["paths"] == len(docs) and report["counts"]["references"] == 7,
                  "coverage")
        check(first["report"] == second["report"], "identical archive changed original proof")
        check(first["delivery_sha256"] != second["delivery_sha256"], "delivery IDs conflated")

        # Each invocation uses a fresh process. Move the archive away and drop
        # the externally supplied plan file: readback must not need either.
        capture.rename(root / "removed-from-service")
        plan.unlink()
        def inputs(name, expected):
            return ("readback","--request-id",name,"--expected-plan-sha256",plan_pin,
                    "--expected-delivery-sha256",expected)
        a = inputs("synthetic-a",first["delivery_sha256"])
        b = inputs("synthetic-b",second["delivery_sha256"])
        wrong = inputs("synthetic-b",first["delivery_sha256"])
        check(accept(*a)[0] == first_wire and accept(*b)[0] == second_wire,
              "restarted reader changed result or needed deleted inputs")
        reject(*wrong,expected="M03_DELIVERY_REPORT_PIN")
        accept("stop")
        reject(*a,expected="M03_DELIVERY_STOPPED")
        accept("resume")
        check(accept(*a)[0] == first_wire, "resume rewrote historical proof")
        return {"paths":len(docs), "plan_sha256":plan_pin,
                "same_report_sha256":first["report"]["report_sha256"],
                "source_receipt_sha256":receipt["result_sha256"],
                "two_distinct_delivery_sha256":[first["delivery_sha256"],second["delivery_sha256"]],
                "same_bytes_after_restart_and_resume":True,
                "different_request_pin_rejected":True,"stop_blocks_readback":True,
                "runtime_qualification":"NOT_ESTABLISHED"}


if __name__ == "__main__":
    print(json.dumps(run(),sort_keys=True))
