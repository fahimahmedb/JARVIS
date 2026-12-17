"""Cross the frozen M04 example with the controller and recovered copy.

Only the published synthetic seven-source request is accepted here. No
document path, account, endpoint, deployment or new live grant is selected.
"""
from pathlib import Path
from tempfile import TemporaryDirectory

from dev.m04.owner_scenario import OBJECTIVE, TERMS
from dev.m04.run_plan import PIN
from dev.m06.recover_example import _capture
from jarvis.core import Store, canonical, digest
from jarvis.document_bundle_fixture import encoded, oid
from jarvis.m04_plan import inspect_plan, parse_plan
from jarvis.m06_archive import compare_quarantined_copy
from jarvis.model import strict_json


EXPECTED_RESULT = "5f19b55215fec72e84eb2d0349c26cca04bbc916e1710ccca50704aff4d0b906"
SHARED = ("status", "project", "commit", "minimum_distinct_contents", "paths",
          "distinct_contents", "findings", "semantics", "independence", "semantic_claim",
          "current_authority", "task_finish", "authority_granted")


def require(ok, code):
    if not ok:
        raise ValueError(code)


def match(raw, manual, anchor, retained):
    plan = parse_plan(raw, expected_plan_sha256=PIN)
    body = {k: v for k, v in manual.items() if k != "result_sha256"}
    require(digest(encoded(body)) == manual["result_sha256"] == EXPECTED_RESULT
            and manual["plan_sha256"] == PIN and manual["mode"] == plan.mode == "LOCAL_MAIN_ONLY"
            and manual["commit"] == plan.grant.commit
            and manual["objective"] == plan.objective and manual["authority_granted"] is False
            and manual["mission_qualified"] is False and manual["model_used"] is False,
            "M06_MANUAL_RESULT")
    rows = []
    for path, blob in plan.grant.sources:
        src = retained["sources"][path]
        require(oid(src) == blob, "M06_SOURCE_BYTES")
        rows.append(dict(path=path, blob_oid=blob, sha256=digest(src), queries=list(plan.queries)))
    require(set(retained["sources"]) == {r["path"] for r in rows}
            and [(r["path"], r["blob"], r["sha256"]) for r in manual["sources"]]
            == [(r["path"], r["blob_oid"], r["sha256"]) for r in rows], "M06_PATHS")
    wanted = digest(encoded(dict(task="D04-v1", objective=plan.objective, manifest=rows)))
    service = strict_json(retained["brief"].decode())
    require(service["request_digest"] == anchor["request_digest"] == wanted
            and service["review_sha256"] == anchor["review_sha256"]
            and service["attempt_id"] == anchor["attempt_id"]
            and service["task_id"] == anchor["task_id"]
            and service["profiled_fence_sha256"] == anchor["profiled_fence_sha256"]
            and service["review"] == "DEV_TEXT_REVIEWED"
            and manual["comparison"]["review"] == "NO_INDEPENDENT_REVIEW",
            "M06_DIFFERENT_REQUEST_OR_ATTEMPT")
    # Include the exact path partition, references and LF line numbers, not
    # only a sequence of positive counts. Never equate the two review states.
    require(canonical({k: service[k] for k in SHARED}) ==
            canonical({k: manual["comparison"][k] for k in SHARED}), "M06_DIFFERENT_EVIDENCE")


def run():
    with TemporaryDirectory(prefix="m06-plan-copy-") as outside:
        copy_path = Path(outside) / "copy.sqlite"
        with TemporaryDirectory(prefix="m06-plan-source-") as tmp:
            root = Path(tmp)
            anchor, retained, counts = _capture(root, copy_path)
            observed = strict_json(retained["brief"].decode())
            raw = (canonical(dict(
                schema="JARVIS-M04-OFFLINE-PLAN/1", repository="fahimahmedb/JARVIS",
                mode="LOCAL_MAIN_ONLY", commit=observed["commit"], objective=OBJECTIVE,
                sources=[dict(path=p, blob=oid(b)) for p, b in retained["sources"].items()],
                queries=list(TERMS), minimum_contents=2, max_lines=5)) + "\n").encode()
            manual = inspect_plan(raw, expected_plan_sha256=PIN, root=root / "synthetic",
                                  mode="LOCAL_MAIN_ONLY")
        require(not root.exists(), "M06_SYNTHETIC_ORIGIN_RETAINED")

        def separate_record(project, task_id):
            require((project, task_id) == (anchor["project"], anchor["task_id"]), "M06_WRONG_SCOPE")
            return dict(anchor, quarantined=True, stop=False, authority_current=True,
                        lease_invalidated=True, post_snapshot_effects="RECONCILED")

        with Store(copy_path, Path(outside) / "no-fixtures") as copy:
            checked = compare_quarantined_copy(copy, project=anchor["project"], task_id=anchor["task_id"],
                                               current=separate_record, retained=retained)
            require(checked["retained"] == "DEV_SOURCE_RENDER_AND_COUNTS_MATCH"
                    and checked["authority_granted"] is checked["replay_allowed"]
                    is checked["resume_allowed"] is False, "M06_COPY")
        match(raw, manual, anchor, retained)
        # Controlled negative: same totals, wrong LF line or different attempt.
        changed = strict_json(retained["brief"].decode())
        changed["findings"][0]["references"][0]["lines_shown"][0] += 1
        for record, trial, code in (
                (anchor, dict(retained, brief=encoded(changed)), "M06_DIFFERENT_EVIDENCE"),
                (dict(anchor, attempt_id="f"*64), retained, "M06_DIFFERENT_REQUEST_OR_ATTEMPT")):
            try:
                match(raw, manual, record, trial)
            except ValueError as exc:
                require(str(exc) == code, "M06_WRONG_REFUSAL")
            else:
                raise ValueError("M06_ACCEPTED_DIFFERENT_EVIDENCE")
    return dict(status="DEV_FROZEN_AND_RECOVERED_FINDINGS_MATCH", bounds=counts,
                plan_sha256=PIN, manual_result_sha256=EXPECTED_RESULT,
                comparisons=["paths", "blobs", "queries", "bounds", "references", "LF lines"],
                refused=["same counts with changed line", "other attempt"],
                manual_review="NO_INDEPENDENT_REVIEW", service_review="DEV_TEXT_REVIEWED",
                mission_qualified=False, authority_granted=False, replay_allowed=False)


if __name__ == "__main__":
    print(canonical(run()))
