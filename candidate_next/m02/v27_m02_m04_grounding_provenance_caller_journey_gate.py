"""M02 to M04 grounding provenance caller journey gate."""
import hashlib


def compute_digest(path, sha256, source_ref):
    """Compute a provenance digest bound to a cited revision."""
    raw = f"{path}:{sha256}:{source_ref}"
    return hashlib.sha256(raw.encode()).hexdigest()


def _has_value(obj, key):
    """Return True only if key exists AND its value is truthy (non-None, non-empty)."""
    if key not in obj:
        return False
    val = obj[key]
    return val is not None and val != ""


def gate_journey(candidate_id, grounding, provenance):
    """Evaluate the end-to-end journey gate.

    Returns dict with 'ready', 'decision', 'reasons', 'provenance_digest'.
    """
    reasons = []
    if grounding.get("candidate_id") != candidate_id:
        reasons.append("GROUNDING_CANDIDATE_MISMATCH")
    if provenance.get("candidate_id") != candidate_id:
        reasons.append("PROVENANCE_CANDIDATE_MISMATCH")
    if not grounding.get("grounding_complete", False):
        reasons.append("GROUNDING_INCOMPLETE")
    if grounding.get("abstained", False):
        reasons.append("GROUNDING_ABSTAINED")
    g_spans = {s["path"]: s for s in grounding.get("spans", [])}
    p_entries = {e["path"]: e for e in provenance.get("entries", [])}
    if not g_spans:
        reasons.append("GROUNDING_NO_SPANS")
    for path, span in g_spans.items():
        entry = p_entries.get(path)
        if entry is None:
            reasons.append(f"PROVENANCE_MISSING_FOR:{path}")
            continue
        if not _has_value(entry, "source_ref"):
            reasons.append(f"PROVENANCE_SOURCE_REF_MISSING:{path}")
            continue
        if not _has_value(span, "sha256"):
            reasons.append(f"GROUNDING_SPAN_SHA256_MISSING:{path}")
            continue
        if not _has_value(entry, "sha256"):
            reasons.append(f"PROVENANCE_ENTRY_SHA256_MISSING:{path}")
            continue
        if entry.get("sha256") != span.get("sha256"):
            reasons.append(f"PROVENANCE_DIGEST_MISMATCH:{path}")
        if entry.get("source_ref") != span.get("source_ref"):
            reasons.append(f"PROVENANCE_SOURCE_MISMATCH:{path}")
    g_manifest = grounding.get("manifest_sha256")
    p_manifest = provenance.get("manifest_sha256")
    if not g_manifest and not p_manifest:
        reasons.append("MANIFEST_SHA256_ABSENT")
    elif g_manifest and p_manifest and g_manifest != p_manifest:
        reasons.append("MANIFEST_HASH_MISMATCH")
    elif not g_manifest:
        reasons.append("GROUNDING_MANIFEST_SHA256_MISSING")
    elif not p_manifest:
        reasons.append("PROVENANCE_MANIFEST_SHA256_MISSING")
    digest = None
    if p_entries:
        combined = "|".join(
            compute_digest(p, e.get("sha256", ""), e.get("source_ref", ""))
            for p, e in sorted(p_entries.items())
            if _has_value(e, "sha256") and _has_value(e, "source_ref")
        )
        if combined:
            digest = hashlib.sha256(combined.encode()).hexdigest()
    ready = len(reasons) == 0
    return {
        "ready": ready,
        "decision": "ALLOW" if ready else "BLOCK",
        "reasons": reasons,
        "provenance_digest": digest,
    }


def caller_answer(candidate_id, grounding, provenance):
    """Simulate a chat caller obtaining a grounded answer or abstaining."""
    result = gate_journey(candidate_id, grounding, provenance)
    if result["ready"]:
        return {
            "abstained": False,
            "answer": grounding.get("answer", ""),
            "provenance_digest": result["provenance_digest"],
        }
    return {"abstained": True, "answer": None, "reasons": result["reasons"]}
