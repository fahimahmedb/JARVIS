"""Targeted offline documentary mission, on synthetic data only.

The default command is the manual route. --cycle uses the independently
assembled local M03 service. --astra adds a conditional offline M02 check.
None of these modes can use a project supplied by the operator.
"""
from __future__ import annotations

import argparse
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

from jarvis.core import canonical, digest
from jarvis.m04_dossier import inspect_dossier, main as manual, SCHEMA

from .owner_scenario import _padding, _prepare, _run_git, require

# Sizes of the seven intended roles of documents, not their content or blobs.
SIZES = (9306, 9702, 661023, 13688, 1219, 559, 565)
PATHS = ("MANDAT.md", "ROADMAP.md", "ETAT.md", "docs/oracle/reuse/CAPABILITES.md",
         "docs/lot-06/03_SFD.md", "evidence/lot-06/DELIVERY.md",
         "evidence/lot-06/tests-focused.log")
ADMIT, DENY, ABSENT = "L06=ADMIS", "L06=REFUSÉ", "L06=REPORTÉ"
ANNEX, LOG = "périmètre du scénario", "test_verification_ciblee"
SFD = PATHS[4]
OBJECTIVE = ("Comparer les mentions admises et refusées dans les pièces fictives, "
             "sans inventer le sens des lignes ou effacer une pièce non interrogée.")
MINIMUM = 3
EVENTS = ["SUBMITTED", "LEASED", "D04_FIXTURE_ATTEMPT", "D04_FIXTURE_BUNDLE_BOUND",
          "D04_FIXTURE_REVIEWED", "D04_FIXTURE_RENDERED", "DONE_VERIFIED"]


def material(counterfactual=False):
    docs = {}
    for i, (path, target) in enumerate(zip(PATHS, SIZES, strict=True)):
        marker = DENY if i in (2, 3) or (i == 4 and not counterfactual) else ADMIT
        label = f"{ANNEX} exact" if path == SFD else LOG if path == PATHS[-1] else "cadrage fictif"
        line = f"Dossier synthétique {i+1} : {label}, mention {marker} à relire.\n".encode()
        # Force the UTF-8 É of ETAT's label across the nominal 40th cut.
        before = (40 * 16384 - 1 - line.index("É".encode()) if i == 2 else target - len(line))
        docs[path] = _padding(before) + line + _padding(target - before - len(line))
        require(len(docs[path]) == target, "synthetic size changed")
    return docs


def request(root, *, mode="targeted", counterfactual=False):
    source_data = material(counterfactual)
    repo, commit, rows = _prepare(root, source_data)
    terms = [
        [ADMIT, DENY], [ADMIT, DENY], [DENY, ADMIT, ABSENT], [DENY, ADMIT],
        [ANNEX, ADMIT], [ADMIT, DENY], [LOG, DENY],
    ]
    if mode == "global":
        terms = [[ABSENT, "L06=ANNULÉ"] for _ in PATHS]
    elif mode == "not_requested":
        terms[4] = []
    elif mode == "no_match":
        terms[4] = [ABSENT]
    else:
        require(mode == "targeted", "unknown demo mode")
    manifest = [
        dict(path=row["path"], blob_oid=row["blob_oid"], sha256=row["sha256"], queries=query)
        for row, query in zip(rows, terms, strict=True)
    ]
    primary = [ABSENT, "L06=ANNULÉ"] if mode == "global" else [ADMIT, DENY]
    body = dict(schema=SCHEMA, repository="fahimahmedb/JARVIS", mode="LOCAL_MAIN_ONLY",
                commit=commit, objective=OBJECTIVE, sources=manifest,
                primary_queries=primary, minimum_contents=MINIMUM)
    return repo, source_data, body, (canonical(body) + "\n").encode()


def evaluate(body, docs, receipt):
    stored = receipt["comparison"]
    check = receipt["profile_screen"]
    require(receipt["total_bytes"] == sum(SIZES) == 696062, "wrong fixture coverage")
    expected = []
    for path, size in zip(PATHS, SIZES, strict=True):
        expected.append((size + 16383) // 16384)
    require(expected == [r["pages"] for r in check["paths"]], "coverage did not match raw fixture")
    require(receipt["authority_granted"] is receipt["model_used"] is False
            and receipt["task_finish"] == "NOT_EXECUTED", "manual request gained rights")
    per_query = {r["query"]: r for r in stored["findings"]}
    require(len(per_query) == len({q for p in body["sources"] for q in p["queries"]})
            and stored["commit"] == body["commit"], "different question")
    for term, row in per_query.items():
        hit_paths, miss_paths, not_asked, lines = [], [], [], []
        for p in body["sources"]:
            path = p["path"]
            if term not in p["queries"]:
                not_asked.append(path)
                continue
            hits = [i for i, line in enumerate(docs[path].split(b"\n"), 1) if term.encode() in line]
            (hit_paths if hits else miss_paths).append(path)
            if hits:
                lines.append((path, hits[-3:]))
        require(row["matching_paths"] == hit_paths and row["absent_paths"] == miss_paths
                and row["not_requested_paths"] == not_asked, "incorrect path partition")
        require([(v["path"], v["lines_shown"]) for v in row["references"]] == lines,
                "wrong coordinates")
        require(row["lower_bound"] == len(hit_paths)
                and row["upper_bound"] == len(hit_paths) + len(not_asked), "incorrect interval")
    return per_query


def _native(root, repo, body, *, expected_review=True):
    # Copy only the frozen shape to a *different*, synthetic control-plane
    # authority. A manual receipt is neither this authority nor an envelope.
    from jarvis.document_bundle_fixture import Authorization, POLICY, encoded, oid
    from jarvis.document_service import FixtureMission, read_fixture_receipt
    from jarvis.core import Store
    from jarvis.memory import GitMemory
    from jarvis.supervisor import Supervisor

    cache = root / "cache"
    cache.mkdir()
    database = root / "dossier.sqlite"
    with Store(database, cache, create=True) as db:
        runner = Supervisor(db, [GitMemory(root, repo.name, "JARVIS")])
        admitted = runner.admit_next()
        require(admitted["status"] == "ADMITTED", "synthetic admission refused")
        task = admitted["task_id"]
        envelope_request = encoded(dict(task="D04-v1", objective=body["objective"], manifest=body["sources"]))
        envelope = encoded(dict(project="JARVIS", task_id=task, request_origin="fixture-only",
                                objective_version=1, commit=body["commit"], citation_policy=POLICY,
                                sources=body["sources"], manifest_blob=oid(encoded(body["sources"])),
                                request_digest=digest(envelope_request)))
        auth = Authorization(envelope_request, envelope)

        def resolve(project, task_id):
            require((project, task_id) == ("JARVIS", task), "wrong synthetic subject")
            return auth

        order = FixtureMission(
            project="JARVIS", task_id=task, selected_path="ETAT.md", objective_version=1,
            request_digest=digest(envelope_request), envelope_sha256=digest(envelope),
            resolve=resolve, minimum_contents=body["minimum_contents"], compare_all=True)
        result = runner.cycle(fixture_mission=order)
        events = [row[0] for row in db.db.execute(
            "SELECT kind FROM events WHERE task_id=? ORDER BY seq", (task,))]
        require(events.count("LEASED") == db.status()["tasks"][0]["attempts"] == 1,
                "unexpected synthetic retry")
    if not expected_review:
        require(result["execution"]["status"] == "BLOCK"
                and result["execution"]["reason"] == "DOCUMENT_REVIEW_OR_CONSUMPTION_UNKNOWN"
                and result["document_observation"]["stage"] == "M06"
                and "brief" not in result and "consultation" not in result
                and "D04_FIXTURE_RENDERED" not in events, "a refusal was rendered as accepted")
        return {"status": "BLOCK_WITHOUT_PREVIEW", "reason": result["execution"]["reason"],
                "events": events}
    note = result["document_observation"]
    require(result["execution"]["status"] == "DONE_VERIFIED"
            and note["status"] == "DEV_REVIEWED_PREVIEW_RENDERED"
            and note["path_count"] == note["cited_paths"] == 7
            and note["observations"] == 54 and note["authority_granted"] is False
            and note["live_mission_finish"] == "NOT_EXECUTED" and events == EVENTS,
            "different synthetic consumption")
    require(digest(result["consultation"].encode()) == note["html_sha256"]
            and digest(result["brief_html"].encode()) == note["brief_html_sha256"],
            "render differs from receipt")
    require("Dossier synthétique 3" in result["consultation"]
            and "Dossier synthétique 5" not in result["consultation"], "wrong single-piece view")
    with Store(database, cache) as reopened:
        receipt = read_fixture_receipt(reopened, task, expected_anchor=note["archive_sha256"])
    require(receipt["attempt_id"] == note["attempt_id"] and receipt["resume_allowed"]
            is receipt["authority_granted"] is receipt["replay_allowed"] is False,
            "archive confers privileges")
    return dict(source_commit=body["commit"], events=events, service=note,
                local_check=result["execution"], readback=receipt, brief=result["brief"])


def _pinned_astra():
    from tools import m02_d04_information

    base = Path(__file__).resolve().parents[2] / "research" / "astra-intelligence"
    strategy = (base / "phase2" / "astra2" / "strategy.py").read_bytes()
    information = (base / "prototypes" / "information.py").read_bytes()
    require(digest(strategy) == m02_d04_information.ASTRA_SHA256
            and digest(information) == m02_d04_information.INFORMATION_SHA256,
            "wrong pinned Astra sources")
    return m02_d04_information, strategy, information


def _astra(export, doc, expected_present, pinned):
    astra, strategy, information = pinned
    raw = canonical(export).encode()
    report_pin = digest(raw)
    controls = dict(scope="synthetic_d04", basis=report_pin, running=True,
                    work_budget=2, verification_reserve=1, offers=[
                        dict(id="annexe-utile", path=SFD, literals=[DENY], work=1),
                        dict(id="seuil-deja-atteint", path=PATHS[-1], literals=[ADMIT], work=1),
                        dict(id="offre-trop-chere", path=SFD, literals=[DENY], work=2),
                    ])
    certificate = astra.certify_literal(raw, expected_report_sha256=report_pin, controls=controls,
                                        query=DENY, astra_information=information)
    require(certificate["status"] == "D04_ADAPTIVE_CERTIFICATE_ONLY"
            and certificate["bounds_before"] == [2, 3] and certificate["worst_case_work_units"] == 1
            and certificate["authority_granted"] is False, "wrong conditional certificate")
    choices = certificate["choices"]["possible_reads"]
    require(len(choices) == 1 and choices[0]["equivalent_offers"] == [
        dict(offer_id="annexe-utile", path=SFD)]
        and choices[0]["outcomes"]["MATCH"]["possible_verdicts"] == ["MET"]
        and choices[0]["outcomes"]["ABSENT"]["possible_verdicts"] == ["BELOW"],
        "wrong candidate or counterfactual rule")
    advice = astra.advise(raw, expected_report_sha256=report_pin,
                          controls=controls, astra_source=strategy)
    require(advice["status"] == "D04_ASTRA_FRONTIER_ONLY"
            and [o["offer_id"] for o in advice["options"]] == ["annexe-utile"]
            and advice["execution_authorized"] is False, "unexpected advice options")
    after = astra.observe_supplied(
        raw, expected_report_sha256=report_pin, controls=controls, astra_source=strategy,
        expected_advice_sha256=advice["advice_sha256"], selected_offer="annexe-utile", fixture_bytes=doc)
    literal_lines = sum(DENY.encode() in line for line in doc.split(b"\n"))
    bound = 3 if expected_present else 2
    require(literal_lines == int(expected_present), "oracle drift")
    require(after["status"] == "D04_LOCAL_BUNDLE_OBSERVATION"
            and after["review"] == "NOT_REVIEWED_ADDENDUM" and after["task_finish"] == "NOT_EXECUTED"
            and after["observed_content_inputs"] == 1 and after["authority_granted"] is False
            and after["literal_results"] == [
                dict(query=DENY, literal_lines=literal_lines, previous_min=2, previous_max=3,
                     new_min=bound, new_max=bound, threshold=3,
                     literal_verdict="MET" if expected_present else "BELOW")],
            "conditional check did not match independent count")
    mismatch = astra.observe_supplied(
        raw, expected_report_sha256=report_pin, controls=controls, astra_source=strategy,
        expected_advice_sha256=advice["advice_sha256"], selected_offer="annexe-utile",
        fixture_bytes=b"!" + doc[1:])
    require(mismatch["status"] == "UNKNOWN" and mismatch["reason"] == "SUPPLIED_BYTES_MISMATCH"
            and mismatch["authority_granted"] is False, "advice accepted a different source")
    return {"certificate": certificate["status"], "prior_bounds": [2, 3],
            "one_source": SFD, "new_bounds": [bound, bound], "worst_case_work_units": 1,
            "confirmation": after["literal_results"][0]["literal_verdict"],
            "scope": after["review"], "foreign_bytes": "REFUSED"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cycle", action="store_true", help="run the assembled local M03/M06/M05 fixture")
    parser.add_argument("--astra", action="store_true", help="requires the pinned DEV M02 and Astra sources")
    parser.add_argument("--counterfactual", action="store_true", help="change the exact synthetic annex")
    parser.add_argument("--no-match", action="store_true", help="request no matching term for one synthetic piece")
    args = parser.parse_args()
    if args.astra and (not args.cycle or args.no_match):
        parser.error("--astra requires a positive --cycle")
    if args.cycle and find_spec("jarvis.document_service") is None:
        parser.error("--cycle requires the assembled M03 DEV fixture")
    if args.astra:
        try:
            pinned = _pinned_astra()
        except (ImportError, OSError, ValueError):
            parser.error("--astra requires the pinned M02 and Astra sources")
    with TemporaryDirectory(prefix="m04-dossier-dev-") as tmp:
        root = Path(tmp).resolve()
        repo, docs, body, raw = request(root, mode="no_match" if args.no_match else "targeted",
                                        counterfactual=args.counterfactual)
        p = root / "dossier.json"
        p.write_bytes(raw)
        pin = digest(raw)  # prepared in this controlled fixture, never from a supplied document
        verified = inspect_dossier(raw, expected_plan_sha256=pin, mode="LOCAL_MAIN_ONLY", root=repo)
        findings = evaluate(body, docs, verified)
        require(findings[DENY]["lower_bound"] == 2 and findings[DENY]["upper_bound"] == 3,
                "query gap unexpectedly disappears")
        print("SYNTHÉTIQUE : 7 pièces, taille totale 696062 octets.")
        require(manual(["--repo-root", str(repo), "--dossier", str(p),
                        "--expected-plan-sha256", pin, "--texte"]) == 0, "manual entrypoint refused")
        if args.cycle:
            result = _native(root, repo, body, expected_review=not args.no_match)
            if args.no_match:
                print("DEV :", result["status"], "|", result["reason"])
            else:
                reading = result["brief"]
                require(reading["findings"] == verified["comparison"]["findings"]
                        and reading["review"] == "DEV_TEXT_REVIEWED"
                        and verified["comparison"]["review"] == "NO_INDEPENDENT_REVIEW",
                        "manual and native results differ")
                print("DEV : même périmètre et mêmes références, un bail ; 54 observations, 7 pièces citées.")
                if args.astra:
                    print("Astra :", canonical(_astra(result, docs[SFD], not args.counterfactual, pinned)))
        require(_run_git(repo, "rev-parse", "HEAD") == body["commit"]
                and not _run_git(repo, "status", "--porcelain") and p.read_bytes() == raw,
                "the run changed the selected source")
    require(not root.exists(), "temporary root not cleaned")


if __name__ == "__main__":
    main()
