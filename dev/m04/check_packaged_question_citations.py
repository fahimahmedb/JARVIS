"""M04: recover two exact documentary references from the agreed 7290 fixture.

The fixture bytes are reconstructed in memory and hashed against M01's
package manifest. No Git object, worker, receipt, request or tool is created
or run. The alias list is calibration material, never a read grant.
"""
import argparse
import ast
from hashlib import sha1, sha256
import json
from pathlib import Path
from unittest.mock import patch

from dev.m04 import bound_tool_advice as cards
from dev.m04 import bound_tool_advice_fixture as fixture


ROOT = Path(__file__).resolve().parents[2]
RECEIPT = "7290a1884c556882865cbb1d5c8a4eacffe425066d3fa6ce31b1be5282beb58a"
FRAME = "596b00f43661d3cb219686e202c66e2130b68de6d256112d7a48bb5883423685"
PACKAGE = "5302e16a98af4c602210f062c629aee4ada72f1dade83cf9e1e2fca8bc88a3e9"
SOURCES = {
    "service-pins.json": "dfb1ce87a23860a5ddd71d22e222daa2c99503db",
    "service_fixture.py": "a782c798a85264aa182a65915407b8840c13d55c",
    "m03-trial.json": "f7bd4eb7ce72d189741773c71dacea0ff56f9fa5",
    "m06-loopback.json": "d4de85cb9e47be7a8ff7c7f65e3482725d20294c",
}
SOURCE_MODULES = (
    "dev/m04/bound_tool_advice.py", "dev/m04/bound_tool_advice_fixture.py",
    "dev/m04/run_dossier.py", "dev/m04/owner_scenario.py", "dev/m04/l06_representative_fixture.py",
    "dev/m04/evidence_synthesis.py", "dev/m04/document_brief.py", "dev/m04/l06_review_answer.py",
    "jarvis/core.py", "jarvis/model.py", "jarvis/authorized_document_reader.py",
)


def must(ok, why):
    if not ok:
        raise ValueError(why)


def blob(raw):
    return sha1(b"blob " + str(len(raw)).encode() + b"\x00" + raw).hexdigest()


def read_pinned(path, pin, maximum=32768):
    with path.open("rb") as file:
        value = file.read(maximum + 1)
    must(len(value) <= maximum and blob(value) == pin, "unexpected blob: " + path.name)
    return value


def package_fixture_manifest(raw):
    nodes = ast.parse(raw).body
    assignments = [n for n in nodes if isinstance(n, ast.Assign)
                   and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)
                   and n.targets[0].id == "FIXTURE"]
    must(len(assignments) == 1 and isinstance(assignments[0].value, ast.Call), "fixture marker absent")
    call = assignments[0].value
    must(ast.unparse(call.func) == "json.loads" and len(call.args) == 1, "unexpected marker")
    return json.loads(ast.literal_eval(call.args[0]))


def assess(directory):
    items = {name: read_pinned(directory / name, pin) for name, pin in SOURCES.items()}
    maintainer = json.loads(items["m03-trial.json"])
    independent = json.loads(items["m06-loopback.json"])
    m06_wake = independent["verified_wake_receipt"]
    must(maintainer["verified_signed_exact_receipt"] == m06_wake["verified_signed_exact_receipt"] == RECEIPT
         and maintainer["archive_sha256"] == m06_wake["archive_sha256"] == PACKAGE
         and maintainer["delivery"]["frame_sha256"] == independent["result_sha256"] == FRAME
         and maintainer["attempts"] == maintainer["leases"] == m06_wake["attempts"] == m06_wake["leases"] == 1,
         "scope of the earlier evidence differs")
    must(maintainer["delivery"]["matching_evidence"] == independent["matching_citation"] == "E04:1 TEST/FAIL",
         "decisive citation mismatch")
    pins = json.loads(items["service-pins.json"])
    for path in SOURCE_MODULES:
        read_pinned(ROOT / path, pins["files"][path], maximum=65536)
    expected = package_fixture_manifest(items["service_fixture.py"])
    captured = {}

    def in_memory(root, raw):
        must(root is None and not captured, "second materialization")
        captured.update(raw)
        rows = [dict(path=p, blob_oid=blob(v), sha256=sha256(v).hexdigest()) for p, v in raw.items()]
        return None, None, rows

    with patch.object(fixture, "_prepare", in_memory):
        repo, request, sizes = fixture.make(None, mode="contradiction")
    must(repo is request["commit"] is None and len(captured) == 7 and sum(sizes) == 696062,
         "unexpected fixture shape")
    must(all(request[k] == v for k, v in expected.items()), "regenerated fixture differs from the package stock")
    must(sum(len(x["terms"]) for x in request["files"]) == 19, "search count differs in the package stock")
    observations = [x for path, body in captured.items() for x in cards.records(path, body)]
    projection = cards._projection(observations)
    git_source, = (r for r in projection["outils"] if r["outil"] == "git.source")
    citations = git_source["test"]["sources"]
    must(git_source["test"]["etat"] == "RESULTATS_CONTRADICTOIRES" and
         git_source["test"]["preuves_distinctes"] == 2 and git_source["usage"]["etat"] == "NON_ETABLI",
         "archive outcome changed")
    metadata = [r for r, ref in observations if ref in citations and r["tool"] == "git.source"]
    rows = [{"ref": ref, "tool": r["tool"], "stage": r["stage"], "outcome": r["value"]}
            for ref in citations for r, match in observations if ref == match]
    must(len(rows) == len(metadata) == 2 and len({r["execution"] for r in metadata}) == 2
         and all(r["tool"] == "git.source" and r["stage"] == "TEST" for r in rows),
         "archive references unidentified or misattributed")
    must({(r["ref"]["source"], r["ref"]["ligne"], r["outcome"]) for r in rows} ==
         {("E03", 2, "PASS"), ("E04", 1, "FAIL")}, "wrong package calibration coordinates")
    return {
        "scope": "EXISTING_MARKER_STOCK_DEV_ONLY",
        "package_sha256": PACKAGE, "prior_receipt_sha256": RECEIPT, "prior_frame_sha256": FRAME,
        "matched_documents": len(captured), "full_byte_count": sum(sizes), "queries": 19,
        "matched_source_hashes_git_and_sha256": True,
        "git_source": {"current_usage": "NON_ETABLI", "archived_state": "RESULTATS_CONTRADICTOIRES",
                       "cites_in_existing_projection_order": rows,
                       "separate_declared_synthetic_observation_identities": True},
        "reference_already_resolved_in_prior_packaged_run": "E04:1 TEST/FAIL",
        "new_queue_or_worker": False, "new_signed_result": False, "git_written": False,
        "real_execution_or_document": False, "iphone_or_oracle_replayed": False,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("pinned_inputs", type=Path)
    options = cli.parse_args()
    print(json.dumps(assess(options.pinned_inputs), ensure_ascii=False, sort_keys=True))
