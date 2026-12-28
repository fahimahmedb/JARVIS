"""M02 refusal calibration abstention band handoff to M06 readback."""
import hashlib
import json
import re

SCHEMA = "m02.refusal_calibration_abstention_band.v1"
_DIGEST_FIELDS = ("family", "epoch", "build", "band_low", "band_high", "qualified", "refusal_reason")
_SHA64 = re.compile(r"^[0-9a-f]{64}$")


def _sha(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _validate_band_bounds(band_low, band_high):
    """Validate types and numeric bounds for band values."""
    if not isinstance(band_low, float):
        raise ValueError("BAND_TYPE_INVALID:band_low")
    if not isinstance(band_high, float):
        raise ValueError("BAND_TYPE_INVALID:band_high")
    if not (0.0 <= band_low <= 1.0):
        raise ValueError("BAND_OUT_OF_RANGE:band_low")
    if not (0.0 <= band_high <= 1.0):
        raise ValueError("BAND_OUT_OF_RANGE:band_high")
    if band_low > band_high:
        raise ValueError("BAND_ORDER_INVALID")


def emit_abstention_band(family, epoch, build, *, band_low, band_high):
    """Produce an abstention confidence band payload with stable digest."""
    if not isinstance(family, str) or not family:
        raise ValueError("FAMILY_INVALID")
    if not isinstance(epoch, int):
        raise ValueError("EPOCH_INVALID")
    if not isinstance(build, str) or not build:
        raise ValueError("BUILD_INVALID")
    _validate_band_bounds(band_low, band_high)
    band = {
        "schema": SCHEMA,
        "family": family,
        "epoch": epoch,
        "build": build,
        "band_low": band_low,
        "band_high": band_high,
        "qualified": True,
        "refusal_reason": None,
    }
    band["handoff_digest"] = _sha({k: band[k] for k in _DIGEST_FIELDS})
    return band


def refuse_abstention(family, epoch, build, *, band_low, band_high, reason="CALIBRATION_UNQUALIFIED"):
    """Emit a refusal record when calibration does not meet threshold."""
    if not isinstance(family, str) or not family:
        raise ValueError("FAMILY_INVALID")
    if not isinstance(epoch, int):
        raise ValueError("EPOCH_INVALID")
    if not isinstance(build, str) or not build:
        raise ValueError("BUILD_INVALID")
    if not isinstance(reason, str) or not reason:
        raise ValueError("REASON_INVALID")
    _validate_band_bounds(band_low, band_high)
    band = {
        "schema": SCHEMA,
        "family": family,
        "epoch": epoch,
        "build": build,
        "band_low": band_low,
        "band_high": band_high,
        "qualified": False,
        "refusal_reason": reason,
    }
    band["handoff_digest"] = _sha({k: band[k] for k in _DIGEST_FIELDS})
    return band


def validate_band_for_readback(band, expected_digest):
    """Validate band integrity before M06 consumes it. Fails closed."""
    if not isinstance(band, dict):
        return {"positive": False, "reason": "BAND_MISSING"}
    if band.get("schema") != SCHEMA:
        return {"positive": False, "reason": "SCHEMA_DRIFT"}
    if not isinstance(expected_digest, str) or not _SHA64.fullmatch(expected_digest):
        return {"positive": False, "reason": "DIGEST_INVALID"}
    # Re-compute digest from all bound fields (includes qualified, refusal_reason)
    observed = _sha({k: band.get(k) for k in _DIGEST_FIELDS})
    if observed != band.get("handoff_digest"):
        return {"positive": False, "reason": "INTEGRITY_MISMATCH"}
    if observed != expected_digest:
        return {"positive": False, "reason": "DIGEST_DIFFERENT"}
    # Validate bounds on the consumed band
    bl, bh = band.get("band_low"), band.get("band_high")
    if not isinstance(bl, float) or not isinstance(bh, float):
        return {"positive": False, "reason": "BAND_TYPE_INVALID"}
    if not (0.0 <= bl <= bh <= 1.0):
        return {"positive": False, "reason": "BAND_OUT_OF_RANGE"}
    if not band.get("qualified", False):
        return {"positive": False, "reason": "BAND_UNQUALIFIED"}
    return {"positive": True, "reason": None, "handoff_digest": observed, "qualified": True}


def consume_band_in_readback(band, expected_digest):
    """M06 readback consumer: validates band and emits a readback receipt.

    Returns a receipt dict on success, or a refusal dict. Never emits
    a receipt if the band is missing, tampered, out-of-range, or unqualified.
    """
    validation = validate_band_for_readback(band, expected_digest)
    if not validation["positive"]:
        return {"status": "REFUSED", "reason": validation["reason"], "receipt": None}
    receipt = {
        "schema": "m06.abstention_band_readback.v1",
        "handoff_digest": validation["handoff_digest"],
        "qualified": True,
        "band_low": band["band_low"],
        "band_high": band["band_high"],
        "family": band["family"],
        "epoch": band["epoch"],
        "build": band["build"],
    }
    receipt["readback_digest"] = _sha({k: receipt[k] for k in ("schema", "handoff_digest", "qualified", "family", "epoch", "build", "band_low", "band_high")})
    return {"status": "ACCEPTED", "reason": None, "receipt": receipt}
