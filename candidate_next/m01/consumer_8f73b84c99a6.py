"""Isolated pure fixture consumer adapter for the verified local fixture
receipt of B29-M01-ROLLBACK-CANDIDATE (M01, PRODUCT:F23 consumer side,
DEV_CANDIDATE_ONLY).

This adapter consumes -- reads and verifies, nothing more -- the already
verified local fixture receipt recorded by the controller for the task
B29-M01-ROLLBACK-CANDIDATE:

* preserves the original evidence digests verbatim (B29-RECEIPT.json
  receipt_sha256, archive/log digests, archive library id, test_count)
  together with the exact sha256 of the consumed receipt fixture itself;
* preserves the project/right scope (role M01, base sha, source refs
  PRODUCT:F23/F24/F26 and INT:INT03, source map rows F23/F24/F26, states,
  zero grant, scope note);
* keeps the receipt's explicit unknowns explicit (authoritative live binding,
  namespace verification, product qualification, owned paths, upstream
  consumer ack) instead of upgrading or silently dropping them;
* readback is idempotent: repeated consumptions return byte-identical views
  and never mutate the source.

Prohibited by the consumed negative evidence and structurally absent here:
replay/rerun of the previous task (do_not_replay_local), shared runtime
changes (no jarvis import), external actions (no file, network or process
I/O at all) and any product/native qualification claim. The adapter is a
pure in-memory fixture consumer; consuming it is not a product, native or
cross-platform qualification of anything.
"""

from __future__ import annotations

import hashlib
import json

__all__ = [
    "CANONICAL_TASK_ID",
    "CANONICAL_RECEIPT_FIXTURE_SHA256",
    "CANONICAL_NEGATIVE_FIXTURE_SHA256",
    "REASON_SCOPE_MISMATCH",
    "REASON_MISSING_SOURCE",
    "REASON_REVOKED_SOURCE",
    "REASON_STALE_SOURCE",
    "REASON_DUPLICATE_RECEIPT",
    "Refusal",
    "ReceiptSource",
    "consume",
    "readback",
    "verify_embedded_fixtures",
]

# ---------------------------------------------------------------- reasons --

REASON_SCOPE_MISMATCH = "SCOPE_MISMATCH"
REASON_MISSING_SOURCE = "MISSING_SOURCE"
REASON_REVOKED_SOURCE = "REVOKED_SOURCE"
REASON_STALE_SOURCE = "STALE_SOURCE"
REASON_DUPLICATE_RECEIPT = "DUPLICATE_RECEIPT"


# ---------------------------------------------------- canonical identity ----

CANONICAL_TASK_ID = "B29-M01-ROLLBACK-CANDIDATE"
CANONICAL_BASE_SHA = "f133dc777404acd6ca827fddc4e7d1a28b7bf9ef"
ADAPTER_PATH = "candidate_next/m01/consumer_8f73b84c99a6.py"
RECEIPT_FIXTURE_SOURCE = "controller/evidence/t174267018555078-m01-ba-8064e407a9b0/receipt.json"
NEGATIVE_FIXTURE_SOURCE = "controller/evidence/t174267018555078-m01-ba-8064e407a9b0/negative.json"

# Original evidence of the already verified local task, preserved verbatim.
CANONICAL_PROOF = {
    "archive_library_id": "libfile_26debbba78b0819182c93ac32febee75",
    "archive_sha256": "fd9c56c070cd7ecb5493fb1d0da25d36a9bd75b279009a98fc22cefcea3f0b46",
    "log_sha256": "78cf8bc9166e0a907418a15f48d43afff27740e2a0f65b65e0a0786a2c53bdbc",
    "receipt": "B29-RECEIPT.json",
    "receipt_sha256": "6a03b8c3e33736bb6c28bd85d9ce4a6f9df79fa0ef44b18564cb1433323d5134",
    "test_count": 10,
}
CANONICAL_ROLE = "M01"
CANONICAL_STATE = "DONE_LOCAL"
CANONICAL_SCOPE_STATE = "DONE_LOCAL_NOT_LIVE_NOT_QUALIFIED"
CANONICAL_SCOPE_NOTE = "local input readiness, not product qualification"
CANONICAL_UPSTREAM_ACK = "PENDING"
CANONICAL_SOURCE_REFS = ("PRODUCT:F23", "PRODUCT:F24", "PRODUCT:F26", "INT:INT03")
CANONICAL_SOURCE_MAP_ROWS = ("F23", "F24", "F26")

# Exact fixture texts as verified by the controller, byte-pinned by the
# digests below (sha256 over the UTF-8 text). Pure ASCII escapes keep the
# negative fixture byte-exact regardless of file encoding.
RECEIPT_FIXTURE_JSON = '{"deps":{"B29-M01-ROLLBACK-CANDIDATE":{"authoritative_live_binding":false,"base_sha":"f133dc777404acd6ca827fddc4e7d1a28b7bf9ef","consumer_ack":"PENDING","do_not_replay_local":true,"grant_usd":0,"namespace_verified":false,"owned_paths":[],"product_qualified":false,"proofs":[{"archive_library_id":"libfile_26debbba78b0819182c93ac32febee75","archive_sha256":"fd9c56c070cd7ecb5493fb1d0da25d36a9bd75b279009a98fc22cefcea3f0b46","log_sha256":"78cf8bc9166e0a907418a15f48d43afff27740e2a0f65b65e0a0786a2c53bdbc","receipt":"B29-RECEIPT.json","receipt_sha256":"6a03b8c3e33736bb6c28bd85d9ce4a6f9df79fa0ef44b18564cb1433323d5134","test_count":10}],"role":"M01","scope_state":"DONE_LOCAL_NOT_LIVE_NOT_QUALIFIED","source_map_rows":["F23","F24","F26"],"source_refs":["PRODUCT:F23","PRODUCT:F24","PRODUCT:F26","INT:INT03"],"state":"DONE_LOCAL","task_id":"B29-M01-ROLLBACK-CANDIDATE"}},"scope":"local input readiness, not product qualification"}'

NEGATIVE_FIXTURE_JSON = '{"acceptance":["Exact canonical PRODUCT:F23: R\u00e9els refus adverses droits crois\u00e9s, egress metadata/roots, injections/symlink, confidentialit\u00e9 et r\u00e9vocation; preuve OS ind\u00e9pendante si d\u00e9ploy\u00e9.","Pending consumer gap, as documented by BA: No product/runtime Q. Consume exact artifacts and cross-platform evidence with current permissions.","Role M01 must consume the already verified local fixture receipt for B29-M01-ROLLBACK-CANDIDATE; preserve original evidence digest, project/right scope, explicit unknown and idempotent readback. Implement an isolated pure fixture adapter for this consumer; do not rerun the previous task, change shared runtime, perform external actions, or claim product/native qualification. Include nominal, missing/revoked/stale source and duplicate receipt tests."],"prohibited":["production","native qualification without native test","paid beyond watchdog","legacy replay"],"scope":"DEV_CANDIDATE_ONLY"}'

CANONICAL_RECEIPT_FIXTURE_SHA256 = "e9700eb528a87512a25c8f8a56fec25b63100ec874150474769675051f05d422"
CANONICAL_NEGATIVE_FIXTURE_SHA256 = "a7f818e24909ee7dc2dbc60c9826898d03577323eb339265ea03ab52919c1d5e"


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def verify_embedded_fixtures() -> dict:
    """Self-check that the embedded fixture texts are still the exact
    controller-verified artifacts, byte for byte."""
    receipt_digest = sha256_text(RECEIPT_FIXTURE_JSON)
    negative_digest = sha256_text(NEGATIVE_FIXTURE_JSON)
    return {
        "receipt_fixture": {
            "computed": receipt_digest,
            "expected": CANONICAL_RECEIPT_FIXTURE_SHA256,
            "verified": receipt_digest == CANONICAL_RECEIPT_FIXTURE_SHA256,
        },
        "negative_fixture": {
            "computed": negative_digest,
            "expected": CANONICAL_NEGATIVE_FIXTURE_SHA256,
            "verified": negative_digest == CANONICAL_NEGATIVE_FIXTURE_SHA256,
        },
    }


# ---------------------------------------------------------------- refusal --

class Refusal(RuntimeError):
    """Deterministic refusal of the consumer adapter; no fallback path."""

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


# ---------------------------------------------------------- fixture source --

class ReceiptSource:
    """Pure in-memory source of controller receipt fixtures.

    Isolated by design: no file, network or process I/O. Entries are raw
    fixture payload texts keyed by task identity, mirroring the controller's
    one-receipt-per-task bijection. A revocation registry models a source
    whose receipt has been withdrawn.
    """

    def __init__(self, entries: dict | None = None, revoked: tuple | None = None) -> None:
        self._entries = {task_id: list(texts) for task_id, texts in (entries or {}).items()}
        self._revoked = set(revoked or ())

    @classmethod
    def canonical(cls) -> "ReceiptSource":
        """Source holding exactly the verified local fixture receipt."""
        return cls({CANONICAL_TASK_ID: [RECEIPT_FIXTURE_JSON]})

    @classmethod
    def empty(cls) -> "ReceiptSource":
        return cls()

    def with_revoked(self, task_id: str = CANONICAL_TASK_ID) -> "ReceiptSource":
        clone = ReceiptSource(self._entries, tuple(self._revoked | {task_id}))
        return clone

    def with_extra_payload(self, text: str, task_id: str = CANONICAL_TASK_ID) -> "ReceiptSource":
        merged = {**self._entries, task_id: self._entries.get(task_id, []) + [text]}
        return ReceiptSource(merged, tuple(self._revoked))

    def payloads(self, task_id: str) -> tuple:
        return tuple(self._entries.get(task_id, ()))

    def is_revoked(self, task_id: str) -> bool:
        return task_id in self._revoked

    def snapshot(self) -> tuple:
        """Comparable state used to prove that consume() never mutates the source."""
        return (json.dumps(self._entries, sort_keys=True), tuple(sorted(self._revoked)))


# ------------------------------------------------------------- verification --

def _verify_scope(payload: object) -> None:
    """Field-by-field check of the project/right scope and explicit unknowns.

    The fixture digest already pins the exact verified bytes; this documents
    and enforces what the consumer must preserve and keeps the module's
    pinned expectations consistent with the embedded fixture.
    """
    if not isinstance(payload, dict):
        raise Refusal(REASON_SCOPE_MISMATCH, "fixture payload is not an object")
    deps = payload.get("deps")
    if not isinstance(deps, dict) or not isinstance(deps.get(CANONICAL_TASK_ID), dict):
        raise Refusal(REASON_SCOPE_MISMATCH, f"missing deps entry for {CANONICAL_TASK_ID}")
    dep = deps[CANONICAL_TASK_ID]
    expected = {
        "base_sha": CANONICAL_BASE_SHA,
        "grant_usd": 0,
        "role": CANONICAL_ROLE,
        "scope_state": CANONICAL_SCOPE_STATE,
        "source_map_rows": list(CANONICAL_SOURCE_MAP_ROWS),
        "source_refs": list(CANONICAL_SOURCE_REFS),
        "state": CANONICAL_STATE,
        "task_id": CANONICAL_TASK_ID,
        "consumer_ack": CANONICAL_UPSTREAM_ACK,
        "owned_paths": [],
    }
    for field, want in expected.items():
        if dep.get(field) != want:
            raise Refusal(REASON_SCOPE_MISMATCH, f"deps.{field}: expected {want!r}, got {dep.get(field)!r}")
    for flag in ("authoritative_live_binding", "namespace_verified", "product_qualified"):
        if dep.get(flag) is not False:
            raise Refusal(REASON_SCOPE_MISMATCH, f"deps.{flag}: explicit unknown must stay false, got {dep.get(flag)!r}")
    if dep.get("do_not_replay_local") is not True:
        raise Refusal(REASON_SCOPE_MISMATCH, "deps.do_not_replay_local must stay true")
    if dep.get("proofs") != [dict(CANONICAL_PROOF)]:
        raise Refusal(REASON_SCOPE_MISMATCH, "deps.proofs: expected exactly the canonical proof with the original evidence digests")
    if payload.get("scope") != CANONICAL_SCOPE_NOTE:
        raise Refusal(REASON_SCOPE_MISMATCH, f"scope note: expected {CANONICAL_SCOPE_NOTE!r}, got {payload.get('scope')!r}")


def _load_admission() -> dict:
    """Consume the negative/admission evidence governing this DEV candidate."""
    digest = sha256_text(NEGATIVE_FIXTURE_JSON)
    if digest != CANONICAL_NEGATIVE_FIXTURE_SHA256:
        raise Refusal(REASON_STALE_SOURCE, f"admission negative evidence drift: expected {CANONICAL_NEGATIVE_FIXTURE_SHA256}, got {digest}")
    payload = json.loads(NEGATIVE_FIXTURE_JSON)
    return {
        "scope": payload["scope"],
        "prohibited": list(payload["prohibited"]),
        "acceptance": list(payload["acceptance"]),
        "negative_fixture_sha256": digest,
    }


# -------------------------------------------------------------- consumption --

def consume(source: ReceiptSource, task_id: str = CANONICAL_TASK_ID) -> dict:
    """Consume (read and verify) the fixture receipt of ``task_id``.

    Pure readback of the already verified artifact: the previous task is not
    rerun, the shared runtime is not touched, no external action is performed
    and nothing is claimed qualified. Raises :class:`Refusal` for a missing,
    revoked, stale or duplicated source.
    """
    if task_id != CANONICAL_TASK_ID:
        raise Refusal(REASON_SCOPE_MISMATCH, f"adapter is scoped to {CANONICAL_TASK_ID} only, refusing {task_id!r}")
    texts = source.payloads(task_id)
    if not texts:
        raise Refusal(REASON_MISSING_SOURCE, f"no fixture receipt registered for {task_id}")
    if len(texts) > 1:
        raise Refusal(REASON_DUPLICATE_RECEIPT, f"{len(texts)} fixture receipts registered for {task_id}; exactly one receipt identity is admissible")
    if source.is_revoked(task_id):
        raise Refusal(REASON_REVOKED_SOURCE, f"fixture receipt for {task_id} revoked by the source")
    text = texts[0]
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise Refusal(REASON_STALE_SOURCE, f"fixture receipt for {task_id} is not the verified artifact (malformed: {exc.msg})") from exc
    if isinstance(payload, dict) and payload.get("revoked") is True:
        raise Refusal(REASON_REVOKED_SOURCE, f"fixture receipt for {task_id} carries an explicit revocation marker")
    fixture_digest = sha256_text(text)
    if fixture_digest != CANONICAL_RECEIPT_FIXTURE_SHA256:
        raise Refusal(REASON_STALE_SOURCE, f"fixture receipt digest drift for {task_id}: expected {CANONICAL_RECEIPT_FIXTURE_SHA256}, got {fixture_digest}")
    _verify_scope(payload)
    admission = _load_admission()
    dep = payload["deps"][task_id]
    proof = dep["proofs"][0]
    return {
        "adapter": ADAPTER_PATH,
        "consumer_role": CANONICAL_ROLE,
        "task_id": task_id,
        "status": "CONSUMED_LOCAL",
        "scope": {
            "base_sha": dep["base_sha"],
            "grant_usd": dep["grant_usd"],
            "role": dep["role"],
            "scope_note": payload["scope"],
            "scope_state": dep["scope_state"],
            "source_map_rows": list(dep["source_map_rows"]),
            "source_refs": list(dep["source_refs"]),
            "state": dep["state"],
        },
        "evidence": {
            "fixture_source": RECEIPT_FIXTURE_SOURCE,
            "fixture_sha256": fixture_digest,
            "archive_library_id": proof["archive_library_id"],
            "archive_sha256": proof["archive_sha256"],
            "log_sha256": proof["log_sha256"],
            "receipt": proof["receipt"],
            "receipt_sha256": proof["receipt_sha256"],
            "test_count": proof["test_count"],
        },
        "explicit_unknown": {
            "authoritative_live_binding": "UNKNOWN",
            "consumer_ack_upstream": dep["consumer_ack"],
            "cross_platform_evidence": "UNKNOWN",
            "namespace_verified": "UNKNOWN",
            "owned_paths": "UNKNOWN",
            "product_qualified": "UNKNOWN",
        },
        "guards": {
            "external_actions": "NONE_PERFORMED",
            "native_or_product_qualification_claim": "NONE",
            "replay_of_previous_task": "NOT_PERFORMED",
            "shared_runtime_changes": "NONE",
        },
        "admission": admission,
        "consumer_ack": {
            "consumer": CANONICAL_ROLE,
            "idempotent_readback": True,
            "state": "CONSUMED_LOCAL",
            "upstream_state": dep["consumer_ack"],
        },
        "raw": payload,
    }


def readback(view: dict) -> str:
    """Canonical idempotent readback of a consumed view (byte-stable)."""
    return json.dumps(view, sort_keys=True, ensure_ascii=False, allow_nan=False)
