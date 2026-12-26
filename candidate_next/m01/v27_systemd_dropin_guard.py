"""V27-M01 systemd unit / drop-in / Also / OnFailure guard (DEV candidate, M01).

Pure-stdlib static analyzer for systemd unit files and their ``<unit>.d/*.conf``
drop-in overlays. Its job is to *block every Quant pull-in* hiding in unit
configuration while staying a read-only text analysis.

Nominal scope (SFD V27-M01):

* Parse unit files and drop-in overlays, including backslash line
  continuations, whitespace-separated multi-value lists and repeated
  directives (drop-in merge model: list directives accumulate, scalar
  directives are last-wins, an empty assignment resets).
* Flag unintended dependencies across ``Requires``, ``Wants``, ``BindsTo``,
  ``Upholds``, ``OnFailure``, ``OnSuccess`` and ``[Install] Also`` (plus the
  reverse enablement pair ``WantedBy``/``RequiredBy``) when a dependency is
  outside the caller's ``allowed_units`` set.

Negative scope (blocked / rejected):

* BLOCK backslash-continued multi-value pull-in lines (obfuscation vector for
  hidden pull-ins), drop-in overrides injecting forbidden (Quant) units or
  Exec pull-ins, forbidden unit names/paths in any scanned directive, and
  unsafe non-root-writable (or wrong-owner / symlinked) parent directories.
* REJECT malformed sections or lines and symlinked drop-in files (or drop-in
  directories) -- all without ever executing ``systemctl`` or any external
  command (:data:`SYSTEMCTL_EXECUTED` is ``False`` by construction; this
  module imports no ``subprocess`` and never spawns a process).

Guard-strict parsing notes (deliberately stricter than ``systemctl``):

* Full-line comments (``#`` / ``;``) are ignored even in the middle of a
  backslash continuation, so a comment cannot hide a continuation fragment
  (closes the ``tools/check_governance.py`` I4 blind spot). Comment *text* is
  never scanned for forbidden tokens.
* A trailing-backslash run continues the line when it has an odd number of
  backslashes (``\\`` is a literal backslash, not a continuation).
* Every assignment of every layer is scanned for forbidden tokens; a drop-in
  that clears a list (``Wants=``) cannot erase a base-unit violation.
* Case-insensitive ``.conf`` inside a drop-in directory counts as a drop-in
  (``systemd`` itself is case-sensitive there).

References: PRODUCT:F23 (isolated execution: refusal of file/egress/metadata
escape), PRODUCT:F25 (observability/recovery of native systemd/journald state).
DEV candidate only: local fixtures, no product/native qualification claim.
"""
from __future__ import annotations

import json
import os
import re
import stat
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Iterator, Sequence

SCHEMA = "jarvis.v27_systemd_dropin_guard/1"
SOURCE_REFS = ("PRODUCT:F23", "PRODUCT:F25")
# Static-analysis guarantee: this module never runs systemctl (or anything else).
SYSTEMCTL_EXECUTED = False

UNIT_SUFFIXES = frozenset({
    ".service", ".timer", ".socket", ".target", ".mount", ".automount",
    ".swap", ".path", ".slice",
})

# SFD V27-M01 nominal list: "Requires, Wants, BindsTo, Upholds, OnFailure,
# OnSuccess" and "[Install] Also".
DEPENDENCY_DIRECTIVES = frozenset({
    "Requires", "Wants", "BindsTo", "Upholds", "OnFailure", "OnSuccess",
})
INSTALL_ALSO_DIRECTIVES = frozenset({"Also"})
REVERSE_DEPENDENCY_DIRECTIVES = frozenset({"WantedBy", "RequiredBy"})
# Ordering/propagation references reused from the tools/check_governance.py
# anti-Quant guard (REUSE > BUILD): they can also pull or couple a unit.
REFERENCE_DIRECTIVES = frozenset({
    "After", "Before", "Requisite", "PartOf", "Conflicts",
    "JoinsNamespaceOf", "ConsistsOf", "PropagatesReloadTo",
    "ReloadPropagatedFrom",
})
EXEC_DIRECTIVES = frozenset({
    "ExecStart", "ExecStartPre", "ExecStartPost",
    "ExecStop", "ExecStopPost", "ExecReload", "ExecCondition",
})
PULLIN_DIRECTIVES = (
    DEPENDENCY_DIRECTIVES | INSTALL_ALSO_DIRECTIVES | REVERSE_DEPENDENCY_DIRECTIVES
)
SCANNED_DIRECTIVES = PULLIN_DIRECTIVES | REFERENCE_DIRECTIVES | EXEC_DIRECTIVES
# List-type settings that accumulate across assignments/drop-ins (systemd
# semantics): everything else is last-wins with empty-value reset.
ACCUMULATE_DIRECTIVES = PULLIN_DIRECTIVES | REFERENCE_DIRECTIVES | {"Environment"}

SEVERITY_BLOCK = "block"
SEVERITY_WARN = "warn"

CODE_FORBIDDEN_DEPENDENCY = "FORBIDDEN_DEPENDENCY"
CODE_FORBIDDEN_ALSO = "FORBIDDEN_ALSO_PULLIN"
CODE_FORBIDDEN_EXEC = "FORBIDDEN_EXEC"
CODE_FORBIDDEN_REFERENCE = "FORBIDDEN_REFERENCE"
CODE_FORBIDDEN_UNIT = "FORBIDDEN_UNIT_PRESENT"
CODE_UNEXPECTED_DEPENDENCY = "UNEXPECTED_DEPENDENCY"
CODE_CONTINUED_PULLIN = "CONTINUED_PULLIN"
CODE_UNSAFE_PARENT_DIR = "UNSAFE_PARENT_DIR"
CODE_UNSAFE_PARENT_OWNER = "UNSAFE_PARENT_OWNER"
CODE_UNSAFE_PARENT_SYMLINK = "UNSAFE_PARENT_SYMLINK"
CODE_UNEXPECTED_DROPIN_FILE = "UNEXPECTED_DROPIN_FILE"
CODE_SYMLINK_TREE_DIR = "SYMLINK_TREE_DIR"

REASON_MALFORMED_SECTION = "MALFORMED_SECTION"
REASON_MALFORMED_LINE = "MALFORMED_LINE"
REASON_DANGLING_CONTINUATION = "DANGLING_CONTINUATION"
REASON_SYMLINK_DROPIN = "SYMLINK_DROPIN"
REASON_SYMLINK_DROPIN_DIR = "SYMLINK_DROPIN_DIR"
REASON_UNEXPECTED_DROPIN_SUBDIR = "UNEXPECTED_DROPIN_SUBDIR"
REASON_UNREADABLE_FILE = "UNREADABLE_FILE"

VERDICT_PASS = "PASS"
VERDICT_WARN = "WARN"
VERDICT_BLOCK = "BLOCK"
VERDICT_REJECT = "REJECT"

EXIT_CODES = {
    VERDICT_PASS: 0,
    VERDICT_WARN: 1,
    VERDICT_BLOCK: 2,
    VERDICT_REJECT: 3,
}

_SECTION_RE = re.compile(r"\[[A-Za-z0-9][A-Za-z0-9_.\-]*\]")
_DIRECTIVE_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_\-]*")
# A unit token is forbidden (Quant pull-in) when its name or any path segment
# starts with "quant" followed by a separator (quant-*, quant.*, quant_*, ...).
# "quantum.service" deliberately does NOT match.
_FORBIDDEN_TOKEN_RE = re.compile(r"(^|/)quant([._\- ]|$)", re.IGNORECASE)


class GuardError(ValueError):
    """Typed refusal with a stable ``reason`` for content this guard rejects."""

    def __init__(self, reason: str, detail: str, source: str = "", line: int | None = None):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail
        self.source = source
        self.line = line


@dataclass(frozen=True)
class LogicalLine:
    """One logical (unfolded) configuration line."""

    number: int  # physical line of first fragment (1-based)
    text: str
    spans: int  # number of physical lines folded into this line


@dataclass(frozen=True)
class Assignment:
    """One directive assignment as written in one source layer."""

    value: str
    line: int
    spans: int
    source: str


@dataclass(frozen=True)
class Finding:
    code: str
    severity: str
    path: str
    detail: str
    line: int | None = None
    section: str | None = None
    directive: str | None = None
    value: str | None = None

    def to_payload(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "path": self.path,
            "detail": self.detail,
            "line": self.line,
            "section": self.section,
            "directive": self.directive,
            "value": self.value,
        }


@dataclass(frozen=True)
class Rejection:
    code: str
    path: str
    detail: str

    def to_payload(self) -> dict[str, Any]:
        return {"code": self.code, "path": self.path, "detail": self.detail}


@dataclass
class Report:
    """Aggregated analysis result: findings, structural rejections, units."""

    findings: list[Finding] = field(default_factory=list)
    rejections: list[Rejection] = field(default_factory=list)
    units: list[dict[str, Any]] = field(default_factory=list)

    @property
    def verdict(self) -> str:
        if self.rejections:
            return VERDICT_REJECT
        if any(f.severity == SEVERITY_BLOCK for f in self.findings):
            return VERDICT_BLOCK
        if self.findings:
            return VERDICT_WARN
        return VERDICT_PASS

    @property
    def blocked(self) -> bool:
        return self.verdict in (VERDICT_BLOCK, VERDICT_REJECT)

    def extend(self, other: "Report") -> "Report":
        self.findings.extend(other.findings)
        self.rejections.extend(other.rejections)
        self.units.extend(other.units)
        return self

    def to_payload(self) -> dict[str, Any]:
        return {
            "schema": SCHEMA,
            "source_refs": list(SOURCE_REFS),
            "verdict": self.verdict,
            "systemctl_executed": SYSTEMCTL_EXECUTED,
            "units": self.units,
            "findings": [f.to_payload() for f in self.findings],
            "rejections": [r.to_payload() for r in self.rejections],
            "counts": {
                "units": len(self.units),
                "findings": len(self.findings),
                "blocks": sum(1 for f in self.findings if f.severity == SEVERITY_BLOCK),
                "warnings": sum(1 for f in self.findings if f.severity == SEVERITY_WARN),
                "rejections": len(self.rejections),
            },
        }


class UnitDocument:
    """Parsed unit/drop-in fragment: ``{section: {directive: [Assignment]}}``."""

    def __init__(self, source: str, sections: dict[str, dict[str, list[Assignment]]]):
        self.source = source
        self.sections = sections

    def assignments(self, section: str, directive: str) -> list[Assignment]:
        return list(self.sections.get(section, {}).get(directive, ()))

    def values(self, section: str, directive: str) -> list[str]:
        return [a.value for a in self.assignments(section, directive)]

    def iter_assignments(self) -> Iterator[tuple[str, str, Assignment]]:
        for section, directives in self.sections.items():
            for directive, assignments in directives.items():
                for assignment in assignments:
                    yield section, directive, assignment


class MergedUnit:
    """Layered view of one unit: base file first, then drop-ins in load order."""

    def __init__(self, name: str, layers: Sequence[tuple[str, UnitDocument]]):
        self.name = name
        self.layers = list(layers)

    def all_assignments(self, section: str, directive: str) -> list[Assignment]:
        out: list[Assignment] = []
        for _source, document in self.layers:
            out.extend(document.assignments(section, directive))
        return out

    def effective(self, section: str, directive: str) -> list[str]:
        """Merged value after drop-in overlay (systemd-like list/scalar rules).

        * List directives (:data:`ACCUMULATE_DIRECTIVES`) append across
          assignments and layers; an empty assignment resets the list.
        * Any other directive is last-wins; an empty assignment clears it.
        """
        accumulate = directive in ACCUMULATE_DIRECTIVES
        result: list[str] = []
        for assignment in self.all_assignments(section, directive):
            tokens = split_values(assignment.value)
            if not tokens:
                result = []
                continue
            if accumulate:
                result = result + tokens
            else:
                result = tokens
        return result

    def effective_payload(self) -> dict[str, dict[str, list[str]]]:
        sections: dict[str, dict[str, list[str]]] = {}
        for section, directives in self.sections():
            for directive in directives:
                sections.setdefault(section, {})[directive] = self.effective(section, directive)
        return sections

    def sections(self) -> list[tuple[str, list[str]]]:
        seen: dict[str, list[str]] = {}
        for _source, document in self.layers:
            for section, directives in document.sections.items():
                seen.setdefault(section, [])
                for directive in directives:
                    if directive not in seen[section]:
                        seen[section].append(directive)
        return sorted(seen.items())


# ---------------------------------------------------------------------------
# Parsing primitives
# ---------------------------------------------------------------------------

def unfold_lines(text: str, source: str = "<string>") -> list[LogicalLine]:
    """Join backslash-continued physical lines into logical lines.

    Guard-strict: full-line comments (``#`` / ``;``) and blank lines are
    dropped even in the middle of a continuation, so they cannot split a
    logical line (the ``tools/check_governance.py`` I4 blind spot). A pending
    continuation at end of input is rejected (``DANGLING_CONTINUATION``).
    """
    logical: list[LogicalLine] = []
    buf = ""
    start = 0
    spans = 0
    pending = False
    for index, raw_physical in enumerate(text.splitlines(), start=1):
        raw = raw_physical.rstrip("\r")
        if index == 1:
            raw = raw.lstrip("\ufeff")
        stripped = raw.strip()
        if not stripped or stripped.startswith(("#", ";")):
            # Comment/blank line: ignored even mid-continuation.
            continue
        candidate = raw.rstrip()
        trailing = len(candidate) - len(candidate.rstrip("\\"))
        continued = trailing % 2 == 1
        if not pending:
            start = index
            spans = 0
        spans += 1
        if continued:
            buf += candidate[:-1] + " "
            pending = True
            continue
        buf += candidate
        logical.append(LogicalLine(number=start, text=buf.strip(), spans=spans))
        buf = ""
        pending = False
        spans = 0
    if pending:
        raise GuardError(
            REASON_DANGLING_CONTINUATION,
            "backslash continuation reaches end of input",
            source,
            start,
        )
    return logical


def split_values(value: str) -> list[str]:
    """Split a multi-value systemd list on whitespace, honoring quotes/escapes."""
    tokens: list[str] = []
    buf: list[str] = []
    quote = ""
    escaped = False
    for ch in value:
        if escaped:
            buf.append(ch)
            escaped = False
            continue
        if ch == "\\":
            escaped = True
            continue
        if quote:
            if ch == quote:
                quote = ""
            else:
                buf.append(ch)
            continue
        if ch in "\"'":
            quote = ch
            continue
        if ch.isspace():
            if buf:
                tokens.append("".join(buf))
                buf = []
            continue
        buf.append(ch)
    if escaped:
        buf.append("\\")
    if buf:
        tokens.append("".join(buf))
    return tokens


def is_forbidden_unit_token(token: str) -> bool:
    """True when ``token`` names or paths a forbidden (Quant) unit."""
    return bool(_FORBIDDEN_TOKEN_RE.search(token.strip()))


def parse_unit_text(text: str, source: str = "<string>") -> UnitDocument:
    """Parse one unit file or drop-in fragment.

    Raises :class:`GuardError` on malformed sections (``MALFORMED_SECTION``),
    malformed lines (``MALFORMED_LINE``) or dangling continuations
    (``DANGLING_CONTINUATION``).
    """
    sections: dict[str, dict[str, list[Assignment]]] = {}
    current: str | None = None
    for logical in unfold_lines(text, source):
        line_text = logical.text
        if line_text.startswith("["):
            if not _SECTION_RE.fullmatch(line_text):
                raise GuardError(
                    REASON_MALFORMED_SECTION,
                    f"malformed section header: {line_text!r}",
                    source,
                    logical.number,
                )
            current = line_text[1:-1]
            sections.setdefault(current, {})
            continue
        if "=" not in line_text:
            raise GuardError(
                REASON_MALFORMED_LINE,
                f"line is not a directive assignment: {line_text!r}",
                source,
                logical.number,
            )
        key, raw_value = line_text.split("=", 1)
        key = key.strip()
        if not _DIRECTIVE_RE.fullmatch(key):
            raise GuardError(
                REASON_MALFORMED_LINE,
                f"malformed directive name: {key!r}",
                source,
                logical.number,
            )
        if current is None:
            raise GuardError(
                REASON_MALFORMED_LINE,
                f"assignment outside of any [Section]: {line_text!r}",
                source,
                logical.number,
            )
        assignment = Assignment(
            value=raw_value.strip(),
            line=logical.number,
            spans=logical.spans,
            source=source,
        )
        sections[current].setdefault(key, []).append(assignment)
    return UnitDocument(source, sections)


# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------

def directive_kind(directive: str) -> str:
    if directive in DEPENDENCY_DIRECTIVES or directive in REVERSE_DEPENDENCY_DIRECTIVES:
        return "dependency"
    if directive in INSTALL_ALSO_DIRECTIVES:
        return "also"
    if directive in REFERENCE_DIRECTIVES:
        return "reference"
    if directive in EXEC_DIRECTIVES:
        return "exec"
    return "other"


def _forbidden_code(kind: str) -> str:
    if kind == "also":
        return CODE_FORBIDDEN_ALSO
    if kind == "exec":
        return CODE_FORBIDDEN_EXEC
    return CODE_FORBIDDEN_DEPENDENCY


def analyze_unit_content(
    layers: Sequence[tuple[str, str]],
    *,
    name: str | None = None,
    allowed_units: Iterable[str] | None = None,
    block_continued_pullin: bool = True,
) -> Report:
    """Analyze parsed content of one unit across its base + drop-in layers.

    ``layers`` is ``[(source, text), ...]`` in systemd load order (base first,
    then drop-ins). Every assignment of every layer is scanned: a drop-in
    cannot hide or erase a forbidden base-unit reference.
    """
    report = Report()
    if not layers:
        return report
    unit_name = name or Path(layers[0][0]).name
    allowed = set(allowed_units) if allowed_units is not None else None
    documents: list[tuple[str, UnitDocument]] = []
    for source, text in layers:
        try:
            documents.append((source, parse_unit_text(text, source)))
        except GuardError as exc:
            report.rejections.append(Rejection(exc.reason, source, exc.detail))

    findings: list[Finding] = []
    for source, document in documents:
        for section, directive, assignment in document.iter_assignments():
            kind = directive_kind(directive)
            tokens = split_values(assignment.value)
            forbidden = [t for t in tokens if is_forbidden_unit_token(t)]
            if forbidden and kind != "other":
                findings.append(Finding(
                    code=_forbidden_code(kind),
                    severity=SEVERITY_BLOCK,
                    path=source,
                    detail=(
                        "forbidden Quant unit token in pull-in directive: "
                        + ", ".join(forbidden)
                    ),
                    line=assignment.line,
                    section=section,
                    directive=directive,
                    value=assignment.value,
                ))
            elif forbidden:
                findings.append(Finding(
                    code=CODE_FORBIDDEN_REFERENCE,
                    severity=SEVERITY_WARN,
                    path=source,
                    detail=(
                        "forbidden Quant unit token referenced outside a pull-in "
                        "directive: " + ", ".join(forbidden)
                    ),
                    line=assignment.line,
                    section=section,
                    directive=directive,
                    value=assignment.value,
                ))
            if kind in ("dependency", "also"):
                if block_continued_pullin and assignment.spans > 1 and len(tokens) > 1:
                    findings.append(Finding(
                        code=CODE_CONTINUED_PULLIN,
                        severity=SEVERITY_BLOCK,
                        path=source,
                        detail=(
                            "backslash-continued multi-value pull-in line "
                            f"({len(tokens)} values over {assignment.spans} physical lines)"
                        ),
                        line=assignment.line,
                        section=section,
                        directive=directive,
                        value=assignment.value,
                    ))
                if allowed is not None:
                    for token in tokens:
                        if is_forbidden_unit_token(token):
                            continue  # already blocked above
                        if token not in allowed:
                            findings.append(Finding(
                                code=CODE_UNEXPECTED_DEPENDENCY,
                                severity=SEVERITY_WARN,
                                path=source,
                                detail=f"dependency not in allowed set: {token!r}",
                                line=assignment.line,
                                section=section,
                                directive=directive,
                                value=assignment.value,
                            ))
    report.findings.extend(findings)

    if is_forbidden_unit_token(unit_name):
        report.findings.append(Finding(
            code=CODE_FORBIDDEN_UNIT,
            severity=SEVERITY_BLOCK,
            path=layers[0][0],
            detail=f"forbidden (Quant) unit name present: {unit_name!r}",
        ))

    merged = MergedUnit(unit_name, documents)
    report.units.append({
        "name": unit_name,
        "layers": [source for source, _document in documents],
        "effective": merged.effective_payload(),
    })
    return report


def check_parent_dirs(
    path: str | os.PathLike[str],
    *,
    expected_owner_uid: int | None = 0,
    stop_at: str | os.PathLike[str] | None = None,
) -> list[Finding]:
    """Check every parent directory of ``path`` up to ``stop_at`` (inclusive).

    Flags ``UNSAFE_PARENT_DIR`` (group- or world-writable directory),
    ``UNSAFE_PARENT_OWNER`` (directory not owned by ``expected_owner_uid``;
    skipped when ``None``) and ``UNSAFE_PARENT_SYMLINK`` (a symlinked parent
    directory). The default ``expected_owner_uid=0`` expresses the production
    requirement "no non-root-writable parent directory".
    """
    findings: list[Finding] = []
    stop = os.path.abspath(os.fspath(stop_at)) if stop_at is not None else None
    current = os.path.abspath(os.path.dirname(os.fspath(path)))
    seen: set[str] = set()
    while True:
        if current in seen:
            break
        seen.add(current)
        try:
            info = os.lstat(current)
        except OSError as exc:
            findings.append(Finding(
                code=CODE_UNSAFE_PARENT_DIR,
                severity=SEVERITY_BLOCK,
                path=current,
                detail=f"parent directory unreadable: {exc}",
            ))
            break
        if stat.S_ISLNK(info.st_mode):
            findings.append(Finding(
                code=CODE_UNSAFE_PARENT_SYMLINK,
                severity=SEVERITY_BLOCK,
                path=current,
                detail="parent directory is a symlink",
            ))
        else:
            writable = stat.S_IMODE(info.st_mode) & 0o022
            if writable:
                findings.append(Finding(
                    code=CODE_UNSAFE_PARENT_DIR,
                    severity=SEVERITY_BLOCK,
                    path=current,
                    detail=(
                        "parent directory is group/world-writable "
                        f"(mode {stat.S_IMODE(info.st_mode):04o})"
                    ),
                ))
            if expected_owner_uid is not None and info.st_uid != expected_owner_uid:
                findings.append(Finding(
                    code=CODE_UNSAFE_PARENT_OWNER,
                    severity=SEVERITY_BLOCK,
                    path=current,
                    detail=(
                        f"parent directory owned by uid {info.st_uid}, "
                        f"expected uid {expected_owner_uid}"
                    ),
                ))
        if stop is not None and current == stop:
            break
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    return findings


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise GuardError(REASON_UNREADABLE_FILE, f"cannot read file: {exc}", str(path)) from exc


def analyze_unit_file(
    base: str | os.PathLike[str] | None,
    dropins: Sequence[str | os.PathLike[str]] = (),
    *,
    name: str | None = None,
    allowed_units: Iterable[str] | None = None,
    owner_uid: int | None = 0,
    boundary: str | os.PathLike[str] | None = None,
    check_parents: bool = True,
    block_continued_pullin: bool = True,
) -> Report:
    """Analyze one unit (``base`` may be ``None`` for drop-in-only analysis).

    Symlinked drop-in files are rejected (``SYMLINK_DROPIN``). Parent-directory
    safety is checked for the base file and each drop-in unless
    ``check_parents`` is false.
    """
    report = Report()
    if base is None and not dropins:
        return report
    unit_name = name or (Path(base).name if base is not None else Path(str(dropins[0])).name)
    layers: list[tuple[str, str]] = []
    checked: set[tuple[str, str]] = set()

    def _load(path_like: str | os.PathLike[str], *, is_dropin: bool) -> None:
        path = Path(path_like)
        source = str(path)
        try:
            info = path.lstat()
        except OSError as exc:
            report.rejections.append(Rejection(REASON_UNREADABLE_FILE, source, str(exc)))
            return
        if is_dropin and stat.S_ISLNK(info.st_mode):
            report.rejections.append(Rejection(
                REASON_SYMLINK_DROPIN,
                source,
                "symlinked drop-in file refused (possible overlay injection)",
            ))
            return
        if check_parents:
            for finding in check_parent_dirs(path, expected_owner_uid=owner_uid, stop_at=boundary):
                key = (finding.code, finding.path)
                if key not in checked:
                    checked.add(key)
                    report.findings.append(finding)
        try:
            layers.append((source, _read_text(path)))
        except GuardError as exc:
            report.rejections.append(Rejection(exc.reason, source, exc.detail))

    if base is not None:
        _load(base, is_dropin=False)
    for dropin in dropins:
        _load(dropin, is_dropin=True)

    report.extend(analyze_unit_content(
        layers,
        name=unit_name,
        allowed_units=allowed_units,
        block_continued_pullin=block_continued_pullin,
    ))
    return report


def _is_dropin_dir(basename: str) -> bool:
    if not basename.endswith(".d"):
        return False
    stem = basename[:-2]
    return any(stem.lower().endswith(suffix) for suffix in UNIT_SUFFIXES)


def analyze_tree(
    root: str | os.PathLike[str],
    *,
    allowed_units: Iterable[str] | None = None,
    owner_uid: int | None = 0,
    boundary: str | os.PathLike[str] | None = None,
    check_parents: bool = True,
    block_continued_pullin: bool = True,
) -> Report:
    """Analyze every unit and drop-in overlay found under ``root``.

    Discovery rules: ``<name>.d/`` directories holding a unit stem are
    drop-in directories of ``<name>`` (base file may live elsewhere in the
    tree); ``*.conf`` inside them are drop-ins (case-insensitive, guard-strict)
    and are loaded after the base file in sorted filename order. Other
    unit-suffixed files are base units (symlinks are followed and analyzed, so
    aliases cannot hide content). Symlinked drop-in files or drop-in
    directories are rejected. Parent directories of each analyzed file are
    checked up to ``boundary`` (default: ``root``).
    """
    root_path = Path(root)
    report = Report()
    boundary = root_path if boundary is None else boundary

    units: dict[str, dict[str, Any]] = {}
    seen_dirs: set[str] = set()

    def _unit_entry(unit: str) -> dict[str, Any]:
        return units.setdefault(unit, {"base": None, "dropins": []})

    for dirpath, dirnames, filenames in os.walk(root_path, followlinks=False):
        dirnames.sort()
        filenames.sort()
        current = Path(dirpath)
        if str(current) not in seen_dirs:
            seen_dirs.add(str(current))
            for dirname in list(dirnames):
                child = current / dirname
                if not child.is_symlink():
                    continue
                if _is_dropin_dir(dirname):
                    report.rejections.append(Rejection(
                        REASON_SYMLINK_DROPIN_DIR,
                        str(child),
                        "symlinked drop-in directory refused (possible overlay injection)",
                    ))
                    dirnames.remove(dirname)
                else:
                    report.findings.append(Finding(
                        code=CODE_SYMLINK_TREE_DIR,
                        severity=SEVERITY_WARN,
                        path=str(child),
                        detail="symlinked directory inside analyzed tree",
                    ))
        here_is_dropin = _is_dropin_dir(current.name)
        if here_is_dropin:
            unit = current.name[:-2]
            entry = _unit_entry(unit)
            for filename in filenames:
                child = current / filename
                if child.is_symlink():
                    report.rejections.append(Rejection(
                        REASON_SYMLINK_DROPIN,
                        str(child),
                        "symlinked drop-in file refused (possible overlay injection)",
                    ))
                    continue
                if not child.is_file():
                    continue
                if child.suffix.lower() == ".conf":
                    entry["dropins"].append(child)
                else:
                    report.findings.append(Finding(
                        code=CODE_UNEXPECTED_DROPIN_FILE,
                        severity=SEVERITY_WARN,
                        path=str(child),
                        detail="non-.conf file inside drop-in directory (ignored by systemd)",
                    ))
            for dirname in dirnames:
                report.rejections.append(Rejection(
                    REASON_UNEXPECTED_DROPIN_SUBDIR,
                    str(current / dirname),
                    "subdirectory inside drop-in directory refused",
                ))
            continue
        for filename in filenames:
            child = current / filename
            if Path(filename).suffix.lower() not in UNIT_SUFFIXES:
                if child.suffix.lower() == ".conf" and child.is_file() and not child.is_symlink():
                    # Loose fragment: analyze its content standalone.
                    report.extend(analyze_unit_file(
                        None,
                        [child],
                        name=filename,
                        allowed_units=allowed_units,
                        owner_uid=owner_uid,
                        boundary=boundary,
                        check_parents=check_parents,
                        block_continued_pullin=block_continued_pullin,
                    ))
                continue
            entry = _unit_entry(filename)
            if entry["base"] is None:
                # Symlinked base units (systemd aliases) are followed and
                # analyzed, so they cannot hide content.
                entry["base"] = child

    for unit in sorted(units):
        entry = units[unit]
        dropins = sorted(entry["dropins"], key=lambda p: p.name)
        if entry["base"] is None and not dropins:
            continue
        report.extend(analyze_unit_file(
            entry["base"],
            dropins,
            name=unit,
            allowed_units=allowed_units,
            owner_uid=owner_uid,
            boundary=boundary,
            check_parents=check_parents,
            block_continued_pullin=block_continued_pullin,
        ))
    return report


# ---------------------------------------------------------------------------
# Integration surface (mirrors tools/check_governance.py error strings)
# ---------------------------------------------------------------------------

def report_errors(report: Report) -> list[str]:
    """Flatten a :class:`Report` into check_governance-style error strings."""
    errors: list[str] = []
    for rejection in report.rejections:
        errors.append(f"{rejection.code}: {rejection.detail} ({rejection.path})")
    for finding in report.findings:
        if finding.code in (CODE_FORBIDDEN_DEPENDENCY, CODE_FORBIDDEN_ALSO, CODE_FORBIDDEN_EXEC):
            errors.append(
                f"systemd Quant dependency forbidden: "
                f"{finding.directive}={finding.value} ({finding.path})"
            )
        else:
            errors.append(f"{finding.code}: {finding.detail} ({finding.path})")
    return errors


def verify_tree(root: str | os.PathLike[str], **kwargs: Any) -> list[str]:
    """``check_governance``-style entry point: error strings for a tree scan."""
    return report_errors(analyze_tree(root, **kwargs))


def main(argv: Sequence[str] | None = None) -> int:
    """CLI: analyze file/directory arguments, print verdict, return exit code.

    Exit codes: 0 PASS, 1 WARN, 2 BLOCK, 3 REJECT, 4 usage error.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    as_json = False
    owner_uid: int | None = 0
    check_parents = True
    block_continued_pullin = True
    allowed_units: set[str] | None = None
    paths: list[str] = []
    index = 0
    while index < len(args):
        arg = args[index]
        if arg == "--json":
            as_json = True
        elif arg == "--no-parent-check":
            check_parents = False
        elif arg == "--no-block-continued-pullin":
            block_continued_pullin = False
        elif arg == "--owner-uid":
            index += 1
            if index >= len(args):
                print("--owner-uid needs a value", file=sys.stderr)
                return 4
            try:
                owner_uid = int(args[index])
            except ValueError:
                print(f"invalid --owner-uid value: {args[index]!r}", file=sys.stderr)
                return 4
        elif arg == "--no-owner-check":
            owner_uid = None
        elif arg == "--allow":
            index += 1
            if index >= len(args):
                print("--allow needs a value", file=sys.stderr)
                return 4
            allowed_units = {t for t in args[index].split(",") if t}
        elif arg.startswith("-"):
            print(f"unknown option: {arg}", file=sys.stderr)
            return 4
        else:
            paths.append(arg)
        index += 1
    if not paths:
        print("usage: v27_systemd_dropin_guard.py [options] PATH...", file=sys.stderr)
        return 4

    report = Report()
    for raw in paths:
        path = Path(raw)
        if path.is_dir():
            report.extend(analyze_tree(
                path,
                allowed_units=allowed_units,
                owner_uid=owner_uid,
                boundary=path,
                check_parents=check_parents,
                block_continued_pullin=block_continued_pullin,
            ))
        else:
            report.extend(analyze_unit_file(
                path,
                allowed_units=allowed_units,
                owner_uid=owner_uid,
                boundary=path.parent,
                check_parents=check_parents,
                block_continued_pullin=block_continued_pullin,
            ))
    if as_json:
        print(json.dumps(report.to_payload(), indent=2, sort_keys=True))
    else:
        print(f"verdict: {report.verdict} (systemctl_executed={SYSTEMCTL_EXECUTED})")
        for error in report_errors(report):
            print(error)
    return EXIT_CODES[report.verdict]


if __name__ == "__main__":  # pragma: no cover - CLI wrapper
    raise SystemExit(main())
