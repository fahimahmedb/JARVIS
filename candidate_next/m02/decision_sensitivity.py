"""Bounded civil-project cost/benefit sensitivity, with exact rational arithmetic.

The public entry point is :func:`analyze_decision`.  It accepts and returns only
JSON-like data, performs no I/O, and returns a proposal/trace rather than an
instruction to execute a project decision.

Model
-----
Each alternative has three dated, sourced assumptions: ``initial_cost``,
``annual_cost`` and ``annual_benefit``.  A single shared ``discount_rate`` and a
fixed whole-year horizon make the alternatives comparable.  Annual amounts are
paid at each year end.  Supported criteria are net present value (maximize) and
equivalent annual cost (minimize).  Prices must use the criterion's base date;
this prevents silently mixing real and nominal prices.

Numbers must be integers, decimal/rational strings, or Decimal objects.  Binary
floats are rejected: accepting them would turn an approximation into a falsely
exact input.  Results are terminating decimals where possible and otherwise
exact ``numerator/denominator`` strings.  Non-algebraic discount breakpoints are
reported as exact sign brackets, never as apparently precise approximations.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from fractions import Fraction
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple


SCHEMA = "jarvis.decision_sensitivity.v1"
METRICS = {
    "net_present_value": "maximize",
    "equivalent_annual_cost": "minimize",
}
MONEY_KINDS = ("initial_cost", "annual_cost", "annual_benefit")
KINDS = frozenset(MONEY_KINDS + ("discount_rate",))
UNKNOWN_WORDS = {"", "?", "unknown", "inconnu", "n/a", "none", "null"}


@dataclass(frozen=True)
class Assumption:
    id: str
    kind: str
    alternative: Optional[str]
    low: Fraction
    high: Fraction
    nominal: Fraction
    input_unit: str
    unit: str
    source: str
    date: str


class _InputProblem(Exception):
    def __init__(self, issue: Dict[str, str]):
        super().__init__(issue["message"])
        self.issue = issue


def _fail(code: str, path: str, message: str, question: Optional[str] = None) -> None:
    issue = {"code": code, "path": path, "message": message}
    if question:
        issue["question"] = question
    raise _InputProblem(issue)


def _unknown(issue: Dict[str, str]) -> Dict[str, Any]:
    question = issue.get(
        "question",
        "Can you correct or complete the identified input with a dated, active source?",
    )
    return {
        "schema": SCHEMA,
        "scope": "LOCAL_CANDIDATE_ARITHMETIC_ONLY",
        "status": "UNKNOWN",
        "issues": [issue],
        "proposal": {
            "kind": "NO_DECISION",
            "alternative_id": None,
            "question": question,
        },
        "decision_trace": [
            {
                "step": "input_admission",
                "result": issue["code"],
                "path": issue["path"],
            }
        ],
        "limitations": [
            "No ranking or sensitivity result is inferred from invalid, missing, stale, or revoked inputs."
        ],
    }


def _number(value: Any, path: str) -> Fraction:
    if value is None or (
        isinstance(value, str) and value.strip().lower() in UNKNOWN_WORDS
    ):
        _fail(
            "UNKNOWN_VALUE",
            path,
            "A bounded analysis requires an explicit numeric value; unknown is not zero.",
            f"What defensible value or bound should replace the unknown at {path}?",
        )
    if isinstance(value, float):
        _fail(
            "FALSE_PRECISION",
            path,
            "Binary floats are refused; supply an exact decimal or rational string.",
        )
    if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
        _fail("INVALID_INPUT", path, "Expected an exact integer, decimal, or rational value.")
    if isinstance(value, Decimal) and not value.is_finite():
        _fail("INVALID_INPUT", path, "NaN and infinity are not bounded assumptions.")
    text = str(value).strip()
    try:
        return Fraction(text)
    except (ValueError, ZeroDivisionError, OverflowError):
        _fail("INVALID_INPUT", path, f"Cannot parse {text!r} as an exact finite number.")
    raise AssertionError("unreachable")


def _exact(value: Fraction) -> str:
    """Serialize a Fraction exactly, using a decimal only when it terminates."""

    if value.denominator == 1:
        return str(value.numerator)
    denominator = value.denominator
    twos = 0
    while denominator % 2 == 0:
        denominator //= 2
        twos += 1
    fives = 0
    while denominator % 5 == 0:
        denominator //= 5
        fives += 1
    if denominator != 1:
        return f"{value.numerator}/{value.denominator}"

    places = max(twos, fives)
    scaled = abs(value.numerator) * 2 ** (places - twos) * 5 ** (places - fives)
    digits = str(scaled).rjust(places + 1, "0")
    if places:
        digits = digits[:-places] + "." + digits[-places:]
    digits = digits.rstrip("0").rstrip(".")
    if digits in {"", "0"}:
        return "0"
    return ("-" if value < 0 else "") + digits


def _date(value: Any, path: str) -> date:
    if not isinstance(value, str):
        _fail("INVALID_INPUT", path, "Expected an ISO calendar date (YYYY-MM-DD).")
    try:
        return date.fromisoformat(value)
    except ValueError:
        _fail("INVALID_INPUT", path, "Expected a valid ISO calendar date (YYYY-MM-DD).")
    raise AssertionError("unreachable")


def _money_scale(unit: Any, currency: str, annual: bool, path: str) -> Tuple[Fraction, str]:
    if not isinstance(unit, str):
        _fail("UNIT_CONFLICT", path, "A monetary assumption needs an explicit unit.")
    suffix = "/year" if annual else ""
    for prefix, scale in (("", Fraction(1)), ("k", Fraction(1000)), ("M", Fraction(1000000))):
        if unit == prefix + currency + suffix:
            return scale, currency + suffix
    _fail(
        "UNIT_CONFLICT",
        path,
        f"Expected {currency}{suffix}, k{currency}{suffix}, or M{currency}{suffix}; got {unit!r}. No exchange-rate or inflation conversion was supplied.",
        f"Can the assumption at {path} be restated in {currency}{suffix} on the common base date?",
    )
    raise AssertionError("unreachable")


def _validate(payload: Any) -> Dict[str, Any]:
    if not isinstance(payload, Mapping):
        _fail("INVALID_INPUT", "$", "Expected one decision object.")
    raw_criterion = payload.get("criterion")
    if not isinstance(raw_criterion, Mapping):
        _fail("MISSING_ASSUMPTION", "criterion", "A cost/benefit criterion is required.")

    metric = raw_criterion.get("metric")
    if metric not in METRICS:
        _fail(
            "CRITERION_UNKNOWN",
            "criterion.metric",
            f"Supported criteria are {', '.join(METRICS)}.",
            "Which supported cost/benefit criterion should govern this comparison?",
        )
    currency = raw_criterion.get("currency")
    if not isinstance(currency, str) or not currency or "/" in currency:
        _fail("UNIT_CONFLICT", "criterion.currency", "A single explicit currency is required.")
    base_date_text = raw_criterion.get("base_date")
    base_date = _date(base_date_text, "criterion.base_date")
    as_of_text = payload.get("as_of", base_date_text)
    as_of = _date(as_of_text, "as_of")
    horizon = _number(raw_criterion.get("horizon_years"), "criterion.horizon_years")
    if horizon.denominator != 1 or horizon <= 0 or horizon > 1000:
        _fail(
            "BOUNDS_CONFLICT",
            "criterion.horizon_years",
            "The common horizon must be a positive whole number no greater than 1000.",
        )
    criterion = {
        "metric": metric,
        "direction": METRICS[metric],
        "currency": currency,
        "base_date": base_date_text,
        "as_of": as_of_text,
        "horizon": int(horizon),
        "unit": currency + ("/year" if metric == "equivalent_annual_cost" else ""),
    }

    raw_alternatives = payload.get("alternatives")
    if not isinstance(raw_alternatives, list) or len(raw_alternatives) < 2:
        _fail("MISSING_ASSUMPTION", "alternatives", "At least two distinct alternatives are required.")
    alternatives: List[str] = []
    for index, raw in enumerate(raw_alternatives):
        alternative_id = raw.get("id") if isinstance(raw, Mapping) else raw
        if not isinstance(alternative_id, str) or not alternative_id.strip():
            _fail("INVALID_INPUT", f"alternatives[{index}].id", "Alternative IDs must be non-empty strings.")
        if alternative_id in alternatives:
            _fail("CONFLICTING_ADMISSION", f"alternatives[{index}].id", "Duplicate alternative ID.")
        alternatives.append(alternative_id)

    raw_sources = payload.get("sources")
    source_items: Iterable[Tuple[Optional[str], Any]]
    if isinstance(raw_sources, Mapping):
        source_items = raw_sources.items()
    elif isinstance(raw_sources, list):
        source_items = ((None, item) for item in raw_sources)
    else:
        _fail("MISSING_ASSUMPTION", "sources", "Dated source status is required for every assumption.")
    sources: Dict[str, Dict[str, Any]] = {}
    for index, (key, raw) in enumerate(source_items):
        path = f"sources[{index}]"
        if not isinstance(raw, Mapping):
            _fail("INVALID_INPUT", path, "Each source must be an object.")
        source_id = key if key is not None else raw.get("id")
        if not isinstance(source_id, str) or not source_id:
            _fail("INVALID_INPUT", path + ".id", "Source IDs must be non-empty strings.")
        if source_id in sources:
            _fail("CONFLICTING_ADMISSION", path + ".id", "Duplicate source ID.")
        revoked = raw.get("revoked") is True or raw.get("status") == "revoked"
        status = "revoked" if revoked else raw.get("status")
        if status not in {"active", "verified", "revoked"}:
            _fail(
                "SOURCE_STATUS_UNKNOWN",
                path + ".status",
                "Source status must be active, verified, or revoked.",
            )
        source_date_text = raw.get("date")
        source_date = _date(source_date_text, path + ".date")
        if not revoked and source_date > as_of:
            _fail(
                "DATE_CONFLICT",
                path + ".date",
                "An active source cannot post-date the analysis date.",
            )
        valid_until_text = raw.get("valid_until")
        if valid_until_text is not None:
            valid_until = _date(valid_until_text, path + ".valid_until")
            if not revoked and valid_until < as_of:
                _fail(
                    "SOURCE_STALE",
                    path + ".valid_until",
                    f"Source {source_id!r} expired before the analysis date.",
                    f"Can source {source_id!r} be renewed or replaced as of {as_of_text}?",
                )
        sources[source_id] = {"status": status, "date": source_date_text}

    raw_assumptions = payload.get("assumptions")
    if not isinstance(raw_assumptions, list):
        _fail("MISSING_ASSUMPTION", "assumptions", "A list of bounded assumptions is required.")
    assumptions: Dict[str, Assumption] = {}
    by_alternative: Dict[str, Dict[str, Assumption]] = {a: {} for a in alternatives}
    discount: Optional[Assumption] = None
    for index, raw in enumerate(raw_assumptions):
        path = f"assumptions[{index}]"
        if not isinstance(raw, Mapping):
            _fail("INVALID_INPUT", path, "Each assumption must be an object.")
        assumption_id = raw.get("id")
        kind = raw.get("kind")
        if not isinstance(assumption_id, str) or not assumption_id:
            _fail("INVALID_INPUT", path + ".id", "Assumption IDs must be non-empty strings.")
        if assumption_id in assumptions:
            _fail("CONFLICTING_ADMISSION", path + ".id", "Duplicate assumption ID.")
        if kind not in KINDS:
            _fail("INVALID_INPUT", path + ".kind", f"Unsupported assumption kind {kind!r}.")
        alternative = raw.get("alternative")
        if kind == "discount_rate":
            if alternative is not None:
                _fail(
                    "CONFLICTING_ADMISSION",
                    path + ".alternative",
                    "The discount rate must be shared by all alternatives.",
                )
            if discount is not None:
                _fail("CONFLICTING_ADMISSION", path + ".kind", "Only one shared discount rate is allowed.")
        else:
            if alternative not in by_alternative:
                _fail("INVALID_INPUT", path + ".alternative", "Unknown alternative for monetary assumption.")
            if kind in by_alternative[alternative]:
                _fail(
                    "CONFLICTING_ADMISSION",
                    path + ".kind",
                    f"Alternative {alternative!r} already has one {kind} assumption.",
                )
        source_id = raw.get("source")
        if source_id not in sources:
            _fail(
                "SOURCE_UNKNOWN",
                path + ".source",
                f"Assumption {assumption_id!r} references an undeclared source.",
            )
        if sources[source_id]["status"] == "revoked":
            _fail(
                "SOURCE_REVOKED",
                path + ".source",
                f"Assumption {assumption_id!r} depends on revoked source {source_id!r}.",
                f"Which active, dated source replaces {source_id!r} for {assumption_id!r}?",
            )
        assumption_date = raw.get("date")
        _date(assumption_date, path + ".date")
        if assumption_date != base_date_text:
            _fail(
                "DATE_CONFLICT",
                path + ".date",
                "All real prices/rates must use the criterion base date; no inflation conversion was supplied.",
                f"Can {assumption_id!r} be restated at {base_date_text}, or can an explicit conversion be provided?",
            )

        if kind == "discount_rate":
            unit = raw.get("unit")
            if unit == "1/year":
                scale = Fraction(1)
            elif unit == "%/year":
                scale = Fraction(1, 100)
            else:
                _fail("UNIT_CONFLICT", path + ".unit", "Discount rate unit must be 1/year or %/year.")
            canonical_unit = "1/year"
        else:
            scale, canonical_unit = _money_scale(
                raw.get("unit"), currency, kind != "initial_cost", path + ".unit"
            )
        low = _number(raw.get("low"), path + ".low") * scale
        high = _number(raw.get("high"), path + ".high") * scale
        if "nominal" in raw:
            nominal = _number(raw["nominal"], path + ".nominal") * scale
        elif low == high:
            nominal = low
        else:
            _fail(
                "UNKNOWN_VALUE",
                path + ".nominal",
                "A non-degenerate range needs an explicit nominal for one-way sensitivity.",
            )
        if low > high:
            _fail("BOUNDS_CONFLICT", path, f"Lower bound {low} exceeds upper bound {high}.")
        if not low <= nominal <= high:
            _fail("BOUNDS_CONFLICT", path + ".nominal", "Nominal must lie inside the supplied bounds.")
        if kind in MONEY_KINDS and low < 0:
            _fail(
                "BOUNDS_CONFLICT",
                path + ".low",
                "Costs and benefits must be non-negative; model disbenefits explicitly as costs.",
            )
        if kind == "discount_rate" and low <= -1:
            _fail(
                "BOUNDS_CONFLICT",
                path + ".low",
                "The discount rate must be greater than -1/year so discount factors remain defined.",
            )
        assumption = Assumption(
            id=assumption_id,
            kind=kind,
            alternative=alternative,
            low=low,
            high=high,
            nominal=nominal,
            input_unit=str(raw.get("unit")),
            unit=canonical_unit,
            source=source_id,
            date=assumption_date,
        )
        assumptions[assumption_id] = assumption
        if kind == "discount_rate":
            discount = assumption
        else:
            by_alternative[alternative][kind] = assumption

    if discount is None:
        _fail(
            "MISSING_ASSUMPTION",
            "assumptions.discount_rate",
            "One shared bounded discount rate is required.",
            "What dated, bounded real discount rate applies equally to every alternative?",
        )
    for alternative in alternatives:
        for kind in MONEY_KINDS:
            if kind not in by_alternative[alternative]:
                _fail(
                    "MISSING_ASSUMPTION",
                    f"alternatives.{alternative}.{kind}",
                    f"Alternative {alternative!r} lacks required {kind} bounds.",
                    f"What are the low, nominal, and high {kind} values for {alternative!r}, in {currency} on {base_date_text}, with an active source? Explicit zero is valid.",
                )
    return {
        "criterion": criterion,
        "alternatives": alternatives,
        "assumptions": assumptions,
        "order": [a.id for a in assumptions.values()],
        "by_alternative": by_alternative,
        "discount": discount,
    }


def _annuity(rate: Fraction, horizon: int) -> Fraction:
    if rate == 0:
        return Fraction(horizon)
    factor = 1 / (1 + rate)
    return sum((factor ** year for year in range(1, horizon + 1)), Fraction(0))


def _coefficients(
    model: Mapping[str, Any], alternative: str, rate: Fraction
) -> Dict[str, Fraction]:
    """Coefficients of the three monetary assumptions at a fixed rate."""

    items = model["by_alternative"][alternative]
    annuity = _annuity(rate, model["criterion"]["horizon"])
    if model["criterion"]["metric"] == "net_present_value":
        initial, annual_cost, annual_benefit = Fraction(-1), -annuity, annuity
    else:
        initial, annual_cost, annual_benefit = 1 / annuity, Fraction(1), Fraction(-1)
    return {
        items["initial_cost"].id: initial,
        items["annual_cost"].id: annual_cost,
        items["annual_benefit"].id: annual_benefit,
    }


def _terms(
    model: Mapping[str, Any],
    alternative: str,
    rate: Fraction,
    overrides: Optional[Mapping[str, Fraction]] = None,
) -> Dict[str, Fraction]:
    overrides = overrides or {}
    items = model["by_alternative"][alternative]
    coefficients = _coefficients(model, alternative, rate)
    result: Dict[str, Fraction] = {}
    for kind in MONEY_KINDS:
        assumption = items[kind]
        value = overrides.get(assumption.id, assumption.nominal)
        result[assumption.id] = coefficients[assumption.id] * value
    return result


def _value(
    model: Mapping[str, Any],
    alternative: str,
    rate: Fraction,
    overrides: Optional[Mapping[str, Fraction]] = None,
) -> Fraction:
    return sum(_terms(model, alternative, rate, overrides).values(), Fraction(0))


def _pair_difference(
    model: Mapping[str, Any],
    first: str,
    second: str,
    rate: Fraction,
    overrides: Optional[Mapping[str, Fraction]] = None,
) -> Fraction:
    return _value(model, first, rate, overrides) - _value(model, second, rate, overrides)


def _leaders(
    model: Mapping[str, Any], rate: Fraction, overrides: Optional[Mapping[str, Fraction]] = None
) -> List[str]:
    values = {
        alternative: _value(model, alternative, rate, overrides)
        for alternative in model["alternatives"]
    }
    if model["criterion"]["direction"] == "maximize":
        best = max(values.values())
        return [a for a in model["alternatives"] if values[a] == best]
    best = min(values.values())
    return [a for a in model["alternatives"] if values[a] == best]


def _extreme_terms(
    model: Mapping[str, Any],
    alternatives: Tuple[str, ...],
    goal: str,
) -> Tuple[Fraction, Fraction]:
    """Exact extrema, retaining the shared discount-rate correlation.

    At a fixed rate every term is linear.  Bounds are selected by coefficient
    sign; each resulting term is monotone in the shared rate, so evaluating both
    rate bounds is sufficient.  This is stronger than subtracting independently
    rounded alternative ranges.
    """

    discount = model["discount"]
    results: List[Fraction] = []
    for rate in (discount.low, discount.high):
        coefficients: Dict[str, Fraction] = {}
        for alternative in alternatives:
            sign = 1 if alternative == alternatives[0] else -1
            for assumption_id, coefficient in _coefficients(model, alternative, rate).items():
                coefficients[assumption_id] = sign * coefficient

        total = Fraction(0)
        for assumption_id, coefficient in coefficients.items():
            assumption = model["assumptions"][assumption_id]
            use_low = (goal == "min" and coefficient >= 0) or (
                goal == "max" and coefficient <= 0
            )
            total += coefficient * (assumption.low if use_low else assumption.high)
        results.append(total)
    return min(results), max(results)


def _alternative_range(model: Mapping[str, Any], alternative: str) -> Tuple[Fraction, Fraction]:
    # A one-element tuple has no negated second alternative.
    return _extreme_terms(model, (alternative,), "min")[0], _extreme_terms(
        model, (alternative,), "max"
    )[1]


def _pair_range(model: Mapping[str, Any], first: str, second: str) -> Tuple[Fraction, Fraction]:
    low, _ = _extreme_terms(model, (first, second), "min")
    _, high = _extreme_terms(model, (first, second), "max")
    return low, high


def _preferred(model: Mapping[str, Any], first: str, second: str, difference: Fraction) -> List[str]:
    if difference == 0:
        return [first, second]
    first_wins = (
        difference > 0
        if model["criterion"]["direction"] == "maximize"
        else difference < 0
    )
    return [first] if first_wins else [second]


def _changes_sign(low: Fraction, high: Fraction) -> bool:
    return (low < 0 < high) or (high < 0 < low) or (low == 0) != (high == 0)


def _discount_location(
    model: Mapping[str, Any], first: str, second: str, low_result: Fraction, high_result: Fraction
) -> Dict[str, Any]:
    discount = model["discount"]
    if low_result == 0:
        return {"kind": "exact", "at": _exact(discount.low)}
    if high_result == 0:
        return {"kind": "exact", "at": _exact(discount.high)}

    # With a one-year horizon the annuity is 1/(1+r), so the root is exact.
    if model["criterion"]["horizon"] == 1:
        a = model["by_alternative"][first]
        b = model["by_alternative"][second]
        delta_initial = a["initial_cost"].nominal - b["initial_cost"].nominal
        delta_annual = (
            a["annual_benefit"].nominal
            - a["annual_cost"].nominal
            - b["annual_benefit"].nominal
            + b["annual_cost"].nominal
        )
        if delta_annual:
            target = (
                delta_initial / delta_annual
                if model["criterion"]["metric"] == "net_present_value"
                else -delta_initial / delta_annual
            )
            if target > 0:
                root = 1 / target - 1
                if discount.low < root < discount.high:
                    return {"kind": "exact", "at": _exact(root)}

    # General integer horizons can have an irrational algebraic root.  Return a
    # rigorous sign bracket; a midpoint would falsely look like an exact root.
    low, high = discount.low, discount.high
    f_low = low_result
    for _ in range(24):
        middle = (low + high) / 2
        f_middle = _pair_difference(model, first, second, middle)
        if f_middle == 0:
            return {"kind": "exact", "at": _exact(middle)}
        if (f_middle < 0) == (f_low < 0):
            low, f_low = middle, f_middle
        else:
            high = middle
    return {
        "kind": "exact_sign_bracket",
        "between": [_exact(low), _exact(high)],
        "width": _exact(high - low),
        "bisection_steps": 24,
        "note": "No point estimate is claimed; both endpoints are exact and the root lies strictly between them.",
    }


def _one_way(model: Mapping[str, Any], assumption: Assumption) -> Dict[str, Any]:
    discount = model["discount"]
    is_discount = assumption.kind == "discount_rate"
    low_rate = assumption.low if is_discount else discount.nominal
    high_rate = assumption.high if is_discount else discount.nominal
    low_override = {assumption.id: assumption.low}
    high_override = {assumption.id: assumption.high}
    entry: Dict[str, Any] = {
        "assumption_id": assumption.id,
        "unit": assumption.unit,
        "low": _exact(assumption.low),
        "nominal": _exact(assumption.nominal),
        "high": _exact(assumption.high),
        "leaders_at_low": _leaders(model, low_rate, low_override),
        "leaders_at_high": _leaders(model, high_rate, high_override),
        "basis": "one-way; every other assumption fixed at its nominal value",
        "breakpoints": [],
    }
    for first_index, first in enumerate(model["alternatives"]):
        for second in model["alternatives"][first_index + 1 :]:
            if is_discount:
                low_difference = _pair_difference(model, first, second, assumption.low)
                high_difference = _pair_difference(model, first, second, assumption.high)
                if not _changes_sign(low_difference, high_difference):
                    continue
                location = _discount_location(
                    model, first, second, low_difference, high_difference
                )
            else:
                nominal_rate = discount.nominal
                nominal_difference = _pair_difference(model, first, second, nominal_rate)
                low_difference = _pair_difference(
                    model, first, second, nominal_rate, low_override
                )
                high_difference = _pair_difference(
                    model, first, second, nominal_rate, high_override
                )
                if not _changes_sign(low_difference, high_difference):
                    continue
                # Difference is affine in a non-rate assumption.  Recover its
                # exact coefficient from the two endpoint evaluations.
                coefficient = (high_difference - low_difference) / (
                    assumption.high - assumption.low
                )
                root = assumption.low - low_difference / coefficient
                location = {"kind": "exact", "at": _exact(root)}
            entry["breakpoints"].append(
                {
                    "alternatives": [first, second],
                    "preferred_at_low": _preferred(model, first, second, low_difference),
                    "preferred_at_high": _preferred(model, first, second, high_difference),
                    **location,
                }
            )
    return entry


def _location_text(breakpoint: Mapping[str, Any]) -> str:
    if "at" in breakpoint:
        return f"at {breakpoint['at']}"
    return f"between {breakpoint['between'][0]} and {breakpoint['between'][1]}"


def _question(model: Mapping[str, Any], sensitivity: List[Dict[str, Any]]) -> str:
    changing = [
        item
        for item in sensitivity
        if item["breakpoints"] and item["leaders_at_low"] != item["leaders_at_high"]
    ]
    candidates = changing or [item for item in sensitivity if item["breakpoints"]]
    if candidates:
        item = candidates[0]
        breakpoint = item["breakpoints"][0]
        pair = " and ".join(repr(a) for a in breakpoint["alternatives"])
        return (
            f"Can you narrow {item['assumption_id']!r} with a dated active source? "
            f"The one-way preference between {pair} changes {_location_text(breakpoint)} "
            f"{item['unit']}; the present bounds do not support a robust unique choice."
        )
    if len(_leaders(model, model["discount"].nominal)) > 1:
        return "Which additional authorized cost/benefit criterion or constraint should break the exact nominal tie?"
    return (
        "Which joint bounds or correlations connect the uncertain assumptions? "
        "Simultaneous uncertainty leaves more than one admissible preference even without a one-way leader change."
    )


def analyze_decision(payload: Any) -> Dict[str, Any]:
    """Return an exact bounded sensitivity proposal and auditable decision trace.

    ``OK`` means only that the supplied local model was computed successfully;
    it is not production, technical, financial, or OWNER approval.  ``UNKNOWN``
    means that a required fact, unit, date, source, or bound is not admissible.
    """

    try:
        model = _validate(payload)
    except _InputProblem as problem:
        return _unknown(problem.issue)

    criterion = model["criterion"]
    discount = model["discount"]
    alternatives = model["alternatives"]
    nominal_values = {
        alternative: _value(model, alternative, discount.nominal)
        for alternative in alternatives
    }
    ranges = {
        alternative: _alternative_range(model, alternative)
        for alternative in alternatives
    }
    pairwise: List[Dict[str, Any]] = []
    pair_ranges: Dict[Tuple[str, str], Tuple[Fraction, Fraction]] = {}
    for first_index, first in enumerate(alternatives):
        for second in alternatives[first_index + 1 :]:
            low, high = _pair_range(model, first, second)
            pair_ranges[(first, second)] = (low, high)
            preferred = None
            if criterion["direction"] == "maximize" and low > 0:
                preferred = first
            elif criterion["direction"] == "minimize" and high < 0:
                preferred = first
            elif criterion["direction"] == "maximize" and high < 0:
                preferred = second
            elif criterion["direction"] == "minimize" and low > 0:
                preferred = second
            pairwise.append(
                {
                    "difference": f"{first} - {second}",
                    "alternatives": [first, second],
                    "low": _exact(low),
                    "high": _exact(high),
                    "strictly_preferred_over_all_bounds": preferred,
                }
            )

    def dominates(first: str, second: str) -> bool:
        if (first, second) in pair_ranges:
            difference_low, difference_high = pair_ranges[(first, second)]
        else:
            reverse_low, reverse_high = pair_ranges[(second, first)]
            difference_low, difference_high = -reverse_high, -reverse_low
        return (
            difference_low > 0
            if criterion["direction"] == "maximize"
            else difference_high < 0
        )

    robust = [
        alternative
        for alternative in alternatives
        if all(
            other == alternative or dominates(alternative, other)
            for other in alternatives
        )
    ]
    undominated = [
        alternative
        for alternative in alternatives
        if not any(other != alternative and dominates(other, alternative) for other in alternatives)
    ]
    sensitivity = [
        _one_way(model, model["assumptions"][assumption_id])
        for assumption_id in model["order"]
    ]

    if len(robust) == 1:
        winner = robust[0]
        margins: List[Tuple[Fraction, str]] = []
        for other in alternatives:
            if other == winner:
                continue
            if (winner, other) in pair_ranges:
                low, high = pair_ranges[(winner, other)]
            else:
                reverse_low, reverse_high = pair_ranges[(other, winner)]
                low, high = -reverse_high, -reverse_low
            margin = low if criterion["direction"] == "maximize" else -high
            margins.append((margin, other))
        minimum_margin, against = min(margins)
        proposal: Dict[str, Any] = {
            "kind": "PREFER_ALTERNATIVE",
            "alternative_id": winner,
            "basis": "Strictly better than every other alternative over all supplied bounds, using shared-rate pairwise arithmetic.",
            "minimum_margin": {
                "against": against,
                "value": _exact(minimum_margin),
                "unit": criterion["unit"],
            },
            "question": None,
        }
    else:
        proposal = {
            "kind": "NO_ROBUST_WINNER",
            "alternative_id": None,
            "candidate_alternatives": undominated,
            "question": _question(model, sensitivity),
        }

    limitations = [
        "Proposal only: no external action, commitment, purchase, deployment, or model call is performed.",
        "Results cover only the stated alternatives, bounds, common horizon, year-end annual flows, and base-date prices.",
        "One-way breakpoints hold all other assumptions at nominal; they are not proofs under simultaneous variation.",
        "Unsupplied correlations, taxes, residual values, risk premiums, distributional effects, and non-monetized impacts remain UNKNOWN.",
        "Exact arithmetic does not make uncertain source estimates certain; no probability or confidence level is inferred.",
    ]
    return {
        "schema": SCHEMA,
        "scope": "LOCAL_CANDIDATE_ARITHMETIC_ONLY",
        "status": "OK",
        "criterion": criterion,
        "precision": {
            "arithmetic": "exact_rational",
            "serialization": "terminating_decimal_or_exact_fraction",
            "discount_roots": "exact_when_closed_form_otherwise_exact_sign_bracket",
            "probabilities": "NOT_INFERRED",
        },
        "nominal": {
            "values": {key: _exact(value) for key, value in nominal_values.items()},
            "leaders": _leaders(model, discount.nominal),
            "unit": criterion["unit"],
        },
        "bounded_values": {
            alternative: {
                "low": _exact(bounds[0]),
                "high": _exact(bounds[1]),
                "unit": criterion["unit"],
            }
            for alternative, bounds in ranges.items()
        },
        "pairwise": pairwise,
        "sensitivity": sensitivity,
        "proposal": proposal,
        "decision_trace": [
            {"step": "input_admission", "result": "PASS", "sources": "active_and_dated"},
            {
                "step": "nominal_criterion",
                "result": {key: _exact(value) for key, value in nominal_values.items()},
            },
            {
                "step": "bounded_pairwise_comparison",
                "result": "robust_unique" if len(robust) == 1 else "no_robust_unique",
            },
            {"step": "proposal", "result": proposal["kind"]},
        ],
        "limitations": limitations,
    }
