"""F13 isolated patch reproduction evidence (V27 factory, M04 DEV candidate).

PRODUCT:F13 (docs/oracle/reuse/CAPABILITES.md) requires, for a scoped patch
mission: a minimal diff limited to the declared paths, the targeted test
actually executed with command, exit code and output citation evidence, the
base SHA and the scope recorded, and no push or mutation of the base
repository.  This module turns those requirements into a deterministic, pure,
in-memory mechanism so the reproduction claim is computed from declared
inputs instead of asserted from prose.

Layers, evaluated in order, each failing closed:

1. record: full-hex base SHA plus the declared canonical scope;
2. parse: strict git-style unified diff (``a/`` / ``b/`` headers, ``/dev/null``
   create and delete, count-exact hunks; binary, rename, no-newline and other
   unsupported metadata are refused);
3. scope: every file a patch touches must be inside the declared scope; any
   other path produces a REFUSED record whose violation carries the offending
   path, and no partial diff is ever produced;
4. reproduce: the patch is applied to an in-memory sandbox copy of the base
   tree.  The caller's mapping is never mutated and application is atomic, so
   a context mismatch blocks the record instead of yielding a half-applied
   tree;
5. test evidence: an argv-form command (shell strings refused), an integer
   exit code and bounded output are recorded; a success claim is allowed only
   when the recorded exit code is zero.

Statuses: ``RECORDED`` (every layer passed), ``REFUSED`` (invalid input,
out-of-scope path, inapplicable patch) and ``BLOCKED`` (environment
unavailable or ambiguous: missing sandbox file, context mismatch, missing or
malformed target-test run).  A BLOCKED record names the exact blocker, claims
no success and never replays an ambiguous effect: this module performs no I/O
at all, so it cannot push, touch the base repository or run anything.

Line convention: sandbox files are sequences of text lines without newline
characters, and a diff body line is one of ``' '``, ``'-'`` or ``'+'``
followed by one line.  A file section is rendered back with that convention,
so parse -> render -> parse is stable.

Scope: local DEV candidate component (candidate_next/m04) for the V27 factory
controller.  No network, no filesystem, no model, no wall clock, no secrets,
no production effect; the evidence flags ``base_repo_mutated`` and
``push_performed`` are constant ``False`` by construction, and the evidence
boundary is explicit: ``execution_status == "NOT_EXECUTED"`` and
``execution_admitted is False`` for anything beyond pure computation.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from copy import deepcopy
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, Mapping, Optional, Sequence, Tuple

CRITERION_ID = "V27-AI-M04-F13-ISOLATED-PATCH-REPRO-E-ba68b462"
DEFECT_REF = "PRODUCT:F13"
ROLE = "M04"
REPRO_SCHEMA = "jarvis.f13.isolated-patch-repro.v1"
NOT_EXECUTED = "NOT_EXECUTED"

RECORDED = "RECORDED"
REFUSED = "REFUSED"
BLOCKED = "BLOCKED"

MAX_SCOPE_PATHS = 16
MAX_PATH_LEN = 256
MAX_PATCH_BYTES = 262144
MAX_PATCH_FILES = 16
MAX_HUNKS_PER_FILE = 32
MAX_HUNK_BODY_LINES = 2048
MAX_SANDBOX_FILES = 32
MAX_FILE_LINES = 2048
MAX_LINE_LEN = 1024
MAX_OUTPUT_BYTES = 262144
MAX_CITATION_LINES = 12
MAX_CITATION_BYTES = 4096
MAX_ARGV_ITEMS = 32
MAX_ARG_LEN = 1024

_SHA_RE = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
_HUNK_RE = re.compile(
    r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(?: [^@]*)?$"
)
_SKIPPED_PREFIXES = (
    "index ",
    "new file mode ",
    "deleted file mode ",
    "old mode ",
    "new mode ",
    "similarity index ",
)

# Violation codes that describe the environment rather than the patch: they
# block the record (exact blocker) instead of refusing the submission.
_ENV_CODES = frozenset({"SANDBOX_MISSING_FILE", "CONTEXT_MISMATCH",
                        "TARGET_TEST_NOT_RUN", "INVALID_TEST_EVIDENCE"})


class Code(str, Enum):
    """Machine-readable rejection codes emitted by this module."""

    INVALID_BASE_SHA = "INVALID_BASE_SHA"
    EMPTY_SCOPE = "EMPTY_SCOPE"
    INVALID_SCOPE_PATH = "INVALID_SCOPE_PATH"
    DUPLICATE_SCOPE_PATH = "DUPLICATE_SCOPE_PATH"
    MALFORMED_PATCH = "MALFORMED_PATCH"
    PATCH_TOO_LARGE = "PATCH_TOO_LARGE"
    FILE_LIMIT = "FILE_LIMIT"
    HUNK_LIMIT = "HUNK_LIMIT"
    UNDECLARED_PATH = "UNDECLARED_PATH"
    INVALID_SANDBOX = "INVALID_SANDBOX"
    SANDBOX_MISSING_FILE = "SANDBOX_MISSING_FILE"
    CONTEXT_MISMATCH = "CONTEXT_MISMATCH"
    TARGET_EXISTS = "TARGET_EXISTS"
    TARGET_ABSENT = "TARGET_ABSENT"
    INVALID_COMMAND = "INVALID_COMMAND"
    INVALID_EXIT_CODE = "INVALID_EXIT_CODE"
    INVALID_OUTPUT = "INVALID_OUTPUT"
    OUTPUT_TOO_LARGE = "OUTPUT_TOO_LARGE"
    TARGET_TEST_NOT_RUN = "TARGET_TEST_NOT_RUN"
    INVALID_TEST_EVIDENCE = "INVALID_TEST_EVIDENCE"


def _violation(code: Code, path: str, message: str) -> "Violation":
    return Violation(code.value, path, message)


@dataclass(frozen=True)
class Violation:
    """One deterministic, machine-readable rejection reason."""

    code: str
    path: str
    message: str

    def as_dict(self) -> Dict[str, str]:
        return {"code": self.code, "path": self.path, "message": self.message}


# --- layer 1: base SHA and declared scope ----------------------------------


def validate_base_sha(base_sha: Any) -> Tuple[Optional[str], Tuple[Violation, ...]]:
    """Accept only a full, lowercase hex Git SHA (40 or 64 chars)."""

    if type(base_sha) is not str or not _SHA_RE.match(base_sha):
        return None, (
            _violation(
                Code.INVALID_BASE_SHA,
                "base_sha",
                "Base SHA must be a full lowercase hex string of 40 or 64 characters.",
            ),
        )
    return base_sha, ()


def canonical_scope_path(raw: Any) -> Optional[str]:
    """Return the canonical relative POSIX path, or None when not canonical.

    Absolute paths, drive letters, backslashes, empty, ``.`` or ``..``
    components, surrounding whitespace and oversized paths are never
    normalized: they are rejected instead of repaired.
    """

    if type(raw) is not str or not raw or raw != raw.strip():
        return None
    if len(raw) > MAX_PATH_LEN or "\\" in raw or "\x00" in raw:
        return None
    if raw.startswith("/") or re.match(r"^[A-Za-z]:", raw):
        return None
    parts = raw.split("/")
    if any(part in ("", ".", "..") for part in parts):
        return None
    if any(part != part.strip() for part in parts):
        return None
    return raw


def validate_scope(paths: Any) -> Tuple[Optional[Tuple[str, ...]], Tuple[Violation, ...]]:
    """Validate the declared scope: bounded, canonical, duplicate-free paths."""

    if isinstance(paths, (str, bytes)) or not isinstance(paths, Sequence):
        return None, (
            _violation(
                Code.INVALID_SCOPE_PATH,
                "scope",
                "Scope must be a sequence of relative POSIX path strings.",
            ),
        )
    if not paths:
        return None, (_violation(Code.EMPTY_SCOPE, "scope", "Declared scope is empty."),)
    if len(paths) > MAX_SCOPE_PATHS:
        return None, (
            _violation(
                Code.INVALID_SCOPE_PATH,
                "scope",
                f"Scope exceeds {MAX_SCOPE_PATHS} paths.",
            ),
        )

    violations = []
    canonical = []
    for index, raw in enumerate(paths):
        path = canonical_scope_path(raw)
        if path is None:
            violations.append(
                _violation(
                    Code.INVALID_SCOPE_PATH,
                    f"scope[{index}]",
                    "Scope entry is not a canonical relative POSIX path.",
                )
            )
            continue
        if path in canonical:
            violations.append(
                _violation(
                    Code.DUPLICATE_SCOPE_PATH,
                    path,
                    "Scope entry is declared more than once.",
                )
            )
            continue
        canonical.append(path)
    if violations:
        return None, tuple(violations)
    return tuple(canonical), ()


# --- layer 2: strict unified-diff parsing -----------------------------------


@dataclass(frozen=True)
class Hunk:
    """One count-exact hunk: header plus raw body lines (' ', '-', '+')."""

    old_start: int
    old_count: int
    new_start: int
    new_count: int
    lines: Tuple[str, ...]

    def as_text(self) -> Tuple[str, ...]:
        header = (
            f"@@ -{self.old_start},{self.old_count} "
            f"+{self.new_start},{self.new_count} @@"
        )
        return (header,) + self.lines


@dataclass(frozen=True)
class FilePatch:
    """One file section of a parsed patch."""

    path: str
    kind: str  # "create" | "modify" | "delete"
    hunks: Tuple[Hunk, ...]

    def as_text(self) -> Tuple[str, ...]:
        old = "--- /dev/null" if self.kind == "create" else f"--- a/{self.path}"
        new = "+++ /dev/null" if self.kind == "delete" else f"+++ b/{self.path}"
        out = [old, new]
        for hunk in self.hunks:
            out.extend(hunk.as_text())
        return tuple(out)


def _side_path(raw: str, prefix: str) -> Optional[str]:
    if raw == "/dev/null":
        return None
    if raw.startswith(prefix) and len(raw) > len(prefix):
        return raw[len(prefix):]
    return ""  # shape error, distinguishable from /dev/null (None)


def parse_patch(raw: Any) -> Tuple[Optional[Tuple[FilePatch, ...]], Tuple[Violation, ...]]:
    """Parse a strict git-style unified diff; invalid input is a result."""

    if type(raw) is bytes:
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            return None, (
                _violation(
                    Code.MALFORMED_PATCH,
                    "patch",
                    "Patch bytes are not valid UTF-8.",
                ),
            )
    elif type(raw) is not str:
        return None, (
            _violation(Code.MALFORMED_PATCH, "patch", "Patch must be str or bytes."),
        )
    else:
        text = raw

    if len(text.encode("utf-8")) > MAX_PATCH_BYTES:
        return None, (
            _violation(
                Code.PATCH_TOO_LARGE,
                "patch",
                f"Patch exceeds {MAX_PATCH_BYTES} bytes.",
            ),
        )

    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    if not text.strip():
        return None, (
            _violation(Code.MALFORMED_PATCH, "patch", "Patch is empty."),
        )

    files: list = []
    index = 0
    total = len(lines)
    while index < total:
        line = lines[index]
        if line.startswith("diff --git ") or any(
            line.startswith(skip) for skip in _SKIPPED_PREFIXES
        ):
            index += 1
            continue
        if not line.startswith("--- "):
            return None, (
                _violation(
                    Code.MALFORMED_PATCH,
                    "patch",
                    f"Unsupported or malformed patch line {index + 1}: {line[:80]!r}.",
                ),
            )

        if index + 1 >= total or not lines[index + 1].startswith("+++ "):
            return None, (
                _violation(
                    Code.MALFORMED_PATCH,
                    "patch",
                    f"File header at line {index + 1} has no matching '+++' line.",
                ),
            )

        old_raw = lines[index][4:]
        new_raw = lines[index + 1][4:]
        if "\t" in old_raw or "\t" in new_raw:
            return None, (
                _violation(
                    Code.MALFORMED_PATCH,
                    "patch",
                    f"Timestamped diff header at line {index + 1} is not supported.",
                ),
            )
        old = _side_path(old_raw, "a/")
        new = _side_path(new_raw, "b/")
        if old == "" or new == "":
            return None, (
                _violation(
                    Code.MALFORMED_PATCH,
                    "patch",
                    f"Diff header at line {index + 1} must use a/, b/ or /dev/null.",
                ),
            )
        if old is None and new is None:
            return None, (
                _violation(
                    Code.MALFORMED_PATCH,
                    "patch",
                    f"Diff header at line {index + 1} is /dev/null on both sides.",
                ),
            )
        if old is not None and new is not None and old != new:
            return None, (
                _violation(
                    Code.MALFORMED_PATCH,
                    new,
                    "Rename sections are not supported: header paths differ.",
                ),
            )

        path = new if new is not None else old
        if new is None:
            kind = "delete"
        elif old is None:
            kind = "create"
        else:
            kind = "modify"
        index += 2

        hunks: list = []
        body_lines = 0
        while index < total and lines[index].startswith("@@"):
            match = _HUNK_RE.match(lines[index])
            if match is None:
                return None, (
                    _violation(
                        Code.MALFORMED_PATCH,
                        path,
                        f"Malformed hunk header at line {index + 1}.",
                    ),
                )
            old_start = int(match.group(1))
            old_count = 1 if match.group(2) is None else int(match.group(2))
            new_start = int(match.group(3))
            new_count = 1 if match.group(4) is None else int(match.group(4))
            if old_count == 0 and new_count == 0:
                return None, (
                    _violation(
                        Code.MALFORMED_PATCH,
                        path,
                        f"Hunk at line {index + 1} changes nothing.",
                    ),
                )
            header_index = index
            index += 1
            context = removed = added = 0
            body: list = []
            while index < total and (context + removed < old_count or context + added < new_count):
                raw_body = lines[index]
                if not raw_body or raw_body[0] == "\\":
                    return None, (
                        _violation(
                            Code.MALFORMED_PATCH,
                            path,
                            "Malformed hunk body: truncated line or no-newline marker.",
                        ),
                    )
                if raw_body[0] not in (" ", "-", "+"):
                    break
                marker = raw_body[0]
                if marker == " ":
                    context += 1
                elif marker == "-":
                    removed += 1
                else:
                    added += 1
                if len(raw_body) - 1 > MAX_LINE_LEN:
                    return None, (
                        _violation(
                            Code.MALFORMED_PATCH,
                            path,
                            f"Hunk body line at {index + 1} exceeds {MAX_LINE_LEN} chars.",
                        ),
                    )
                body.append(raw_body)
                body_lines += 1
                index += 1
            if context + removed != old_count or context + added != new_count:
                return None, (
                    _violation(
                        Code.MALFORMED_PATCH,
                        path,
                        f"Hunk at line {header_index + 1} does not match its counts.",
                    ),
                )
            hunks.append(Hunk(old_start, old_count, new_start, new_count, tuple(body)))
            if len(hunks) > MAX_HUNKS_PER_FILE:
                return None, (
                    _violation(
                        Code.HUNK_LIMIT,
                        path,
                        f"More than {MAX_HUNKS_PER_FILE} hunks for one file.",
                    ),
                )
        if not hunks:
            return None, (
                _violation(
                    Code.MALFORMED_PATCH,
                    path,
                    "File section has no hunks.",
                ),
            )
        if body_lines > MAX_HUNK_BODY_LINES:
            return None, (
                _violation(
                    Code.MALFORMED_PATCH,
                    path,
                    f"File exceeds {MAX_HUNK_BODY_LINES} hunk body lines.",
                ),
            )
        files.append(FilePatch(path, kind, tuple(hunks)))
        if len(files) > MAX_PATCH_FILES:
            return None, (
                _violation(
                    Code.FILE_LIMIT,
                    path,
                    f"Patch touches more than {MAX_PATCH_FILES} files.",
                ),
            )

    if not files:
        return None, (
            _violation(
                Code.MALFORMED_PATCH,
                "patch",
                "Patch contains no file section ('--- a/...' header).",
            ),
        )
    return tuple(files), ()


# --- layer 3: scope enforcement ----------------------------------------------


def out_of_scope_paths(files: Sequence[FilePatch], scope: Sequence[str]) -> Tuple[str, ...]:
    """Declared-scope check: every touched path must be exactly in scope."""

    allowed = set(scope)
    offending = []
    for patch in files:
        if patch.path not in allowed and patch.path not in offending:
            offending.append(patch.path)
    return tuple(offending)


def render_minimal_diff(files: Sequence[FilePatch]) -> str:
    """Canonical minimal diff text for parsed, already in-scope file sections."""

    chunks = []
    for patch in files:
        chunks.extend(patch.as_text())
    return "\n".join(chunks) + "\n"


# --- layer 4: atomic sandbox reproduction -------------------------------------


def text_to_lines(text: str) -> Tuple[str, ...]:
    """Fixture helper: plain file text to the sandbox line convention."""

    if type(text) is not str:
        raise TypeError("file text must be str")
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return tuple(lines)


def _validate_sandbox(sandbox: Any) -> Tuple[Optional[Dict[str, Tuple[str, ...]]], Tuple[Violation, ...]]:
    if not isinstance(sandbox, Mapping):
        return None, (
            _violation(
                Code.INVALID_SANDBOX,
                "sandbox",
                "Sandbox must be a mapping of path to sequence of text lines.",
            ),
        )
    if len(sandbox) > MAX_SANDBOX_FILES:
        return None, (
            _violation(
                Code.INVALID_SANDBOX,
                "sandbox",
                f"Sandbox exceeds {MAX_SANDBOX_FILES} files.",
            ),
        )
    work: Dict[str, Tuple[str, ...]] = {}
    violations = []
    for key, value in sandbox.items():
        path = canonical_scope_path(key)
        if path is None:
            violations.append(
                _violation(
                    Code.INVALID_SANDBOX,
                    str(key)[:MAX_PATH_LEN],
                    "Sandbox key is not a canonical relative POSIX path.",
                )
            )
            continue
        if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
            violations.append(
                _violation(
                    Code.INVALID_SANDBOX,
                    path,
                    "Sandbox file must be a sequence of text lines.",
                )
            )
            continue
        if len(value) > MAX_FILE_LINES or any(
            type(line) is not str or len(line) > MAX_LINE_LEN for line in value
        ):
            violations.append(
                _violation(
                    Code.INVALID_SANDBOX,
                    path,
                    f"Sandbox file exceeds {MAX_FILE_LINES} lines or line length.",
                )
            )
            continue
        work[path] = tuple(value)
    if violations:
        return None, tuple(violations)
    return work, ()


def apply_patch(
    sandbox: Mapping[str, Sequence[str]], files: Sequence[FilePatch]
) -> Tuple[Optional[Dict[str, Tuple[str, ...]]], Tuple[Violation, ...]]:
    """Apply parsed hunks to an in-memory sandbox copy; atomic, never mutating.

    Returns the new sandbox mapping on success, or ``(None, violations)`` on
    any mismatch.  The caller's mapping is never touched, so a failed
    reproduction cannot leak a half-applied tree into the base state.
    """

    work, violations = _validate_sandbox(sandbox)
    if work is None:
        return None, violations

    for patch in files:
        if patch.kind == "create":
            if patch.path in work:
                return None, (
                    _violation(
                        Code.TARGET_EXISTS,
                        patch.path,
                        "Create section targets a path that already exists.",
                    ),
                )
            added = []
            for hunk in patch.hunks:
                for body in hunk.lines:
                    if body[0] != "+":
                        return None, (
                            _violation(
                                Code.CONTEXT_MISMATCH,
                                patch.path,
                                "Create sections may only contain added lines.",
                            ),
                        )
                    added.append(body[1:])
            work[patch.path] = tuple(added)
        elif patch.kind == "delete":
            if patch.path not in work:
                return None, (
                    _violation(
                        Code.SANDBOX_MISSING_FILE,
                        patch.path,
                        "Delete section targets a path absent from the sandbox.",
                    ),
                )
            del work[patch.path]
        else:
            if patch.path not in work:
                return None, (
                    _violation(
                        Code.SANDBOX_MISSING_FILE,
                        patch.path,
                        "Modify section targets a path absent from the sandbox.",
                    ),
                )
            old_lines = list(work[patch.path])
            new_lines: list = []
            cursor = 0
            for hunk_number, hunk in enumerate(patch.hunks, start=1):
                start = hunk.old_start - 1
                expected = [body[1:] for body in hunk.lines if body[0] in (" ", "-")]
                produced = [body[1:] for body in hunk.lines if body[0] in (" ", "+")]
                if (
                    start < cursor
                    or start + len(expected) > len(old_lines)
                    or old_lines[start:start + len(expected)] != expected
                ):
                    return None, (
                        _violation(
                            Code.CONTEXT_MISMATCH,
                            patch.path,
                            f"Hunk {hunk_number} context does not match the sandbox file.",
                        ),
                    )
                if len(produced) != hunk.new_count:
                    return None, (
                        _violation(
                            Code.CONTEXT_MISMATCH,
                            patch.path,
                            f"Hunk {hunk_number} new count does not match its body.",
                        ),
                    )
                new_lines.extend(old_lines[cursor:start])
                new_lines.extend(produced)
                cursor = start + len(expected)
            new_lines.extend(old_lines[cursor:])
            work[patch.path] = tuple(new_lines)
    return work, ()


# --- layer 5: targeted test evidence -------------------------------------------


@dataclass(frozen=True)
class TestEvidence:
    """One recorded targeted test run: argv, exit code and bounded citation."""

    argv: Tuple[str, ...]
    returncode: int
    output_tail: Tuple[str, ...]
    truncated: bool
    total_output_lines: int

    @property
    def passed(self) -> bool:
        return self.returncode == 0

    @property
    def citation(self) -> str:
        head = f"exit code {self.returncode}; output tail ({len(self.output_tail)} of {self.total_output_lines} lines):\n"
        if self.truncated:
            head += "... (leading output omitted)\n"
        return head + "\n".join(self.output_tail)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "command": list(self.argv),
            "exit_code": self.returncode,
            "output_tail": list(self.output_tail),
            "output_truncated": self.truncated,
            "total_output_lines": self.total_output_lines,
            "citation": self.citation,
        }


def record_test_evidence(
    argv: Any, returncode: Any, stdout: Any
) -> Tuple[Optional[TestEvidence], Tuple[Violation, ...]]:
    """Record one test run fail-closed; a shell string or bool code is refused."""

    violations = []
    if isinstance(argv, (str, bytes)):
        violations.append(
            _violation(
                Code.INVALID_COMMAND,
                "test.argv",
                "Shell command strings are refused; pass an argv sequence.",
            )
        )
    elif isinstance(argv, Sequence) and argv:
        if len(argv) > MAX_ARGV_ITEMS or any(
            type(item) is not str or not item or len(item) > MAX_ARG_LEN for item in argv
        ):
            violations.append(
                _violation(
                    Code.INVALID_COMMAND,
                    "test.argv",
                    "Every argv item must be a non-empty bounded string.",
                )
            )
        elif argv[0] != "python3":
            violations.append(
                _violation(
                    Code.INVALID_COMMAND,
                    "test.argv",
                    "The verification interpreter must be python3.",
                )
            )
    else:
        violations.append(
            _violation(Code.INVALID_COMMAND, "test.argv", "Command argv must be a non-empty sequence.")
        )

    if type(returncode) is not int:
        violations.append(
            _violation(
                Code.INVALID_EXIT_CODE,
                "test.exit_code",
                "Exit code must be an int (booleans are refused).",
            )
        )

    if type(stdout) is not str:
        violations.append(
            _violation(Code.INVALID_OUTPUT, "test.output", "Captured output must be str.")
        )
    elif len(stdout.encode("utf-8")) > MAX_OUTPUT_BYTES:
        violations.append(
            _violation(
                Code.OUTPUT_TOO_LARGE,
                "test.output",
                f"Captured output exceeds {MAX_OUTPUT_BYTES} bytes.",
            )
        )

    if violations:
        return None, tuple(violations)

    lines = stdout.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    total = len(lines)
    tail = lines[-MAX_CITATION_LINES:]
    while len("\n".join(tail).encode("utf-8")) > MAX_CITATION_BYTES and len(tail) > 1:
        tail = tail[1:]
    return (
        TestEvidence(tuple(argv), returncode, tuple(tail), total > MAX_CITATION_LINES, total),
        (),
    )


# --- evidence record ------------------------------------------------------------


def _tree_hash(tree: Optional[Mapping[str, Sequence[str]]]) -> Optional[str]:
    if tree is None:
        return None
    canonical = json.dumps(
        {path: list(lines) for path, lines in sorted(tree.items())},
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class ReproEvidence:
    """Complete, deterministic evidence record for one scoped F13 mission."""

    status: str
    base_sha: Optional[str]
    scope: Tuple[str, ...]
    violations: Tuple[Violation, ...]
    out_of_scope: Tuple[str, ...]
    minimal_diff: Optional[str]
    sandbox_before_hash: Optional[str]
    sandbox_after_hash: Optional[str]
    test: Optional[TestEvidence]
    blocker: Optional[str] = None

    @property
    def success_claim_allowed(self) -> bool:
        return self.status == RECORDED and self.test is not None and self.test.passed

    @property
    def execution_status(self) -> str:
        return NOT_EXECUTED

    @property
    def execution_admitted(self) -> bool:
        return False

    def as_dict(self) -> Dict[str, Any]:
        return {
            "schema": REPRO_SCHEMA,
            "criterion_id": CRITERION_ID,
            "defect_ref": DEFECT_REF,
            "role": ROLE,
            "status": self.status,
            "base_sha": self.base_sha,
            "declared_scope": list(self.scope),
            "minimal_diff": self.minimal_diff,
            "out_of_scope_paths": list(self.out_of_scope),
            "violations": [violation.as_dict() for violation in self.violations],
            "blocker": self.blocker,
            "sandbox": {
                "before_sha256": self.sandbox_before_hash,
                "after_sha256": self.sandbox_after_hash,
            },
            "targeted_test": self.test.as_dict() if self.test is not None else None,
            "success_claim_allowed": self.success_claim_allowed,
            "base_repo_mutated": False,
            "push_performed": False,
            "no_external": True,
            "replayed_ambiguous_effect": False,
            "product_quality_claim": False,
            "execution_status": self.execution_status,
            "execution_admitted": self.execution_admitted,
        }


def build_repro_evidence(
    base_sha: Any,
    scope: Any,
    patch: Any,
    sandbox: Any,
    command: Optional[Mapping[str, Any]] = None,
) -> ReproEvidence:
    """Run every F13 layer in order and produce the evidence record.

    ``command`` is ``{"argv": [...], "exit_code": int, "output": str}`` for the
    targeted test actually executed by the caller, or ``None`` when it could
    not be run: a missing run never yields a success claim (BLOCKED with the
    exact blocker), it is never replayed here.
    """

    violations = []
    sha_value, issues = validate_base_sha(base_sha)
    violations.extend(issues)
    scope_value, issues = validate_scope(scope)
    violations.extend(issues)
    before_hash = None
    checked_sandbox, sandbox_issues = _validate_sandbox(sandbox)
    if checked_sandbox is not None:
        before_hash = _tree_hash(checked_sandbox)
    if sha_value is None or scope_value is None:
        return _failed(REFUSED, sha_value, scope_value or (), violations, before_hash)

    files, issues = parse_patch(patch)
    if files is None:
        violations.extend(issues)
        return _failed(REFUSED, sha_value, scope_value, violations, before_hash)

    offending = out_of_scope_paths(files, scope_value)
    if offending:
        for path in offending:
            violations.append(
                _violation(
                    Code.UNDECLARED_PATH,
                    path,
                    "Patch touches a path outside the declared scope.",
                )
            )
        return _failed(REFUSED, sha_value, scope_value, violations, before_hash, offending)

    after, issues = apply_patch(sandbox, files)
    if after is None:
        violations.extend(issues)
        status = BLOCKED if any(v.code in _ENV_CODES for v in issues) else REFUSED
        return _failed(status, sha_value, scope_value, violations, before_hash)

    if command is None:
        violations.append(
            _violation(
                Code.TARGET_TEST_NOT_RUN,
                "targeted_test",
                "Target test was not run; no reproduction success may be claimed.",
            )
        )
        return _failed(
            BLOCKED, sha_value, scope_value, violations, before_hash,
            after_hash=_tree_hash(after),
            minimal_diff=render_minimal_diff(files),
        )

    if not isinstance(command, Mapping):
        violations.append(
            _violation(
                Code.INVALID_TEST_EVIDENCE,
                "targeted_test",
                "Command must be a mapping with argv, exit_code and output.",
            )
        )
        return _failed(BLOCKED, sha_value, scope_value, violations, before_hash)

    test, issues = record_test_evidence(
        command.get("argv"), command.get("exit_code"), command.get("output")
    )
    if test is None:
        violations.extend(issues)
        return _failed(BLOCKED, sha_value, scope_value, violations, before_hash)

    return ReproEvidence(
        RECORDED,
        sha_value,
        scope_value,
        (),
        (),
        render_minimal_diff(files),
        before_hash,
        _tree_hash(after),
        test,
    )


def _failed(
    status: str,
    sha_value: Optional[str],
    scope_value: Tuple[str, ...],
    violations: Tuple[Violation, ...],
    before_hash: Optional[str],
    offending: Tuple[str, ...] = (),
    after_hash: Optional[str] = None,
    minimal_diff: Optional[str] = None,
) -> ReproEvidence:
    first = violations[0] if violations else None
    blocker = None
    if first is not None:
        blocker = f"{first.code} at {first.path}: {first.message}"
    return ReproEvidence(
        status,
        sha_value,
        scope_value,
        tuple(violations),
        offending,
        minimal_diff,
        before_hash,
        after_hash,
        None,
        blocker,
    )


__all__ = [
    "BLOCKED",
    "CRITERION_ID",
    "Code",
    "DEFECT_REF",
    "FilePatch",
    "Hunk",
    "MAX_CITATION_BYTES",
    "MAX_CITATION_LINES",
    "MAX_OUTPUT_BYTES",
    "MAX_PATCH_BYTES",
    "MAX_PATH_LEN",
    "NOT_EXECUTED",
    "RECORDED",
    "REFUSED",
    "REPRO_SCHEMA",
    "ROLE",
    "ReproEvidence",
    "TestEvidence",
    "apply_patch",
    "build_repro_evidence",
    "canonical_scope_path",
    "out_of_scope_paths",
    "parse_patch",
    "record_test_evidence",
    "render_minimal_diff",
    "text_to_lines",
    "validate_base_sha",
    "validate_scope",
    "Violation",
]
