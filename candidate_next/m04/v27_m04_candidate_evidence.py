"""M04 candidate evidence recovery and targeted qualification checks."""
import math
from dataclasses import dataclass

PRODUCTS = ("F05", "F06")


class CandidateEvidenceError(ValueError):
    """Base error for candidate evidence qualification."""


class UnsupportedInput(CandidateEvidenceError):
    """Raised when M04 receives an unsupported or malformed input."""


class StaleEvidenceError(CandidateEvidenceError):
    """Raised when candidate evidence is stale or has an invalid timestamp."""


def _text(name, value):
    if not isinstance(value, str) or not value.strip():
        raise UnsupportedInput(f"{name} must be a non-empty string")
    return value.strip()


def _num(name, value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise UnsupportedInput(f"{name} must be a finite number")
    result = float(value)
    if not math.isfinite(result):
        raise UnsupportedInput(f"{name} must be a finite number")
    return result


def _product(value):
    product = _text("product", value)
    if product not in PRODUCTS:
        raise UnsupportedInput(f"unsupported M04 product: {product}")
    return product


@dataclass(frozen=True)
class CandidateEvidence:
    product: str
    journey_id: str
    caller: str
    candidate_id: str
    current_candidate_id: str
    metric: float
    current_metric: float
    regression: float
    observed_at: float
    max_age: float

    def is_stale(self, now, max_age=None):
        limit = self.max_age if max_age is None else _num("max_age", max_age)
        if limit <= 0:
            raise UnsupportedInput("max_age must be positive")
        age = now - self.observed_at
        return age < 0 or age > limit


def emit_candidate_evidence(caller, journey_id, product, candidate_id,
                            current_candidate_id, metric, current_metric,
                            observed_at, max_age=300.0):
    """Record targeted evidence for a completed candidate-journey observation."""
    caller = _text("caller", caller)
    journey_id = _text("journey_id", journey_id)
    product = _product(product)
    candidate_id = _text("candidate_id", candidate_id)
    current_candidate_id = _text("current_candidate_id", current_candidate_id)
    metric = _num("metric", metric)
    current_metric = _num("current_metric", current_metric)
    observed_at = _num("observed_at", observed_at)
    max_age = _num("max_age", max_age)
    if max_age <= 0:
        raise UnsupportedInput("max_age must be positive")
    return CandidateEvidence(
        product=product,
        journey_id=journey_id,
        caller=caller,
        candidate_id=candidate_id,
        current_candidate_id=current_candidate_id,
        metric=metric,
        current_metric=current_metric,
        regression=metric - current_metric,
        observed_at=observed_at,
        max_age=max_age,
    )


def exercise_candidate(caller, journey_id, product, candidate_fn,
                       candidate_id, current_candidate_id, current_metric,
                       observed_at, max_age=300.0, regression_limit=0.0):
    """Call a real candidate path, then emit evidence linked to the journey."""
    product = _product(product)
    caller = _text("caller", caller)
    journey_id = _text("journey_id", journey_id)
    candidate_id = _text("candidate_id", candidate_id)
    current_candidate_id = _text("current_candidate_id", current_candidate_id)
    current_metric = _num("current_metric", current_metric)
    observed_at = _num("observed_at", observed_at)
    max_age = _num("max_age", max_age)
    if max_age <= 0:
        raise UnsupportedInput("max_age must be positive")
    regression_limit = _num("regression_limit", regression_limit)
    if not callable(candidate_fn):
        raise UnsupportedInput("candidate_fn must be callable")
    metric = candidate_fn()
    evidence = emit_candidate_evidence(
        caller, journey_id, product, candidate_id, current_candidate_id,
        metric, current_metric, observed_at, max_age
    )
    return evaluate_candidate(evidence, journey_id, observed_at,
                              regression_limit)


def evaluate_candidate(evidence, journey_id, now, regression_limit=0.0):
    """Reject missing, mismatched, stale, or regressed candidate evidence."""
    if evidence is None:
        raise CandidateEvidenceError("candidate evidence is missing")
    if not isinstance(evidence, CandidateEvidence):
        raise CandidateEvidenceError("invalid candidate evidence")
    journey_id = _text("journey_id", journey_id)
    now = _num("now", now)
    regression_limit = _num("regression_limit", regression_limit)
    product = _product(evidence.product)
    if evidence.journey_id != journey_id:
        raise CandidateEvidenceError("evidence does not match connected journey")
    if evidence.is_stale(now):
        raise StaleEvidenceError("candidate evidence is stale or has an invalid timestamp")
    qualified = evidence.regression <= regression_limit
    return {
        "qualified": qualified,
        "regression": evidence.regression,
        "regression_limit": regression_limit,
        "product": product,
        "journey_id": journey_id,
        "caller": evidence.caller,
        "candidate_id": evidence.candidate_id,
        "current_candidate_id": evidence.current_candidate_id,
        "targeted": True,
    }


def qualify_candidate(evidence, journey_id, now, regression_limit=0.0):
    """Qualification entry point; never qualifies without valid caller evidence."""
    return evaluate_candidate(evidence, journey_id, now, regression_limit)
