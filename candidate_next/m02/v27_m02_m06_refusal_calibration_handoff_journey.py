"""M02 refusal-calibration to M06 handoff journey (v27)."""
import hashlib
import json
import time

SCHEMA = "v27_m02_m06_refusal_calibration_handoff_journey"
VERDICT_CALIBRATED = "CALIBRATED"
VERDICT_ABSTAIN = "ABSTAIN"
VERDICT_HANDOFF_OK = "HANDOFF_OK"
VERDICT_REJECTED = "REJECTED"
REASON_MISSING_CALIBRATION = "MISSING_CALIBRATION_RECEIPT"
REASON_STALE_PROVENANCE = "STALE_GROUNDING_PROVENANCE"
REASON_DRIFT_DETECTED = "CALIBRATION_DRIFT_DETECTED"
REASON_INVALID_RECEIPT = "INVALID_RECEIPT_HASH"
REASON_FUTURE_TIMESTAMP = "FUTURE_TIMESTAMP"


def _hash(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()


def calibrate_refusal(threshold=0.5, calibration_data=None, now=None):
    now = now or time.time()
    calibration_data = calibration_data or {}
    receipt = {
        "schema": SCHEMA,
        "stage": "M02_calibration",
        "threshold": threshold,
        "calibration_data": calibration_data,
        "observed_at": now,
        "source_refs": ["PRODUCT:F02"],
    }
    receipt["receipt_sha256"] = _hash(receipt)
    return receipt


def m06_handoff(calibration_receipt, provenance=None, now=None, max_age_s=300.0, baseline_threshold=0.5):
    now = now or time.time()
    reasons = []
    if calibration_receipt is None:
        reasons.append(REASON_MISSING_CALIBRATION)
    else:
        stored_hash = calibration_receipt.get("receipt_sha256")
        recomputed = _hash({k: v for k, v in calibration_receipt.items() if k != "receipt_sha256"})
        if stored_hash != recomputed:
            reasons.append(REASON_INVALID_RECEIPT)
        observed = calibration_receipt.get("observed_at", 0)
        if not isinstance(observed, (int, float)):
            reasons.append(REASON_FUTURE_TIMESTAMP)
        elif observed > now:
            reasons.append(REASON_FUTURE_TIMESTAMP)
        elif (now - observed) > max_age_s:
            reasons.append(REASON_STALE_PROVENANCE)
        if calibration_receipt.get("threshold") != baseline_threshold:
            reasons.append(REASON_DRIFT_DETECTED)
    if provenance is not None and isinstance(provenance, dict):
        prov_age = now - provenance.get("observed_at", 0)
        if prov_age > max_age_s:
            reasons.append(REASON_STALE_PROVENANCE)
    verdict = VERDICT_REJECTED if reasons else VERDICT_HANDOFF_OK
    report = {
        "schema": SCHEMA,
        "verdict": verdict,
        "reasons": reasons,
        "source_refs": ["PRODUCT:F02", "PRODUCT:F06"],
        "verdict_sha256": None,
    }
    report["verdict_sha256"] = _hash({k: v for k, v in report.items() if k != "verdict_sha256"})
    return report


def is_handoff_ok(report):
    return report["verdict"] == VERDICT_HANDOFF_OK


def drift_count(reports):
    return sum(1 for r in reports if REASON_DRIFT_DETECTED in r.get("reasons", []))


def export_json(report):
    return json.dumps(report, sort_keys=True, default=str)
