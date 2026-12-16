from pathlib import Path
import sys, json, hashlib
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from jarvis.core import Refusal
from jarvis.memory import DocumentGrant, verify_document_pages
from tools.m06_l10_transferred_receipt_dev import inspect_transferred_receipt

fixture = json.loads((ROOT / "fixture.json").read_text(encoding="utf-8"))
m05 = json.loads((ROOT / "m05_result.json").read_text(encoding="utf-8"))

assert m05["summary"]["kind"] == "reported"
assert m05["disclosed"] is True
assert m05["scope"][1] == fixture["project"]
assert m05["status"]["stop_barrier"] == "UNKNOWN"
assert m05["status"]["quiescence"] == "UNKNOWN"
assert m05["status"]["execution"] == "UNKNOWN"
assert m05["status"]["verified_completion"] == "UNKNOWN"

grant = DocumentGrant(
    fixture["project"],
    fixture["commit"],
    ((fixture["path"], fixture["blob"]),),
)
pages = fixture["pages"]
quote = m05["quote"]
verified = verify_document_pages(grant, fixture["path"], pages)
assert verified.size == fixture["source_bytes"]
assert verified.sha256 == fixture["source_sha256"]

def expect_error(label, fn, expected):
    try:
        fn()
    except Exception as exc:
        actual = str(exc)
        assert actual == expected, f"{label}: expected {expected}, got {type(exc).__name__}: {actual}"
        print(f"PASS_{label} reason={actual}")
        return actual
    raise AssertionError(f"{label}: expected refusal {expected}")

def conservative_current(requested_grant, requested_path):
    return (
        requested_grant.project == m05["scope"][1]
        and requested_path == fixture["path"]
        and all(m05["status"][key] != "UNKNOWN" for key in
                ("stop_barrier", "quiescence", "execution", "verified_completion"))
    )

strict_reason = expect_error(
    "M06_UNKNOWN_SCOPE_AND_SAFETY_REFUSED",
    lambda: inspect_transferred_receipt(
        grant, fixture["path"], quote, pages, conservative_current
    ),
    "TRANSFER_AUTHORITY_NOT_CURRENT",
)

# Deliberately permissive fixture callback: exercises the existing transfer
# verifier only. It is not a trusted controller or an admission proof.
def synthetic_test_only_current(requested_grant, requested_path):
    return requested_grant.project == m05["scope"][1] and requested_path == fixture["path"]

receipt = inspect_transferred_receipt(
    grant, fixture["path"], quote, pages, synthetic_test_only_current
)
assert receipt["controller_coverage"] == "COMPLETE_VERIFIED"
assert receipt["claim_status"] == "UNKNOWN"
assert receipt["authority_granted"] is False
assert receipt["quote"] == quote
assert receipt["project"] == fixture["project"]
print("PASS_M05_TO_M06_EXACT_TRANSFER_WITH_SYNTHETIC_CALLBACK claim=UNKNOWN authority=false")

bad_pages = [dict(page) for page in pages]
bad_pages[0]["segment_sha256"] = "0" * 64
expect_error(
    "M06_PAGE_HASH_TAMPER_REFUSED",
    lambda: inspect_transferred_receipt(
        grant, fixture["path"], quote, bad_pages, synthetic_test_only_current
    ),
    "DOCUMENT_COVERAGE_SEGMENT_HASH",
)

expect_error(
    "M06_UNGROUNDED_QUOTE_REFUSED",
    lambda: inspect_transferred_receipt(
        grant, fixture["path"], quote + " NOT_PRESENT", pages, synthetic_test_only_current
    ),
    "QUOTE_NOT_IN_BOUND_TEXT",
)

calls = 0
def revoke_on_final_gate(requested_grant, requested_path):
    global calls
    calls += 1
    return calls < 4

expect_error(
    "M06_FINAL_REVOCATION_WITHHOLDS_RECEIPT",
    lambda: inspect_transferred_receipt(
        grant, fixture["path"], quote, pages, revoke_on_final_gate
    ),
    "TRANSFER_AUTHORITY_NOT_CURRENT",
)
assert calls == 4, calls

result = {
    "verdict": "PASS_SCOPE_M04_M05_CURRENT_PR94_TO_M06_TRANSFER_DEV_ONLY",
    "m05_summary_kind": m05["summary"]["kind"],
    "m05_search_count": len(m05["summary"]["searches"]),
    "m05_path_traversal_rejected": m05["pathTraversalRejected"],
    "m05_empty_segment_rejected": m05["emptySegmentRejected"],
    "m06_receipt_claim_status": receipt["claim_status"],
    "m06_receipt_authority_granted": receipt["authority_granted"],
    "m06_controller_coverage": receipt["controller_coverage"],
    "strict_callback_refusal": strict_reason,
    "page_tamper_refusal": "DOCUMENT_COVERAGE_SEGMENT_HASH",
    "ungrounded_quote_refusal": "QUOTE_NOT_IN_BOUND_TEXT",
    "final_revocation_refusal": "TRANSFER_AUTHORITY_NOT_CURRENT",
    "final_gate_callback_calls": calls,
    "scope": "synthetic DEV only; no trusted M03 origin or authority"
}
(ROOT / "m06_result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
print("PASS_SCOPE_M04_M05_CURRENT_PR94_TO_M06_TRANSFER_DEV_ONLY")