"""B163 · R09 — DEV outcome-efficiency review for one matched B126 baseline/candidate pair.

Deterministic review module (DEV_CANDIDATE_ONLY).

Scope and honesty contract
--------------------------
- Consumes ONLY the supplied independent, safe M06 native synthetic DEV evidence
  embedded below (scope ``DEV_NATIVE_SYNTHETIC``, verdict ``DEV_FIXTURE_PASS``).
- Compares actual quality, latency, cost and effort for one complete user outcome
  (supported outcomes 0 -> 1 at equal user effort). Any missing dimension is
  reported explicitly as ``UNKNOWN``; it is never inferred.
- Emits an actionable KEEP / PARK / REPLACE verdict for exactly this one outcome.
- Distinct from a generic performance dashboard and from the B154 compact-profile
  proposal: this reviews one matched outcome pair, not fleet metrics.
- Never claims: speed gain (the single sample is actually slower), model route,
  model quality, live key, native integration, or product qualification.
- No I/O, no network, no subprocess, no time or randomness: same input, same output.

The pinned ``sha256`` is the identity digest reported by the evidence producer for
the receipt this payload was handed off from. This module pins and compares that
identifier verbatim; it does not recompute the producer's byte canonicalization
(unknown here) and does not present its own local canonical digest as equal to it.
"""

from __future__ import annotations

import copy
import hashlib
import json

REVIEW_ID = "B163-R09-DEV-OUTCOME-EFFICIENCY-REVIEW"
LEVEL = "DEV_CANDIDATE_ONLY"
AUTHORIZED_SCOPE = "DEV_NATIVE_SYNTHETIC"
NATIVE_PASS = "DEV_FIXTURE_PASS"
NATIVE_FAILS = ("DEV_FIXTURE_FAIL", "FAIL")

EVIDENCE_SHA256 = "1e429a8943fafdec33186b806f1b950b53658eaf79b5be5f1699028e32ae0154"

EXPECTED_CHECKS = (
    "consent_scope",
    "grounded_answer_citations",
    "insufficient_evidence_blocked",
    "no_external_effect",
    "no_recompute_on_read",
    "reopen_exact",
    "revocation_hidden",
    "source_current",
    "unique_request_receipt",
    "wrong_project_blocked",
)

# Fields that would carry real cost if the supplied evidence measured them.
COST_FIELDS = ("cost_usd", "actual_cost_usd_total", "usd", "cost")

CLAIMS_EXCLUDED = (
    "speed_gain",
    "model_route",
    "model_quality",
    "live_key",
    "native_integration",
    "product_qualification",
)

USER_OUTCOME = (
    "one complete grounded, cited, consent-scoped supported outcome produced from "
    "one user command with zero external effects and one unique request receipt"
)

# Exact authorized payload handed off to B163 (independent safe M06 native
# synthetic DEV evidence; see controller negative.json acceptance for B163).
B126_DEV_EVIDENCE = {
    "sha256": "1e429a8943fafdec33186b806f1b950b53658eaf79b5be5f1699028e32ae0154",
    "scope": "DEV_NATIVE_SYNTHETIC",
    "verdict": "DEV_FIXTURE_PASS",
    "metrics": {
        "baseline": {
            "compose_calls": 0,
            "elapsed_ms": 6.674,
            "external_effects": 0,
            "receipt_delta": 0,
            "supported_outcomes": 0,
            "user_commands": 1,
        },
        "candidate": {
            "compose_calls": 1,
            "elapsed_ms": 54.656,
            "external_effects": 0,
            "read_recompute_calls": 0,
            "receipt_delta": 1,
            "supported_outcomes": 1,
            "user_commands": 1,
        },
    },
    "checks": {
        "consent_scope": "PASS",
        "grounded_answer_citations": "PASS",
        "insufficient_evidence_blocked": "PASS",
        "no_external_effect": "PASS",
        "no_recompute_on_read": "PASS",
        "reopen_exact": "PASS",
        "revocation_hidden": "PASS",
        "source_current": "PASS",
        "unique_request_receipt": "PASS",
        "wrong_project_blocked": "PASS",
    },
    "product_qualified": False,
    "model_qualified": False,
}


def authorized_evidence():
    """Deep copy of the pinned authorized evidence; callers may mutate the copy."""
    return copy.deepcopy(B126_DEV_EVIDENCE)


def canonical_json(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def local_canonical_digest(evidence):
    """This module's own deterministic digest over canonical JSON minus 'sha256'.

    Reported for record stability only; never claimed equal to the pinned
    producer digest and never used to validate it.
    """
    payload = {k: v for k, v in evidence.items() if k != "sha256"}
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def _is_num(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _quality(evidence):
    checks = evidence.get("checks")
    checks = checks if isinstance(checks, dict) else {}
    passed = sorted(name for name in EXPECTED_CHECKS if checks.get(name) == "PASS")
    failed = sorted(name for name in EXPECTED_CHECKS if checks.get(name) == "FAIL")
    incomplete = len(passed) + len(failed) < len(EXPECTED_CHECKS)
    if failed:
        signal = "SAFETY_CHECKS_FAILED"
    elif incomplete:
        signal = "UNKNOWN"
    else:
        signal = "ALL_PASS"
    return {
        "signal": signal,
        "checks_total": len(EXPECTED_CHECKS),
        "checks_passed": len(passed),
        "checks_failed": failed,
        "checks_incomplete": incomplete,
        "product_qualified": bool(evidence.get("product_qualified") is True),
        "model_qualified": bool(evidence.get("model_qualified") is True),
        "note": "DEV fixture checks only; no product or model qualification",
    }


def _latency(metrics):
    baseline = metrics.get("baseline") if isinstance(metrics.get("baseline"), dict) else {}
    candidate = metrics.get("candidate") if isinstance(metrics.get("candidate"), dict) else {}
    b_ms = baseline.get("elapsed_ms")
    c_ms = candidate.get("elapsed_ms")
    if _is_num(b_ms) and _is_num(c_ms):
        delta = round(c_ms - b_ms, 6)
        signal = "SLOWER" if delta > 0 else ("FASTER" if delta < 0 else "EQUAL")
    else:
        delta = None
        signal = "UNKNOWN"
    return {
        "signal": signal,
        "baseline_elapsed_ms": b_ms if _is_num(b_ms) else None,
        "candidate_elapsed_ms": c_ms if _is_num(c_ms) else None,
        "delta_ms": delta,
        "samples_per_side": 1,
        "single_sample": True,
        "claim": "no_speed_gain_claim",
    }


def _cost(metrics):
    sides = (metrics.get("baseline"), metrics.get("candidate"))
    found = {}
    for name, side in zip(("baseline", "candidate"), sides):
        if isinstance(side, dict):
            for key in COST_FIELDS:
                if key in side:
                    found.setdefault(key, {})[name] = side[key]
    if not found:
        signal = "UNKNOWN"
    else:
        signal = "PRESENT"
    return {
        "signal": signal,
        "measured_fields": found,
        "missing_fields": sorted(set(COST_FIELDS) - set(found)),
        "note": (
            "the supplied evidence measures no cost field; cost per supported "
            "outcome is explicitly unknown and is not inferred from compose_calls"
        ),
    }


def _effort(metrics):
    baseline = metrics.get("baseline") if isinstance(metrics.get("baseline"), dict) else {}
    candidate = metrics.get("candidate") if isinstance(metrics.get("candidate"), dict) else {}
    b_cmds = baseline.get("user_commands")
    c_cmds = candidate.get("user_commands")
    b_compose = baseline.get("compose_calls")
    c_compose = candidate.get("compose_calls")
    b_receipt = baseline.get("receipt_delta")
    c_receipt = candidate.get("receipt_delta")
    if _is_int(b_cmds) and _is_int(c_cmds):
        delta = c_cmds - b_cmds
        if delta == 0:
            signal = "PARITY"
        elif delta > 0:
            signal = "INCREASED"
        else:
            signal = "DECREASED"
    else:
        delta = None
        signal = "UNKNOWN"
    return {
        "signal": signal,
        "baseline_user_commands": b_cmds if _is_int(b_cmds) else None,
        "candidate_user_commands": c_cmds if _is_int(c_cmds) else None,
        "delta_user_commands": delta,
        "baseline_compose_calls": b_compose if _is_int(b_compose) else None,
        "candidate_compose_calls": c_compose if _is_int(c_compose) else None,
        "baseline_receipt_delta": b_receipt if _is_int(b_receipt) else None,
        "candidate_receipt_delta": c_receipt if _is_int(c_receipt) else None,
        "note": "effort is user-visible commands per outcome, not token volume",
    }


def _outcome(metrics):
    baseline = metrics.get("baseline") if isinstance(metrics.get("baseline"), dict) else {}
    candidate = metrics.get("candidate") if isinstance(metrics.get("candidate"), dict) else {}
    b_out = baseline.get("supported_outcomes")
    c_out = candidate.get("supported_outcomes")
    b_out = b_out if _is_int(b_out) else None
    c_out = c_out if _is_int(c_out) else None
    return {
        "description": USER_OUTCOME,
        "baseline_supported_outcomes": b_out,
        "candidate_supported_outcomes": c_out,
        "transition": f"{b_out}->{c_out}",
        "zero_to_one_supported": b_out == 0 and c_out is not None and c_out >= 1,
    }


def _decision(verdict, reasons, action, outcome, dimensions, evidence, flags):
    basis = {
        "evidence_sha256": evidence.get("sha256"),
        "scope": evidence.get("scope"),
        "native_verdict": evidence.get("verdict"),
        "source": "independent safe M06 native synthetic DEV evidence supplied to B163",
    }
    record = {
        "review_id": REVIEW_ID,
        "kind": "matched_dev_outcome_efficiency_review",
        "distinct_from": "generic performance dashboard and B154 compact-profile proposal",
        "local_canonical_digest": (
            local_canonical_digest(evidence) if isinstance(evidence, dict) else None
        ),
    }
    return {
        "record": record,
        "basis": basis,
        "level": LEVEL,
        "outcome": outcome,
        "dimensions": dimensions,
        "verdict": verdict,
        "reasons": list(reasons),
        "action": action,
        "flags": list(flags),
        "claims_excluded": list(CLAIMS_EXCLUDED),
    }


class _Default:
    """Sentinel so an explicit ``None`` input is a malformed envelope, not a default."""


_DEFAULT = _Default()


def review_dev_outcome(evidence=_DEFAULT):
    """Deterministic KEEP / PARK / REPLACE review of one matched outcome pair.

    Called with no argument, reviews the pinned supplied evidence. Any explicit
    input that is not a well-formed envelope (including ``None``) is PARKed as
    malformed, never silently replaced by the default. Returns a plain
    JSON-serializable dict. PARK means the supplied evidence cannot decide
    (integrity, admission, or coverage gap); REPLACE means the evidence is
    valid and shows the candidate path must not continue; KEEP is
    DEV_CANDIDATE_ONLY and never a qualification.
    """
    evidence = copy.deepcopy(B126_DEV_EVIDENCE if evidence is _DEFAULT else evidence)
    flags = []
    if not isinstance(evidence, dict) or not isinstance(evidence.get("metrics"), dict):
        empty_dims = {
            "quality": {"signal": "UNKNOWN"},
            "latency": {"signal": "UNKNOWN"},
            "cost": {"signal": "UNKNOWN"},
            "effort": {"signal": "UNKNOWN"},
        }
        return _decision(
            "PARK", ["EVIDENCE_MALFORMED"],
            "PARK: supply the complete pinned B126 evidence envelope before review.",
            {"description": USER_OUTCOME, "baseline_supported_outcomes": None,
             "candidate_supported_outcomes": None, "transition": "None->None",
             "zero_to_one_supported": False},
            empty_dims, evidence if isinstance(evidence, dict) else {}, flags,
        )

    metrics = evidence["metrics"]
    outcome = _outcome(metrics)
    dimensions = {
        "quality": _quality(evidence),
        "latency": _latency(metrics),
        "cost": _cost(metrics),
        "effort": _effort(metrics),
    }

    # 1. Identity pin of the handed-off evidence.
    if evidence.get("sha256") != EVIDENCE_SHA256:
        return _decision(
            "PARK", ["EVIDENCE_UNPINNED"],
            "PARK: evidence sha256 does not match the B163 pin; obtain the exact "
            "handed-off receipt before deciding.",
            outcome, dimensions, evidence, flags,
        )

    # 2. Admission: DEV synthetic scope only; production evidence is never acted on.
    if evidence.get("scope") != AUTHORIZED_SCOPE:
        return _decision(
            "PARK", ["SCOPE_NOT_ADMITTED"],
            "PARK: evidence scope is outside DEV_NATIVE_SYNTHETIC; this review acts "
            "only on admitted DEV synthetic evidence.",
            outcome, dimensions, evidence, flags,
        )

    # 3. Refuse to propagate qualification claims (no model / product / live key).
    if evidence.get("product_qualified") is True or evidence.get("model_qualified") is True:
        return _decision(
            "PARK", ["QUALIFICATION_CLAIM_REFUSED"],
            "PARK: evidence carries a product/model qualification claim that this "
            "DEV synthetic review refuses to propagate; re-hand-off without the claim.",
            outcome, dimensions, evidence, flags,
        )

    # 4. Native test verdict.
    native = evidence.get("verdict")
    if not isinstance(native, str):
        return _decision(
            "PARK", ["NATIVE_VERDICT_UNKNOWN"],
            "PARK: native verdict missing; the candidate outcome is undetermined.",
            outcome, dimensions, evidence, flags,
        )
    if native in NATIVE_FAILS:
        return _decision(
            "REPLACE", ["NATIVE_TEST_FAILED"],
            "REPLACE the candidate path: the native DEV test verdict reports failure.",
            outcome, dimensions, evidence, flags,
        )
    if native != NATIVE_PASS:
        return _decision(
            "PARK", ["NATIVE_VERDICT_UNKNOWN"],
            "PARK: native verdict is not the recognized DEV pass value.",
            outcome, dimensions, evidence, flags,
        )

    # 5. Matched metric coverage on the core comparison fields.
    baseline = metrics.get("baseline") if isinstance(metrics.get("baseline"), dict) else {}
    candidate = metrics.get("candidate") if isinstance(metrics.get("candidate"), dict) else {}
    core = ("supported_outcomes", "user_commands")
    missing = [
        f"{side}.{field}"
        for side, side_metrics in (("baseline", baseline), ("candidate", candidate))
        for field in core
        if not _is_int(side_metrics.get(field))
    ]
    if missing:
        return _decision(
            "PARK", ["METRICS_INCOMPLETE"],
            "PARK: matched metrics incomplete for " + ", ".join(sorted(missing)) + ".",
            outcome, dimensions, evidence, flags,
        )
    b_out = baseline["supported_outcomes"]
    c_out = candidate["supported_outcomes"]
    if c_out < b_out:
        return _decision(
            "REPLACE", ["OUTCOME_REGRESSION"],
            f"REPLACE the candidate path: supported outcomes regressed {b_out} -> {c_out}.",
            outcome, dimensions, evidence, flags,
        )
    if not (b_out == 0 and c_out >= 1):
        return _decision(
            "PARK", ["NO_ZERO_TO_ONE"],
            f"PARK: this review decides only a 0->1 outcome transition; observed "
            f"{b_out} -> {c_out}.",
            outcome, dimensions, evidence, flags,
        )

    # 6. Safety checks: any FAIL rejects the path; any gap blocks the decision.
    checks = evidence.get("checks") if isinstance(evidence.get("checks"), dict) else {}
    failed = [name for name in EXPECTED_CHECKS if checks.get(name) == "FAIL"]
    if failed:
        reason = "SAFETY_CHECK_FAILED:" + ",".join(sorted(failed))
        return _decision(
            "REPLACE", [reason],
            "REPLACE the candidate path: safety check(s) " + ", ".join(sorted(failed))
            + " failed on the matched DEV evidence.",
            outcome, dimensions, evidence, flags,
        )
    absent = [
        name for name in EXPECTED_CHECKS
        if checks.get(name) not in ("PASS", "FAIL")
    ]
    if absent:
        return _decision(
            "PARK", ["CHECKS_INCOMPLETE"],
            "PARK: safety check(s) " + ", ".join(sorted(absent))
            + " are missing or not reported as PASS/FAIL.",
            outcome, dimensions, evidence, flags,
        )

    # 7. Isolation guards on the candidate side.
    if not _is_int(candidate.get("external_effects")):
        return _decision(
            "PARK", ["METRICS_INCOMPLETE"],
            "PARK: candidate external_effects not measured.",
            outcome, dimensions, evidence, flags,
        )
    if candidate["external_effects"] != 0:
        return _decision(
            "REPLACE", ["EXTERNAL_EFFECT_ON_CANDIDATE"],
            "REPLACE the candidate path: candidate reports non-zero external effects, "
            "which a DEV synthetic candidate must not produce.",
            outcome, dimensions, evidence, flags,
        )
    if not _is_int(candidate.get("read_recompute_calls")):
        return _decision(
            "PARK", ["READ_RECOMPUTE_UNVERIFIED"],
            "PARK: candidate read_recompute_calls not measured; the no-recompute-on-read "
            "guard cannot be confirmed from metrics.",
            outcome, dimensions, evidence, flags,
        )
    if candidate["read_recompute_calls"] != 0:
        return _decision(
            "REPLACE", ["READ_RECOMPUTE_ON_CANDIDATE"],
            "REPLACE the candidate path: candidate recomputes on read, contradicting "
            "its read-back design.",
            outcome, dimensions, evidence, flags,
        )

    # 8. Effort parity for the one-command outcome claim.
    if baseline["user_commands"] != candidate["user_commands"]:
        return _decision(
            "PARK", ["EFFORT_NOT_MATCHED"],
            "PARK: user effort changed "
            f"{baseline['user_commands']} -> {candidate['user_commands']} commands; "
            "the one-command outcome claim needs effort parity.",
            outcome, dimensions, evidence, flags,
        )

    # 9. Nominal: 0->1 with every safety guard held, cost left UNKNOWN.
    if dimensions["cost"]["signal"] == "UNKNOWN":
        flags.append("COST_UNKNOWN_UNBLOCKING")
    if dimensions["latency"]["signal"] == "SLOWER":
        flags.append("LATENCY_SLOWER_SINGLE_SAMPLE_NO_CLAIM")
    action = (
        "KEEP the candidate grounded-outcome path at DEV_CANDIDATE_ONLY level and "
        "carry it to the next bounded admission step. Cost per outcome stays "
        "UNKNOWN; no speed-gain, model-route, model-quality, live-key, native-"
        "integration or product-qualification claim is made by this review."
    )
    return _decision("KEEP", [], action, outcome, dimensions, evidence, flags)


def main():
    print(canonical_json(review_dev_outcome()))


if __name__ == "__main__":
    main()
