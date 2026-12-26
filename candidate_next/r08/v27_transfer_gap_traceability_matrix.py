"""Deterministic transfer-gap traceability for F01--F15 (DEV candidate, R08).

The builder turns caller-supplied gap rows into a complete, canonical matrix.
It validates traceability only; it neither executes the cited evaluations nor
claims product qualification.  The integration target
``docs/architecture/transfer_gap_matrix.md`` is absent at the base revision,
so the schema is deliberately self-contained and grounded in
``docs/oracle/reuse/CAPABILITES.md``.

Each row names one distinct residual gap and must contain:

* ``function_id`` (F01--F15), ``gap_id`` and non-empty ``source_refs``,
  including the matching ``PRODUCT:Fxx`` reference;
* ``owner_role``, ``tier``, ``tier_rationale`` and ``residual_gap_status``;
* at least one ``evaluation_baseline`` or ``acceptance_fixture`` link.

Every traceability link must cite non-empty negative acceptance evidence.  A
link marked ``NEW`` that reuses a mission in ``covered_missions`` must also name
the row's gap as ``distinct_gap``; a gap explicitly registered as covered by
that mission cannot be presented as distinct.

``covered_missions`` may be an iterable of mission IDs or a mapping.  Mapping
values are either iterables of covered gap IDs or mappings with a
``covered_gaps`` member.  An empty covered-gap list means that no gap IDs were
supplied, not that the mission has no coverage.

The module is stdlib-only, has no I/O or external effects, does not mutate its
inputs, and binds the normalized result with SHA-256.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping
from typing import Any

SCHEMA = "jarvis.r08.transfer_gap_traceability/1"
CATALOGUE_SOURCE = "docs/oracle/reuse/CAPABILITES.md"
SOURCE_REFS = ("PRODUCT:F01", CATALOGUE_SOURCE)

FUNCTION_IDS = tuple(f"F{number:02d}" for number in range(1, 16))
FUNCTION_NAMES = {
    "F01": "Canonical mandate, roles, skills and project context",
    "F02": "Queue, dependencies, dispatch, recovery and idempotence",
    "F03": "Delegation, review, STOP and escalation",
    "F04": "Interchangeable local inference",
    "F05": "Optional free remote APIs",
    "F06": "Multi-engine search",
    "F07": "Page reading and citations",
    "F08": "Interactive browsing, screenshots and forms",
    "F09": "Site and JavaScript crawling",
    "F10": "Structured PDF/documents and OCR",
    "F11": "DOCX/XLSX and simple image creation",
    "F12": "Tabular analysis and calculation",
    "F13": "Development, diff, tests and Git",
    "F14": "GitHub reading and targeted pull requests",
    "F15": "Business MCP tools",
}

LINK_EVALUATION_BASELINE = "evaluation_baseline"
LINK_ACCEPTANCE_FIXTURE = "acceptance_fixture"
LINK_KINDS = (LINK_EVALUATION_BASELINE, LINK_ACCEPTANCE_FIXTURE)
EVIDENCE_EXISTING = "EXISTING"
EVIDENCE_NEW = "NEW"
EVIDENCE_STATUSES = (EVIDENCE_EXISTING, EVIDENCE_NEW)

ERROR_INVALID_INPUT = "INVALID_INPUT"
ERROR_UNKNOWN_FUNCTION = "UNKNOWN_FUNCTION"
ERROR_DUPLICATE_FUNCTION = "DUPLICATE_FUNCTION"
ERROR_MISSING_FUNCTION = "MISSING_UNCOVERED_FUNCTION"
ERROR_UNEXPECTED_FUNCTION = "FUNCTION_NOT_UNCOVERED"
ERROR_REQUIRED_FIELD = "REQUIRED_FIELD"
ERROR_INVALID_SOURCE_REFS = "INVALID_SOURCE_REFS"
ERROR_MISSING_PRODUCT_REF = "MISSING_PRODUCT_SOURCE_REF"
ERROR_DUPLICATE_GAP = "DUPLICATE_GAP"
ERROR_INVALID_LINK = "INVALID_TRACEABILITY_LINK"
ERROR_LINK_REQUIRED = "TRACEABILITY_LINK_REQUIRED"
ERROR_DUPLICATE_LINK = "DUPLICATE_TRACEABILITY_LINK"
ERROR_NEGATIVE_REQUIRED = "NEGATIVE_ACCEPTANCE_REQUIRED"
ERROR_INVALID_NEGATIVE = "INVALID_NEGATIVE_ACCEPTANCE"
ERROR_INVALID_COVERED = "INVALID_COVERED_MISSIONS"
ERROR_DISTINCT_GAP_REQUIRED = "COVERED_MISSION_DISTINCT_GAP_REQUIRED"
ERROR_DISTINCT_GAP_MISMATCH = "DISTINCT_GAP_ROW_MISMATCH"
ERROR_GAP_ALREADY_COVERED = "DISTINCT_GAP_ALREADY_COVERED"


class MatrixValidationError(ValueError):
    """A fail-closed input refusal with a stable code and precise path."""

    def __init__(self, code: str, path: str, detail: str):
        super().__init__(f"{code} at {path}: {detail}")
        self.code = code
        self.path = path
        self.detail = detail


# A descriptive alias for consumers that use the domain name in error handling.
TraceabilityError = MatrixValidationError


def _fail(code: str, path: str, detail: str) -> None:
    raise MatrixValidationError(code, path, detail)


def _items(value: Any, code: str, path: str, label: str) -> list[Any]:
    if (
        isinstance(value, (str, bytes, bytearray, Mapping))
        or not isinstance(value, Iterable)
    ):
        _fail(code, path, f"{label} must be a non-string iterable")
    return list(value)


def _text(value: Any, path: str, label: str, code: str = ERROR_REQUIRED_FIELD) -> str:
    if not isinstance(value, str) or not value.strip():
        _fail(code, path, f"{label} must be a non-empty string")
    return value.strip()


def _text_set(
    value: Any,
    path: str,
    label: str,
    *,
    code: str,
    allow_empty: bool = False,
) -> list[str]:
    raw = _items(value, code, path, label)
    normalized: set[str] = set()
    for index, item in enumerate(raw):
        text = _text(item, f"{path}[{index}]", f"{label} entry", code)
        if text in normalized:
            _fail(code, f"{path}[{index}]", f"duplicate {label} entry {text!r}")
        normalized.add(text)
    if not normalized and not allow_empty:
        _fail(code, path, f"{label} must not be empty")
    return sorted(normalized)


def _normalize_uncovered(value: Any) -> list[str]:
    raw = _items(
        value,
        ERROR_INVALID_INPUT,
        "$.uncovered_functions",
        "uncovered_functions",
    )
    result: set[str] = set()
    for index, item in enumerate(raw):
        path = f"$.uncovered_functions[{index}]"
        function_id = _text(item, path, "function ID", ERROR_INVALID_INPUT)
        if function_id not in FUNCTION_IDS:
            _fail(ERROR_UNKNOWN_FUNCTION, path, f"unsupported function {function_id!r}")
        if function_id in result:
            _fail(ERROR_DUPLICATE_FUNCTION, path, f"duplicate function {function_id}")
        result.add(function_id)
    return sorted(result)


def _normalize_covered_missions(value: Any) -> dict[str, list[str]]:
    if value is None:
        return {}
    covered: dict[str, list[str]] = {}
    if isinstance(value, Mapping):
        entries = list(value.items())
    else:
        raw = _items(value, ERROR_INVALID_COVERED, "$.covered_missions", "covered_missions")
        entries = [(mission_id, None) for mission_id in raw]

    for index, (raw_mission_id, raw_gaps) in enumerate(entries):
        path = f"$.covered_missions[{index}]"
        mission_id = _text(raw_mission_id, path, "mission ID", ERROR_INVALID_COVERED)
        if mission_id in covered:
            _fail(ERROR_INVALID_COVERED, path, f"duplicate mission {mission_id!r}")
        if isinstance(raw_gaps, Mapping):
            if "covered_gaps" not in raw_gaps:
                _fail(
                    ERROR_INVALID_COVERED,
                    path,
                    "covered mission mapping must contain covered_gaps",
                )
            raw_gaps = raw_gaps["covered_gaps"]
        if raw_gaps is None:
            gaps: list[str] = []
        else:
            gaps = _text_set(
                raw_gaps,
                f"{path}.covered_gaps",
                "covered gap IDs",
                code=ERROR_INVALID_COVERED,
                allow_empty=True,
            )
        covered[mission_id] = gaps
    return {mission_id: covered[mission_id] for mission_id in sorted(covered)}


def _normalize_negative_evidence(value: Any, path: str) -> list[dict[str, str]]:
    raw = _items(
        value,
        ERROR_NEGATIVE_REQUIRED,
        path,
        "negative_acceptance",
    )
    if not raw:
        _fail(ERROR_NEGATIVE_REQUIRED, path, "negative acceptance evidence must not be empty")
    normalized: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for index, item in enumerate(raw):
        item_path = f"{path}[{index}]"
        if not isinstance(item, Mapping):
            _fail(ERROR_INVALID_NEGATIVE, item_path, "negative evidence must be a mapping")
        ref = _text(
            item.get("ref"),
            f"{item_path}.ref",
            "negative evidence ref",
            ERROR_INVALID_NEGATIVE,
        )
        expected = _text(
            item.get("expected_failure"),
            f"{item_path}.expected_failure",
            "expected failure",
            ERROR_INVALID_NEGATIVE,
        )
        key = (ref, expected)
        if key in seen:
            _fail(ERROR_INVALID_NEGATIVE, item_path, "duplicate negative evidence record")
        seen.add(key)
        normalized.append({"ref": ref, "expected_failure": expected})
    return sorted(normalized, key=lambda item: (item["ref"], item["expected_failure"]))


def _normalize_link(
    value: Any,
    path: str,
    row_gap_id: str,
    covered_missions: Mapping[str, list[str]],
) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        _fail(ERROR_INVALID_LINK, path, "traceability link must be a mapping")
    link_id = _text(value.get("link_id"), f"{path}.link_id", "link ID", ERROR_INVALID_LINK)
    kind = _text(value.get("kind"), f"{path}.kind", "link kind", ERROR_INVALID_LINK)
    if kind not in LINK_KINDS:
        _fail(ERROR_INVALID_LINK, f"{path}.kind", f"unsupported link kind {kind!r}")
    ref = _text(value.get("ref"), f"{path}.ref", "link ref", ERROR_INVALID_LINK)

    raw_mission = value.get("mission_id")
    mission_id = (
        None
        if raw_mission is None
        else _text(raw_mission, f"{path}.mission_id", "mission ID", ERROR_INVALID_LINK)
    )
    status = _text(
        value.get("evidence_status"),
        f"{path}.evidence_status",
        "evidence status",
        ERROR_INVALID_LINK,
    )
    if status not in EVIDENCE_STATUSES:
        _fail(
            ERROR_INVALID_LINK,
            f"{path}.evidence_status",
            f"unsupported evidence status {status!r}",
        )
    raw_distinct_gap = value.get("distinct_gap")
    distinct_gap = (
        None
        if raw_distinct_gap is None
        else _text(
            raw_distinct_gap,
            f"{path}.distinct_gap",
            "distinct gap",
            ERROR_INVALID_LINK,
        )
    )
    negative = _normalize_negative_evidence(
        value.get("negative_acceptance"),
        f"{path}.negative_acceptance",
    )

    if mission_id in covered_missions and status == EVIDENCE_NEW:
        if distinct_gap is None:
            _fail(
                ERROR_DISTINCT_GAP_REQUIRED,
                f"{path}.distinct_gap",
                f"new evidence from covered mission {mission_id!r} needs a distinct gap",
            )
        if distinct_gap != row_gap_id:
            _fail(
                ERROR_DISTINCT_GAP_MISMATCH,
                f"{path}.distinct_gap",
                f"distinct gap {distinct_gap!r} does not match row gap {row_gap_id!r}",
            )
        if distinct_gap in covered_missions[mission_id]:
            _fail(
                ERROR_GAP_ALREADY_COVERED,
                f"{path}.distinct_gap",
                f"gap {distinct_gap!r} is already covered by mission {mission_id!r}",
            )

    return {
        "link_id": link_id,
        "kind": kind,
        "ref": ref,
        "mission_id": mission_id,
        "evidence_status": status,
        "distinct_gap": distinct_gap,
        "negative_acceptance": negative,
    }


def _normalize_row(
    value: Any,
    index: int,
    uncovered: set[str],
    covered_missions: Mapping[str, list[str]],
) -> dict[str, Any]:
    path = f"$.rows[{index}]"
    if not isinstance(value, Mapping):
        _fail(ERROR_INVALID_INPUT, path, "row must be a mapping")
    function_id = _text(value.get("function_id"), f"{path}.function_id", "function ID")
    if function_id not in FUNCTION_IDS:
        _fail(
            ERROR_UNKNOWN_FUNCTION,
            f"{path}.function_id",
            f"unsupported function {function_id!r}",
        )
    if function_id not in uncovered:
        _fail(
            ERROR_UNEXPECTED_FUNCTION,
            f"{path}.function_id",
            f"function {function_id} was not declared uncovered",
        )
    gap_id = _text(value.get("gap_id"), f"{path}.gap_id", "gap ID")
    source_refs = _text_set(
        value.get("source_refs"),
        f"{path}.source_refs",
        "source refs",
        code=ERROR_INVALID_SOURCE_REFS,
    )
    product_ref = f"PRODUCT:{function_id}"
    if product_ref not in source_refs:
        _fail(
            ERROR_MISSING_PRODUCT_REF,
            f"{path}.source_refs",
            f"row must cite {product_ref}",
        )

    owner_role = _text(value.get("owner_role"), f"{path}.owner_role", "owner role")
    tier = _text(value.get("tier"), f"{path}.tier", "evaluation tier")
    tier_rationale = _text(
        value.get("tier_rationale"),
        f"{path}.tier_rationale",
        "tier rationale",
    )
    residual_status = _text(
        value.get("residual_gap_status"),
        f"{path}.residual_gap_status",
        "residual gap status",
    )

    links_path = f"{path}.traceability_links"
    raw_links = _items(
        value.get("traceability_links"),
        ERROR_LINK_REQUIRED,
        links_path,
        "traceability_links",
    )
    if not raw_links:
        _fail(ERROR_LINK_REQUIRED, links_path, "at least one traceability link is required")
    links: list[dict[str, Any]] = []
    link_ids: set[str] = set()
    for link_index, raw_link in enumerate(raw_links):
        link = _normalize_link(
            raw_link,
            f"{links_path}[{link_index}]",
            gap_id,
            covered_missions,
        )
        if link["link_id"] in link_ids:
            _fail(
                ERROR_DUPLICATE_LINK,
                f"{links_path}[{link_index}].link_id",
                f"duplicate link ID {link['link_id']!r} in row",
            )
        link_ids.add(link["link_id"])
        links.append(link)
    links.sort(key=lambda item: item["link_id"])

    return {
        "function_id": function_id,
        "function_name": FUNCTION_NAMES[function_id],
        "gap_id": gap_id,
        "source_refs": source_refs,
        "owner_role": owner_role,
        "tier": tier,
        "tier_rationale": tier_rationale,
        "residual_gap_status": residual_status,
        "traceability_links": links,
    }


def _canonical(payload: Mapping[str, Any]) -> str:
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def matrix_digest(matrix_without_digest: Mapping[str, Any]) -> str:
    """Return the canonical SHA-256 of a matrix projection without its digest."""
    if not isinstance(matrix_without_digest, Mapping):
        _fail(ERROR_INVALID_INPUT, "$", "matrix projection must be a mapping")
    if "matrix_sha256" in matrix_without_digest:
        _fail(ERROR_INVALID_INPUT, "$.matrix_sha256", "digest input must not already carry a digest")
    return hashlib.sha256(_canonical(matrix_without_digest).encode("utf-8")).hexdigest()


def build_transfer_gap_matrix(
    rows: Any,
    *,
    uncovered_functions: Any = FUNCTION_IDS,
    covered_missions: Any = None,
) -> dict[str, Any]:
    """Validate and normalize a complete transfer-gap traceability matrix.

    The default scope is all F01--F15 functions.  Every explicitly uncovered
    function needs at least one row, and rows outside that declared scope are
    rejected.  Multiple rows per function are supported for independent gaps.
    Validation errors raise :class:`MatrixValidationError`; no partial matrix is
    returned.
    """
    uncovered_list = _normalize_uncovered(uncovered_functions)
    uncovered = set(uncovered_list)
    covered = _normalize_covered_missions(covered_missions)
    raw_rows = _items(rows, ERROR_INVALID_INPUT, "$.rows", "rows")

    normalized_rows: list[dict[str, Any]] = []
    seen_gaps: set[str] = set()
    for index, raw_row in enumerate(raw_rows):
        row = _normalize_row(raw_row, index, uncovered, covered)
        if row["gap_id"] in seen_gaps:
            _fail(
                ERROR_DUPLICATE_GAP,
                f"$.rows[{index}].gap_id",
                f"duplicate gap ID {row['gap_id']!r}",
            )
        seen_gaps.add(row["gap_id"])
        normalized_rows.append(row)

    coverage: dict[str, list[str]] = {function_id: [] for function_id in uncovered_list}
    for row in normalized_rows:
        coverage[row["function_id"]].append(row["gap_id"])
    missing = [function_id for function_id in uncovered_list if not coverage[function_id]]
    if missing:
        _fail(
            ERROR_MISSING_FUNCTION,
            "$.rows",
            "uncovered functions without a gap row: " + ", ".join(missing),
        )

    normalized_rows.sort(key=lambda item: (item["function_id"], item["gap_id"]))
    for function_id in coverage:
        coverage[function_id].sort()
    matrix: dict[str, Any] = {
        "schema": SCHEMA,
        "scope": "local traceability validation only; not product qualification",
        "source_refs": list(SOURCE_REFS),
        "uncovered_functions": uncovered_list,
        "covered_missions": covered,
        "coverage": coverage,
        "rows": normalized_rows,
        "complete": True,
        "summary": {
            "uncovered_function_count": len(uncovered_list),
            "covered_function_count": sum(bool(gaps) for gaps in coverage.values()),
            "row_count": len(normalized_rows),
            "traceability_link_count": sum(
                len(row["traceability_links"]) for row in normalized_rows
            ),
            "negative_acceptance_count": sum(
                len(link["negative_acceptance"])
                for row in normalized_rows
                for link in row["traceability_links"]
            ),
        },
    }
    matrix["matrix_sha256"] = matrix_digest(matrix)
    return matrix


# Concise consumer alias; the explicit name remains the canonical API.
build_matrix = build_transfer_gap_matrix


__all__ = [
    "EVIDENCE_EXISTING",
    "EVIDENCE_NEW",
    "FUNCTION_IDS",
    "FUNCTION_NAMES",
    "LINK_ACCEPTANCE_FIXTURE",
    "LINK_EVALUATION_BASELINE",
    "MatrixValidationError",
    "TraceabilityError",
    "build_matrix",
    "build_transfer_gap_matrix",
    "matrix_digest",
]
