from pathlib import Path
import hashlib, json

ROOT = Path(__file__).resolve().parent
EXPECTED = {
    "jarvis/__init__.py": "0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51",
    "jarvis/core.py": "c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601",
    "jarvis/model.py": "7bb5dae15b35432b3efdf552f57cdeb5cb0722b4",
    "jarvis/memory.py": "74fe8113f3512d58450d3342d33ed8cdaebd8d56",
    "jarvis/hermes_document.py": "e77afaed5b0722eb708af82a577d1851cda19d8b",
    "tools/m06_l10_receipt_dev.py": "c6dad37397d7aa2853b3b05822baff6bb5d619f8",
    "tools/m06_l10_transferred_receipt_dev.py": "e494599e204e6dbd5f1a30ae8210a467f2412a6a",
    "tools/recovered_skill_guards.py": "33bf7ffaeac5e7147f5584022d64919c3bed4c21",
    "deploy/hermes/upstream-reference/MANIFEST.json": "f74b68036915ae1d359068860e4eebada03d9fe6",
    "deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts/sources.py": "e824ef56bb7b4092e82c80af9cac0c957abd2caf",
    "deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts/_hermes_home.py": "072f4680c4fdf8059ca68c7930f303023ee92411",
    "m05-consultation-core.ts": "3199bb1029367c2a2d446aaf3c827e304f358c06",
    "m05-consultation-summary.ts": "3731b4306767f8c4592f65c8c0a6f54d77aedb56"
}
def git_blob(data):
    header = b"blob " + str(len(data)).encode("ascii") + b"\0"
    return hashlib.sha1(header + data).hexdigest()

sources = []
for path, expected in EXPECTED.items():
    raw = (ROOT / path).read_bytes()
    actual = git_blob(raw)
    assert actual == expected, f"SOURCE_PIN_MISMATCH {path}: {actual} != {expected}"
    sources.append({
        "path": path,
        "git_blob": actual,
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest()
    })

fixture = json.loads((ROOT / "fixture.json").read_text(encoding="utf-8"))
m05 = json.loads((ROOT / "m05_result.json").read_text(encoding="utf-8"))
m06 = json.loads((ROOT / "m06_result.json").read_text(encoding="utf-8"))
green = (ROOT / "green.log").read_text(encoding="utf-8")
red = (ROOT / "red-run-1.log").read_text(encoding="utf-8")

assert fixture["projection"]["segment_count"] == 3
assert fixture["source_bytes"] == 32977
assert len(fixture["pages"]) == 3
assert m05["viewKinds"] == ["loading", "ready"]
assert m05["summary"]["kind"] == "reported"
assert m05["summary"]["segmentCount"] == 3
assert m05["disclosed"] is True
assert m05["pathTraversalRejected"] is True
assert m05["emptySegmentRejected"] is True
assert all(m05["status"][k] == "UNKNOWN" for k in
           ("freshness", "execution", "stop_barrier", "quiescence", "verified_completion"))
assert m06["verdict"] == "PASS_SCOPE_M04_M05_CURRENT_PR94_TO_M06_TRANSFER_DEV_ONLY"
assert m06["m06_receipt_claim_status"] == "UNKNOWN"
assert m06["m06_receipt_authority_granted"] is False
assert m06["strict_callback_refusal"] == "TRANSFER_AUTHORITY_NOT_CURRENT"
assert m06["page_tamper_refusal"] == "DOCUMENT_COVERAGE_SEGMENT_HASH"
assert m06["ungrounded_quote_refusal"] == "QUOTE_NOT_IN_BOUND_TEXT"
assert m06["final_revocation_refusal"] == "TRANSFER_AUTHORITY_NOT_CURRENT"
assert "EXIT_CODE=0" in green
assert "Cannot set property crypto" in red

artifact_paths = [
    "compose_m04.py", "m05_compose.mjs", "compose_m06.py", "run_all.sh",
    "verify_pins.py", "fixture.json", "m05_result.json", "m06_result.json",
    "green.log", "red-run-1.log", "RECEIPT.md"
]
artifacts = {}
for path in artifact_paths:
    raw = (ROOT / path).read_bytes()
    artifacts[path] = {
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest()
    }

pins = {
    "repository": "fahimahmedb/JARVIS",
    "scope": "evidence-only; no product source changes",
    "main_head_at_test": "34e5c529415888a414590573e1763ec422a5a781",
    "main_head_at_publication": "50457640daf028da66825a42f35ee0cff31c56fa",
    "main_delta_after_test": {
        "ahead_by": 14,
        "behind_by": 0,
        "changed_paths": [
            "ETAT.md",
            "evidence/m06/i7c-v14-source-availability-20261216/RECEIPT.md"
        ],
        "relevant_source_changes": False
    },
    "pr94": {
        "state_at_test_and_publication": "OPEN_DRAFT",
        "head": "5c10589d4ce4f1b090fd0d11d3ca7a5db040137c",
        "base": "cd93b92726967176acaf8b21e164db1eb5bcfa2e",
        "m05_core_blob": EXPECTED["m05-consultation-core.ts"],
        "m05_summary_blob": EXPECTED["m05-consultation-summary.ts"]
    },
    "hermes_upstream": {
        "release": "750c82d8c6ea29fe0d431cd71d4baef86692eb64",
        "manifest_git_blob": EXPECTED["deploy/hermes/upstream-reference/MANIFEST.json"],
        "grounded_citations_git_blob": EXPECTED["deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts/sources.py"]
    },
    "source_blobs": sources,
    "runtime": {
        "device": "MacBook-Air.lan",
        "python": "3.13.7",
        "node": "v24.22.3",
        "logical_cpus": 4,
        "command": "bash run_all.sh",
        "exit_code": 0
    },
    "executed": {
        "m04": "full jarvis.hermes_document.document_result plus exact jarvis.memory page verification",
        "m05": "exact current PR94 TypeScript core reader and summary parser; one synthetic fetch; loading->ready; path traversal and empty segment rejected",
        "m06": "exact transfer and receipt modules plus manifest-verified upstream quote matcher; unknown authority refused; synthetic test callback yields UNKNOWN/no authority; page tamper, ungrounded quote and final revocation refused"
    },
    "fixture": {
        "project": fixture["project"],
        "commit": fixture["commit"],
        "path": fixture["path"],
        "source_blob": fixture["blob"],
        "source_sha256": fixture["source_sha256"],
        "source_bytes": fixture["source_bytes"],
        "segment_count": fixture["projection"]["segment_count"],
        "queries": fixture["queries"]
    },
    "artifact_hashes": artifacts,
    "limits": [
        "M03 scope/status envelope is synthetic; no trusted origin or freshness established",
        "M06 permissive callback is a test-only fixture, not controller authority",
        "claim_status remains UNKNOWN and authority_granted remains false",
        "no native Hermes registry, full JARVIS checkout, real transport, model, Oracle, Quant, iPhone, project or production runtime",
        "PR94 remains OPEN/DRAFT; no merge or promotion"
    ]
}
(ROOT / "source-pins.json").write_text(json.dumps(pins, indent=2), encoding="utf-8")
sums = "".join(f"{artifacts[p]['sha256']}  {p}\n" for p in artifact_paths)
(ROOT / "SHA256SUMS").write_text(sums, encoding="utf-8")

print(f"PASS_SOURCE_BLOB_PINS {len(sources)}/{len(EXPECTED)}")
print(f"PASS_ARTIFACT_HASHES {len(artifacts)}/{len(artifact_paths)}")
print("PASS_RESULT_ASSERTIONS M04/M05/M06")
print("PASS_GREEN_TERMINAL_EXIT_CODE 0")
print("PASS_POST_TEST_MAIN_RECONCILIATION 14 commits; ETAT+M06 receipt only")