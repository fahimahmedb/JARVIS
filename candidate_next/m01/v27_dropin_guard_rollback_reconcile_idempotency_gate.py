"""Drop-in guard rollback reconcile idempotency gate (F02/F06)."""
import hashlib, json, time

STATUS_COMMITTED = "COMMITTED"
STATUS_IDEMPOTENT = "IDEMPOTENT"
STATUS_REFUSED = "REFUSED"
STATUS_ROLLED_BACK = "ROLLED_BACK"
REASON_MISSING_EVIDENCE = "MISSING_ROLLBACK_EVIDENCE"
REASON_MISMATCH_EVIDENCE = "MISMATCH_ROLLBACK_EVIDENCE"
REASON_STALE_LEASE = "STALE_GUARD_LEASE"
REASON_DUPLICATE_LEASE = "DUPLICATE_GUARD_LEASE"
REASON_PENDING = "PENDING_TRANSACTION"
LEASE_TTL = 300


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def initial_state() -> dict:
    return {"guard": {"lease": None}, "releases": {}, "journal": None}


def activate_guard(state: dict, lease_id: str, nonce: str, now: float) -> dict:
    lease = state["guard"]["lease"]
    if lease is not None:
        if lease["lease_id"] == lease_id:
            return {"status": STATUS_REFUSED, "reason": REASON_DUPLICATE_LEASE}
        if now - lease["activated_at"] < LEASE_TTL:
            return {"status": STATUS_REFUSED, "reason": REASON_STALE_LEASE}
    state["guard"]["lease"] = {"lease_id": lease_id, "nonce": nonce, "activated_at": now}
    return {"status": "ACTIVE", "lease_id": lease_id}


def compute_evidence_digest(release_id: str, receipt: dict) -> str:
    return _sha256(_canonical({"release_id": release_id, "receipt": receipt}))


def reconcile_release(state: dict, release_id: str, receipt: dict,
                      evidence_digest: str, now: float) -> dict:
    if state["journal"] is not None:
        return {"status": STATUS_REFUSED, "reason": REASON_PENDING}
    if not evidence_digest:
        return {"status": STATUS_REFUSED, "reason": REASON_MISSING_EVIDENCE}
    expected = compute_evidence_digest(release_id, receipt)
    if evidence_digest != expected:
        return {"status": STATUS_REFUSED, "reason": REASON_MISMATCH_EVIDENCE}
    existing = state["releases"].get(release_id)
    if existing is not None:
        if existing["evidence_digest"] == evidence_digest:
            return {"status": STATUS_IDEMPOTENT, "digest": evidence_digest, "changed": False}
        return {"status": STATUS_REFUSED, "reason": REASON_MISMATCH_EVIDENCE}
    lease = state["guard"]["lease"]
    if lease is None or now - lease["activated_at"] >= LEASE_TTL:
        return {"status": STATUS_REFUSED, "reason": REASON_STALE_LEASE}
    state["journal"] = {"release_id": release_id, "evidence_digest": evidence_digest}
    state["releases"][release_id] = {"evidence_digest": evidence_digest, "receipt": receipt}
    state["journal"] = None
    return {"status": STATUS_COMMITTED, "digest": evidence_digest, "changed": True}


def rollback_release(state: dict, release_id: str, evidence_digest: str) -> dict:
    entry = state["releases"].get(release_id)
    if entry is None:
        return {"status": STATUS_REFUSED, "reason": REASON_MISSING_EVIDENCE}
    if entry["evidence_digest"] != evidence_digest:
        return {"status": STATUS_REFUSED, "reason": REASON_MISMATCH_EVIDENCE}
    del state["releases"][release_id]
    return {"status": STATUS_ROLLED_BACK, "digest": evidence_digest}
