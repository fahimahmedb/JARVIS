"""M04 B44: deterministic CSV document evidence projection with row/cell locators.

Pure and bounded: the only input is authorized supplied text already held in
memory. No file is opened, no network is touched, no formula or script is ever
executed or evaluated. Every emitted value is a typed cell (str or Decimal)
carried by a SourceRef (grant + input digest) and a row/cell locator.

Scope is deliberately narrow and distinct from its neighbours:
  * B23 document projection routes prose statements, not table cells;
  * B24 calculation adapter evaluates approved arithmetic, this never computes;
  * B37 export writes artifacts, this only projects in memory.

A projection is all-or-nothing: it either emits typed values, or emits explicit
issues (with codes) and no values at all. Contract misuse of the call itself
(wrong types) raises ProjectionRefusal; document content problems never raise,
they are reported as issues.

Source SFD: PRODUCT:F10, PRODUCT:F12, PRODUCT:F15, INT:INT03.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import csv
import hashlib
import io
import re

__all__ = [
    "TEXT",
    "DECIMAL",
    "MAX_TEXT_BYTES",
    "MAX_ROWS",
    "MAX_COLUMNS",
    "MAX_CELL_CHARS",
    "Column",
    "SourceRef",
    "CellLocator",
    "ProjectedValue",
    "Issue",
    "ProjectionResult",
    "ProjectionRefusal",
    "project",
    "digest_text",
]

# Column kinds ("decimal units" are plain base-10 literals, typed as Decimal).
TEXT = "text"
DECIMAL = "decimal"
_KINDS = (TEXT, DECIMAL)

# Bounds: the parser stays small and deterministic on hostile input.
MAX_TEXT_BYTES = 65536
MAX_ROWS = 1000
MAX_COLUMNS = 64
MAX_CELL_CHARS = 1024

# Plain decimal literal only: no exponent, no grouping, no NaN/Infinity words.
_DECIMAL_RE = re.compile(r"[+-]?(\d+(\.\d*)?|\.\d+)")
_NON_FINITE_RE = re.compile(r"[+-]?(nan|inf|infinity)", re.IGNORECASE)

# Leading characters that spreadsheet software may treat as a formula. Here
# they only mark the cell as formula-like: the text stays inert and literal.
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

_DIGEST_RE = re.compile(r"[0-9a-f]{64}")


class ProjectionRefusal(Exception):
    """Raised only for call contract misuse, never for document content."""


@dataclass(frozen=True)
class Column:
    """Strict schema entry: exact name plus a typed kind."""

    name: str
    kind: str = TEXT


@dataclass(frozen=True)
class SourceRef:
    """Authorized source pointer: grant reference and declared input digest."""

    grant: str
    digest: str
    name: str = ""


@dataclass(frozen=True)
class CellLocator:
    """Row/cell locator inside the supplied text.

    ``row`` is the 1-based CSV record index (header record = 1, first data
    record = 2); ``column`` is the 1-based column index in the header record.
    """

    row: int
    column: int

    @property
    def ref(self) -> str:
        return f"R{self.row}C{self.column}"

    def __str__(self) -> str:  # pragma: no cover - cosmetic
        return self.ref


@dataclass(frozen=True)
class ProjectedValue:
    """One typed cell value, self-contained as evidence."""

    source: SourceRef
    locator: CellLocator
    column: str
    raw: str
    value: object  # str for TEXT, Decimal for DECIMAL
    formula_like: bool = False


@dataclass(frozen=True)
class Issue:
    """Explicit rejection detail; no value is emitted alongside issues."""

    code: str
    message: str
    locator: CellLocator | None = None


@dataclass(frozen=True)
class ProjectionResult:
    """All-or-nothing projection outcome."""

    source: SourceRef
    input_sha256: str
    columns: tuple
    data_rows: int
    values: tuple
    issues: tuple

    @property
    def accepted(self) -> bool:
        return not self.issues

    @property
    def issue_codes(self) -> tuple:
        return tuple(issue.code for issue in self.issues)

    def at(self, row: int, column: int) -> ProjectedValue | None:
        """Return the projected value at a row/cell locator, else None."""
        for value in self.values:
            if value.locator.row == row and value.locator.column == column:
                return value
        return None


def digest_text(text: str) -> str:
    """SHA-256 of the supplied text bytes (UTF-8), lower-case hex."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _normalize(name: str) -> str:
    return " ".join(name.split()).casefold()


def _check_types(text, schema, source) -> tuple:
    if not isinstance(text, str):
        raise ProjectionRefusal("TEXT_MUST_BE_STR")
    if isinstance(source, (str, bytes)) or not isinstance(source, SourceRef):
        raise ProjectionRefusal("SOURCE_MUST_BE_SOURCE_REF")
    columns = tuple(schema)
    for column in columns:
        if not isinstance(column, Column):
            raise ProjectionRefusal("SCHEMA_MUST_CONTAIN_COLUMN")
    return columns


def _source_issues(text: str, source: SourceRef) -> list:
    issues = []
    if not source.grant or not source.grant.strip():
        issues.append(Issue("MISSING_SOURCE_GRANT", "source grant reference is required"))
    if not source.digest or not source.digest.strip():
        issues.append(Issue("MISSING_SOURCE_DIGEST", "declared input digest is required"))
    elif not _DIGEST_RE.fullmatch(source.digest.strip()):
        issues.append(Issue("INVALID_SOURCE_DIGEST", "declared input digest is not sha256 hex"))
    else:
        computed = digest_text(text)
        if source.digest.strip() != computed:
            issues.append(
                Issue(
                    "SOURCE_DIGEST_MISMATCH",
                    f"declared digest {source.digest.strip()} != computed {computed}",
                )
            )
    return issues


def _schema_issues(columns: tuple) -> list:
    issues = []
    if not columns:
        issues.append(Issue("SCHEMA_EMPTY", "at least one column is required"))
        return issues
    seen = {}
    for index, column in enumerate(columns, start=1):
        locator = CellLocator(1, index)
        if not column.name or not column.name.strip():
            issues.append(Issue("SCHEMA_INVALID", "column name is empty", locator))
            continue
        if column.kind not in _KINDS:
            issues.append(
                Issue("SCHEMA_INVALID", f"column {column.name!r} has unknown kind {column.kind!r}", locator)
            )
            continue
        key = _normalize(column.name)
        if key in seen:
            # Two schema columns cannot resolve to one header column.
            issues.append(
                Issue(
                    "SCHEMA_AMBIGUOUS",
                    f"schema columns {seen[key]!r} and {column.name!r} are ambiguous",
                    locator,
                )
            )
        else:
            seen[key] = column.name
    return issues


def _header_issues(header: list) -> list:
    issues = []
    if len(header) > MAX_COLUMNS:
        issues.append(
            Issue("COLUMN_LIMIT", f"header has {len(header)} columns, bound is {MAX_COLUMNS}")
        )
    for index, raw in enumerate(header, start=1):
        locator = CellLocator(1, index)
        if len(raw) > MAX_CELL_CHARS:
            issues.append(
                Issue("CELL_LIMIT", f"header cell is {len(raw)} chars, bound is {MAX_CELL_CHARS}", locator)
            )
        if not raw.strip():
            issues.append(Issue("HEADER_EMPTY", "header cell is empty", locator))
    for index, raw in enumerate(header, start=1):
        if any(raw == other for other in header[: index - 1]):
            issues.append(
                Issue("HEADER_DUPLICATE", f"duplicate header {raw!r}", CellLocator(1, index))
            )
    return issues


def _mapping(columns: tuple, header: list):
    """Resolve each schema column to exactly one header column (strict schema)."""
    issues = []
    mapping = []
    used = set()
    considered = set()
    for column in columns:
        name = column.name.strip()
        exact = [i for i, raw in enumerate(header) if raw.strip() == name]
        if len(exact) == 1:
            index = exact[0]
            considered.update(exact)
        else:
            candidates = [i for i, raw in enumerate(header) if _normalize(raw) == _normalize(name)]
            considered.update(candidates)
            if not candidates:
                issues.append(
                    Issue(
                        "COLUMN_MISSING",
                        f"schema column {name!r} is absent from the header",
                        None,
                    )
                )
                continue
            if len(candidates) > 1:
                issues.append(
                    Issue(
                        "HEADER_AMBIGUOUS",
                        f"schema column {name!r} matches {len(candidates)} header columns",
                        CellLocator(1, candidates[0] + 1),
                    )
                )
                continue
            index = candidates[0]
        if index in used:
            issues.append(
                Issue(
                    "HEADER_AMBIGUOUS",
                    "header column matched by more than one schema column",
                    CellLocator(1, index + 1),
                )
            )
            continue
        used.add(index)
        mapping.append((column, index))
    for index in range(len(header)):
        if index not in used and index not in considered:
            issues.append(
                Issue(
                    "UNKNOWN_COLUMN",
                    f"header column {header[index]!r} is not in the strict schema",
                    CellLocator(1, index + 1),
                )
            )
    return mapping, issues


def _cell_value(column: Column, raw: str, locator: CellLocator):
    """Return (value, formula_like, issues) without any evaluation."""
    issues = []
    if len(raw) > MAX_CELL_CHARS:
        return None, False, [
            Issue("CELL_LIMIT", f"cell is {len(raw)} chars, bound is {MAX_CELL_CHARS}", locator)
        ]
    if column.kind == TEXT:
        formula_like = raw.startswith(FORMULA_PREFIXES)
        return raw, formula_like, issues
    stripped = raw.strip()
    if not stripped:
        return None, False, [Issue("MISSING_VALUE", f"decimal column {column.name!r} is empty", locator)]
    if not _DECIMAL_RE.fullmatch(stripped):
        if _NON_FINITE_RE.fullmatch(stripped):
            code, why = "NON_FINITE_NUMERIC", "non-finite numeric is refused"
        else:
            code, why = "NOT_A_DECIMAL", "not a plain decimal literal (never evaluated)"
        return None, False, [Issue(code, f"{why}: {raw!r}", locator)]
    value = Decimal(stripped)
    if not value.is_finite():
        return None, False, [
            Issue("NON_FINITE_NUMERIC", f"non-finite numeric is refused: {raw!r}", locator)
        ]
    return value, False, issues


def project(text, schema, source) -> ProjectionResult:
    """Project authorized supplied CSV text into typed, located cell evidence.

    Returns typed values with row/cell locators and the SourceRef when the
    document is clean, otherwise explicit issues and no values at all.
    Nothing is evaluated: formula-like text stays inert literal text.
    """
    columns = _check_types(text, schema, source)
    input_sha256 = digest_text(text)
    empty = ProjectionResult(source, input_sha256, tuple(c.name for c in columns), 0, (), ())

    issues = _source_issues(text, source)
    if issues:
        return ProjectionResult(source, input_sha256, empty.columns, 0, (), tuple(issues))

    issues = _schema_issues(columns)
    if issues:
        return ProjectionResult(source, input_sha256, empty.columns, 0, (), tuple(issues))

    encoded = text.encode("utf-8")
    if len(encoded) > MAX_TEXT_BYTES:
        return ProjectionResult(
            source,
            input_sha256,
            empty.columns,
            0,
            (),
            (Issue("INPUT_TOO_LARGE", f"input is {len(encoded)} bytes, bound is {MAX_TEXT_BYTES}"),),
        )
    if "\x00" in text:
        return ProjectionResult(
            source,
            input_sha256,
            empty.columns,
            0,
            (),
            (Issue("MALFORMED_CSV", "NUL byte in supplied text"),),
        )
    if not text.strip():
        return ProjectionResult(
            source,
            input_sha256,
            empty.columns,
            0,
            (),
            (Issue("EMPTY_INPUT", "supplied text is empty"),),
        )

    try:
        records = list(csv.reader(io.StringIO(text, newline=""), strict=True))
    except csv.Error as exc:
        return ProjectionResult(
            source,
            input_sha256,
            empty.columns,
            0,
            (),
            (Issue("MALFORMED_CSV", f"csv parse error: {exc}"),),
        )
    if not records:
        return ProjectionResult(
            source,
            input_sha256,
            empty.columns,
            0,
            (),
            (Issue("EMPTY_INPUT", "supplied text holds no record"),),
        )

    header = records[0]
    data_rows = max(len(records) - 1, 0)

    issues = _header_issues(header)
    if issues:
        return ProjectionResult(source, input_sha256, empty.columns, data_rows, (), tuple(issues))

    mapping, issues = _mapping(columns, header)
    if issues:
        return ProjectionResult(source, input_sha256, empty.columns, data_rows, (), tuple(issues))

    if data_rows > MAX_ROWS:
        return ProjectionResult(
            source,
            input_sha256,
            empty.columns,
            data_rows,
            (),
            (Issue("ROW_LIMIT", f"input has {data_rows} rows, bound is {MAX_ROWS}"),),
        )

    values = []
    row_issues = []
    for offset, record in enumerate(records[1:], start=2):
        if len(record) != len(header):
            row_issues.append(
                Issue(
                    "RAGGED_ROW",
                    f"row has {len(record)} cells, header has {len(header)}",
                    CellLocator(offset, 1),
                )
            )
            continue
        for column, index in mapping:
            locator = CellLocator(offset, index + 1)
            value, formula_like, cell_issues = _cell_value(column, record[index], locator)
            if cell_issues:
                row_issues.extend(cell_issues)
                continue
            values.append(
                ProjectedValue(
                    source=source,
                    locator=locator,
                    column=column.name,
                    raw=record[index],
                    value=value,
                    formula_like=formula_like,
                )
            )

    if row_issues:
        # All-or-nothing: explicit issues, no partial typed values.
        return ProjectionResult(source, input_sha256, empty.columns, data_rows, (), tuple(row_issues))
    return ProjectionResult(
        source, input_sha256, empty.columns, data_rows, tuple(values), ()
    )
