#!/usr/bin/env python3
"""M02 reference deviation -> M04 bounded-reader byte-limit handoff (M04, DEV).

Mission ``V27-AI-M04-M02-M04-REFERENCE-DEVIATIO-7899274f`` (role M04, BUILD):
carry the *expected rows* of the M02 pilot reference candidate deviation over
to the M04 bounded-reader byte-limit report and record an explicit completion
status for the handoff.

Reused contracts (nothing is reimplemented here):

* ``candidate_next/m02/pilot_reference_candidate_deviation.py`` (M02) --
  ``compare`` produces the deviation report (expected, proposed, deviation,
  deviation_class, verdict) each expected row is projected from;
* ``candidate_next/m04/bounded_reader_byte_limit_report.py`` (M04) --
  ``check_file_limit`` bounds the configured byte limit, ``diagnose_file_limit``
  emits the per-row byte-limit report and refuses an oversized injected size
  (``M04_FILE_LIMIT_REPORT_SIZE_OVERFLOW``), ``verify_limit_report`` rechecks it;
* ``jarvis.core`` -- the versioned ``Refusal`` type plus ``canonical`` and
  ``digest`` (SHA-256) used for row digests and report attestation.

Acceptance contract:

* UNDER LIMIT -- the M04 bounded-reader report consumes the M02 expected rows
  and every row digest is preserved unchanged (status ``COMPLETE``);
* OVER LIMIT -- the caller ``candidate_next/m04/bounded_reader_byte_limit_report.py``
  records ``INCOMPLETE`` status when the M02 expected rows exceed the
  configured byte limit;
* an oversized M02 deviation row is never reported as complete: it is listed in
  ``rows_incomplete`` with explicit provenance and its payload is carried whole
  (``truncated`` is False everywhere, no silent truncation);
* a missing, malformed or divergent M02 expected-row digest fails closed with
  the explicit mismatch diagnostic ``M02_EXPECTED_ROW_DIGEST_MISMATCH``, before
  any report is emitted.

The configured byte limit is the versioned per-file byte-limit window
(``MAX_FILE`` .. ``L06_MAX_FILE``) of the M04 bounded reader.  Expected rows
are admitted in input order against that same limit as a byte budget: a row is
handed to the bounded reader only while its encoded size still fits, so a set of
rows can never be reported complete once it exceeds the configured limit.

Synthetic fixtures only, deterministic, stdlib-first: no network, no model, no
file write, no production mutation, no secret.  ``execution_authorized`` and
``promotion`` stay False in every emitted structure.  Isolated DEV candidate,
not a product qualification.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import pathlib
import re
import sys

_HERE = pathlib.Path(__file__).resolve().parent
_REPO_ROOT = _HERE.parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

_NO_BYTECODE = sys.dont_write_bytecode
sys.dont_write_bytecode = True
try:
    from jarvis.core import Refusal, canonical, digest  # noqa: E402
finally:
    sys.dont_write_bytecode = _NO_BYTECODE

SCHEMA = "JARVIS-M02-M04-REFERENCE-DEVIATION-BYTE-LIMIT-HANDOFF/1"
SOURCE_M02 = "candidate_next/m02/pilot_reference_candidate_deviation.py"
CALLER_M04 = "candidate_next/m04/bounded_reader_byte_limit_report.py"
MODE = "deterministic_reference_not_ai"
SCOPE = "synthetic_only"

STATUS_COMPLETE = "COMPLETE"
STATUS_INCOMPLETE = "INCOMPLETE"
STATUSES = (STATUS_COMPLETE, STATUS_INCOMPLETE)

REASON_ROW_EXCEEDS = "ROW_EXCEEDS_BYTE_LIMIT"
REASON_ROWS_EXCEED = "EXPECTED_ROWS_EXCEED_BYTE_LIMIT"
REASONS = (REASON_ROW_EXCEEDS, REASON_ROWS_EXCEED)

DIAGNOSTIC_DIGEST = "M02_EXPECTED_ROW_DIGEST_MISMATCH"
DIAGNOSTIC_SHAPE = "M02_EXPECTED_ROWS_SHAPE"
DIAGNOSTIC_LIMIT = "M02_M04_CONFIGURED_BYTE_LIMIT_INVALID"
DIAGNOSTIC_VERIFY = "M02_M04_HANDOFF_VERIFY_MISMATCH"

DETAIL_MISSING = "DIGEST_MISSING"
DETAIL_INVALID = "DIGEST_INVALID"
DETAIL_DIVERGENT = "DIGEST_DIVERGENT"

PAYLOAD_FULL = "FULL_ROW_UNTRUNCATED"
MAX_ROW_ID = 128
HEX64 = re.compile(r"[0-9a-f]{64}\Z")

# The SFD names the integration targets without the owner prefix; both spellings
# are accepted so the handoff always reuses the real repository module.
M02_DEVIATION_SOURCES = (
    "candidate_next/m02/pilot_reference_candidate_deviation.py",
    "candidate_next/m02/owner_1227g_pilot_reference_candidate_deviation.py",
)
M04_READER_SOURCES = (
    "candidate_next/m04/bounded_reader_byte_limit_report.py",
    "candidate_next/m04/owner_1227g_bounded_reader_byte_limit_report.py",
)

ROW_PAYLOAD_FIELDS = (
    "row_id",
    "row_source",
    "expected",
    "proposed",
    "candidate",
    "deviation",
    "deviation_class",
    "verdict",
    "execution_authorized",
    "promotion",
)
REPORTED_ROW_KEYS = (
    "row_id",
    "row",
    "row_digest",
    "encoded_bytes",
    "bounded_reader",
    "status",
    "truncated",
)
INCOMPLETE_ROW_KEYS = (
    "row_id",
    "row",
    "row_digest",
    "encoded_bytes",
    "status",
    "reason",
    "provenance",
    "truncated",
)
PROVENANCE_KEYS = (
    "row_source",
    "caller",
    "byte_limit",
    "bytes_over",
    "bounded_reader_called",
    "bounded_reader_refusal",
    "row_digest_preserved",
    "payload",
    "reported_complete",
)
REPORT_KEYS = (
    "schema",
    "source",
    "caller",
    "mode",
    "scope",
    "byte_limit",
    "status",
    "rows_received",
    "rows_reported",
    "rows_incomplete",
    "row_digests",
    "bytes_received",
    "bytes_reported",
    "bytes_incomplete",
    "truncated",
    "silent_truncation",
    "execution_authorized",
    "promotion",
    "handoff_sha256",
)


class HandoffRefusal(Refusal):
    """Fail closed on an inadmissible handoff, with an explicit diagnostic."""

    def __init__(self, diagnostic, detail, **context):
        self.diagnostic = diagnostic
        self.detail = detail
        self.context = dict(context)
        message = "%s %s" % (diagnostic, detail)
        if context:
            message += " " + canonical(context)
        super().__init__(message)


_SIBLINGS = {}


def _import_file(name, path):
    """Load one sibling candidate from its exact versioned path, without cache files."""
    key = str(path)
    cached = _SIBLINGS.get(key)
    if cached is not None:
        return cached
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None:
            raise HandoffRefusal(DIAGNOSTIC_SHAPE, "SIBLING_IMPORT_SPEC", path=str(path))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    _SIBLINGS[key] = module
    return module


def _load_sibling(name, relative_paths):
    here = pathlib.Path(__file__).resolve()
    for parent in here.parents:
        for relative in relative_paths:
            candidate = parent / relative
            if candidate.is_file():
                return _import_file(name, candidate)
    raise HandoffRefusal(
        DIAGNOSTIC_SHAPE, "SIBLING_MODULE_MISSING", sources=list(relative_paths)
    )


def load_m02_deviation():
    """The M02 pilot reference candidate deviation module (``compare``)."""
    module = _load_sibling("jarvis_m02_pilot_reference_candidate_deviation", M02_DEVIATION_SOURCES)
    if not callable(getattr(module, "compare", None)):
        raise HandoffRefusal(DIAGNOSTIC_SHAPE, "M02_DEVIATION_API", missing="compare")
    return module


def load_m04_reader():
    """The M04 bounded-reader byte-limit report module (``diagnose_file_limit``)."""
    module = _load_sibling("jarvis_m04_bounded_reader_byte_limit_report", M04_READER_SOURCES)
    for name in ("check_file_limit", "diagnose_file_limit", "verify_limit_report"):
        if not callable(getattr(module, name, None)):
            raise HandoffRefusal(DIAGNOSTIC_SHAPE, "M04_READER_API", missing=name)
    return module


def _check_row_id(row_id):
    if (
        type(row_id) is not str
        or not 0 < len(row_id) <= MAX_ROW_ID
        or row_id != row_id.strip()
        or any(ord(char) < 32 for char in row_id)
    ):
        raise HandoffRefusal(DIAGNOSTIC_SHAPE, "ROW_ID_INVALID", row_id=repr(row_id))
    return row_id


def row_digest(payload):
    """The M02 expected-row digest: SHA-256 of the canonical row payload."""
    if type(payload) is not dict:
        raise HandoffRefusal(DIAGNOSTIC_SHAPE, "ROW_PAYLOAD_NOT_A_MAPPING")
    return digest(canonical(payload).encode("utf-8"))


def row_payload(row):
    """The digested payload of a sealed row (everything but ``row_digest``)."""
    return {key: value for key, value in row.items() if key != "row_digest"}


def row_encoded_bytes(row):
    """Exact UTF-8 byte length of the canonical sealed row handed to the reader."""
    return len(canonical(row).encode("utf-8"))


def seal_expected_row(payload):
    """Return a copy of ``payload`` carrying its preserved ``row_digest``."""
    if type(payload) is not dict:
        raise HandoffRefusal(DIAGNOSTIC_SHAPE, "ROW_PAYLOAD_NOT_A_MAPPING")
    if "row_digest" in payload:
        raise HandoffRefusal(DIAGNOSTIC_SHAPE, "ROW_PAYLOAD_ALREADY_SEALED")
    row = dict(payload)
    row["row_digest"] = row_digest(row)
    return row


def expected_row_payload(row_id, deviation_report):
    """Project one M02 deviation report into an expected-row payload."""
    _check_row_id(row_id)
    required = (
        "expected",
        "proposed",
        "candidate",
        "deviation",
        "deviation_class",
        "verdict",
        "execution_authorized",
        "promotion",
    )
    if type(deviation_report) is not dict or any(
        field not in deviation_report for field in required
    ):
        raise HandoffRefusal(DIAGNOSTIC_SHAPE, "M02_DEVIATION_REPORT_SHAPE", row_id=row_id)
    if (
        deviation_report["execution_authorized"] is not False
        or deviation_report["promotion"] is not False
    ):
        raise HandoffRefusal(DIAGNOSTIC_SHAPE, "M02_DEVIATION_REPORT_AUTHORITY", row_id=row_id)
    return {
        "row_id": row_id,
        "row_source": SOURCE_M02,
        "expected": deviation_report["expected"],
        "proposed": deviation_report["proposed"],
        "candidate": deviation_report["candidate"],
        "deviation": deviation_report["deviation"],
        "deviation_class": deviation_report["deviation_class"],
        "verdict": deviation_report["verdict"],
        "execution_authorized": False,
        "promotion": False,
    }


def expected_rows_from_deviation(cases):
    """Sealed expected rows built from the real M02 deviation module.

    ``cases`` is a sequence of mappings ``{"row_id", "fixture", "candidate"}``
    (``candidate`` optional).  Each fixture goes through ``compare`` of the M02
    pilot reference candidate deviation module and is projected into one sealed
    expected row carrying its preserved ``row_digest``.
    """
    module = load_m02_deviation()
    if type(cases) not in (list, tuple):
        raise HandoffRefusal(DIAGNOSTIC_SHAPE, "CASES_NOT_A_SEQUENCE")
    rows = []
    seen = set()
    for case in cases:
        if type(case) is not dict or "row_id" not in case or "fixture" not in case:
            raise HandoffRefusal(DIAGNOSTIC_SHAPE, "CASE_SHAPE")
        row_id = _check_row_id(case["row_id"])
        if row_id in seen:
            raise HandoffRefusal(DIAGNOSTIC_SHAPE, "DUPLICATE_ROW_ID", row_id=row_id)
        seen.add(row_id)
        report = module.compare(case["fixture"], case.get("candidate"))
        rows.append(seal_expected_row(expected_row_payload(row_id, report)))
    return rows


def verify_expected_row(row):
    """Fail closed unless ``row`` carries its exact M02 expected-row digest.

    A missing, malformed or divergent digest is never accepted and never
    repaired: it raises :class:`HandoffRefusal` with the explicit mismatch
    diagnostic ``M02_EXPECTED_ROW_DIGEST_MISMATCH``.
    """
    if type(row) is not dict:
        raise HandoffRefusal(DIAGNOSTIC_SHAPE, "ROW_NOT_A_MAPPING")
    row_id = _check_row_id(row.get("row_id"))
    provided = row.get("row_digest")
    if provided is None or provided == "":
        raise HandoffRefusal(
            DIAGNOSTIC_DIGEST,
            DETAIL_MISSING,
            row_id=row_id,
            expected=None,
            observed=provided,
        )
    if type(provided) is not str or not HEX64.fullmatch(provided):
        raise HandoffRefusal(
            DIAGNOSTIC_DIGEST, DETAIL_INVALID, row_id=row_id, observed=repr(provided)
        )
    computed = row_digest(row_payload(row))
    if computed != provided:
        raise HandoffRefusal(
            DIAGNOSTIC_DIGEST,
            DETAIL_DIVERGENT,
            row_id=row_id,
            expected=computed,
            observed=provided,
        )
    return row_id


def build_byte_limit_handoff(expected_rows, byte_limit=None):
    """Handoff of the M02 expected rows to the M04 bounded-reader byte limit.

    Every expected row is digest-checked first (fail closed).  Rows are then
    admitted in input order against the configured byte limit used both as the
    per-row limit and as the handoff byte budget:

    * a row that still fits is reported ``COMPLETE`` with its preserved row
      digest and its own M04 bounded-reader byte-limit report;
    * a row that no longer fits is reported ``INCOMPLETE`` with explicit
      provenance (reason, bytes over, bounded-reader refusal) and its payload
      carried whole -- nothing is ever cut, so no silent truncation exists;
    * the handoff status is ``INCOMPLETE`` as soon as one expected row exceeds
      the configured byte limit, ``COMPLETE`` only when every row was consumed.

    A missing (or malformed, or divergent) expected-row digest raises
    ``HandoffRefusal`` with ``M02_EXPECTED_ROW_DIGEST_MISMATCH`` and no report
    is emitted at all.
    """
    reader = load_m04_reader()
    if byte_limit is None:
        byte_limit = reader.MAX_FILE
    try:
        limit = reader.check_file_limit(byte_limit)
    except Refusal as exc:
        raise HandoffRefusal(
            DIAGNOSTIC_LIMIT, "BYTE_LIMIT_OUT_OF_WINDOW", byte_limit=repr(byte_limit)
        ) from exc
    if type(expected_rows) not in (list, tuple):
        raise HandoffRefusal(DIAGNOSTIC_SHAPE, "EXPECTED_ROWS_NOT_A_SEQUENCE")
    rows = list(expected_rows)
    if not rows:
        raise HandoffRefusal(DIAGNOSTIC_SHAPE, "EXPECTED_ROWS_EMPTY")

    seen = set()
    for row in rows:
        row_id = verify_expected_row(row)
        if row_id in seen:
            raise HandoffRefusal(DIAGNOSTIC_SHAPE, "DUPLICATE_ROW_ID", row_id=row_id)
        seen.add(row_id)

    reported = []
    incomplete = []
    used = 0
    for row in rows:
        row_id = row["row_id"]
        preserved = row["row_digest"]
        size = row_encoded_bytes(row)
        if size <= limit and used + size <= limit:
            reported.append(
                {
                    "row_id": row_id,
                    "row": dict(row),
                    "row_digest": preserved,
                    "encoded_bytes": size,
                    "bounded_reader": reader.diagnose_file_limit(size, limit),
                    "status": STATUS_COMPLETE,
                    "truncated": False,
                }
            )
            used += size
            continue
        if size > limit:
            reason = REASON_ROW_EXCEEDS
            bytes_over = size - limit
            called = True
            try:
                reader.diagnose_file_limit(size, limit)
            except Refusal as exc:
                refusal = str(exc)
            else:  # pragma: no cover - the reader refuses every oversized row
                refusal = None
        else:
            reason = REASON_ROWS_EXCEED
            bytes_over = size - (limit - used)
            called = False
            refusal = None
        incomplete.append(
            {
                "row_id": row_id,
                "row": dict(row),
                "row_digest": preserved,
                "encoded_bytes": size,
                "status": STATUS_INCOMPLETE,
                "reason": reason,
                "provenance": {
                    "row_source": SOURCE_M02,
                    "caller": CALLER_M04,
                    "byte_limit": limit,
                    "bytes_over": bytes_over,
                    "bounded_reader_called": called,
                    "bounded_reader_refusal": refusal,
                    "row_digest_preserved": True,
                    "payload": PAYLOAD_FULL,
                    "reported_complete": False,
                },
                "truncated": False,
            }
        )

    body = {
        "schema": SCHEMA,
        "source": SOURCE_M02,
        "caller": CALLER_M04,
        "mode": MODE,
        "scope": SCOPE,
        "byte_limit": limit,
        "status": STATUS_COMPLETE if not incomplete else STATUS_INCOMPLETE,
        "rows_received": len(rows),
        "rows_reported": reported,
        "rows_incomplete": incomplete,
        "row_digests": {row["row_id"]: row["row_digest"] for row in rows},
        "bytes_received": sum(row_encoded_bytes(row) for row in rows),
        "bytes_reported": used,
        "bytes_incomplete": sum(entry["encoded_bytes"] for entry in incomplete),
        "truncated": False,
        "silent_truncation": False,
        "execution_authorized": False,
        "promotion": False,
    }
    return dict(body, handoff_sha256=digest(canonical(body).encode("utf-8")))


def verify_handoff(report):
    """Recheck a handoff report from its own fields; fail closed on any drift."""
    reader = load_m04_reader()
    if type(report) is not dict or set(report) != set(REPORT_KEYS):
        raise HandoffRefusal(DIAGNOSTIC_VERIFY, "REPORT_SHAPE")
    if (
        report["schema"] != SCHEMA
        or report["source"] != SOURCE_M02
        or report["caller"] != CALLER_M04
        or report["mode"] != MODE
        or report["scope"] != SCOPE
    ):
        raise HandoffRefusal(DIAGNOSTIC_VERIFY, "REPORT_IDENTITY")
    try:
        limit = reader.check_file_limit(report["byte_limit"])
    except Refusal as exc:
        raise HandoffRefusal(DIAGNOSTIC_VERIFY, "REPORT_BYTE_LIMIT") from exc
    if report["status"] not in STATUSES:
        raise HandoffRefusal(DIAGNOSTIC_VERIFY, "REPORT_STATUS")

    reported = report["rows_reported"]
    incomplete = report["rows_incomplete"]
    if type(reported) is not list or type(incomplete) is not list:
        raise HandoffRefusal(DIAGNOSTIC_VERIFY, "REPORT_ROWS_SHAPE")
    if report["rows_received"] != len(reported) + len(incomplete) or not (
        reported or incomplete
    ):
        raise HandoffRefusal(DIAGNOSTIC_VERIFY, "REPORT_ROWS_COUNT")
    if (report["status"] == STATUS_COMPLETE) != (not incomplete):
        raise HandoffRefusal(DIAGNOSTIC_VERIFY, "REPORT_STATUS_INCONSISTENT")
    if report["status"] == STATUS_COMPLETE and not reported:
        raise HandoffRefusal(DIAGNOSTIC_VERIFY, "REPORT_STATUS_INCONSISTENT")

    digests = report["row_digests"]
    if type(digests) is not dict:
        raise HandoffRefusal(DIAGNOSTIC_VERIFY, "REPORT_ROW_DIGESTS_SHAPE")

    seen_ids = set()
    bytes_reported = 0
    bytes_incomplete = 0

    def _check_common(entry, keys):
        if type(entry) is not dict or set(entry) != set(keys):
            raise HandoffRefusal(DIAGNOSTIC_VERIFY, "ROW_ENTRY_SHAPE")
        row = entry["row"]
        if type(row) is not dict or entry["truncated"] is not False:
            raise HandoffRefusal(DIAGNOSTIC_VERIFY, "ROW_ENTRY_TRUNCATED")
        row_id = _check_row_id(entry["row_id"])
        if row_id in seen_ids:
            raise HandoffRefusal(DIAGNOSTIC_VERIFY, "ROW_ENTRY_DUPLICATE", row_id=row_id)
        seen_ids.add(row_id)
        if row.get("row_id") != row_id:
            raise HandoffRefusal(DIAGNOSTIC_VERIFY, "ROW_ENTRY_IDENTITY", row_id=row_id)
        # Row digest preservation: the M02 digest travels unchanged and exact.
        if entry["row_digest"] != row.get("row_digest"):
            raise HandoffRefusal(DIAGNOSTIC_VERIFY, "ROW_DIGEST_NOT_PRESERVED", row_id=row_id)
        if digests.get(row_id) != entry["row_digest"]:
            raise HandoffRefusal(DIAGNOSTIC_VERIFY, "ROW_DIGEST_NOT_PRESERVED", row_id=row_id)
        verify_expected_row(row)
        size = row_encoded_bytes(row)
        if entry["encoded_bytes"] != size:
            raise HandoffRefusal(DIAGNOSTIC_VERIFY, "ROW_ENCODED_BYTES", row_id=row_id)
        return size

    for entry in reported:
        if entry["status"] != STATUS_COMPLETE:
            raise HandoffRefusal(DIAGNOSTIC_VERIFY, "REPORTED_ROW_STATUS")
        size = _check_common(entry, REPORTED_ROW_KEYS)
        bounded = entry["bounded_reader"]
        try:
            reader.verify_limit_report(bounded)
        except Refusal as exc:
            raise HandoffRefusal(DIAGNOSTIC_VERIFY, "BOUNDED_READER_REPORT") from exc
        if (
            bounded["injected_size_bytes"] != size
            or bounded["applicable_limit_bytes"] != limit
        ):
            raise HandoffRefusal(DIAGNOSTIC_VERIFY, "BOUNDED_READER_REPORT")
        bytes_reported += size

    for entry in incomplete:
        if entry["status"] != STATUS_INCOMPLETE:
            raise HandoffRefusal(DIAGNOSTIC_VERIFY, "INCOMPLETE_ROW_STATUS")
        size = _check_common(entry, INCOMPLETE_ROW_KEYS)
        if entry["reason"] not in REASONS:
            raise HandoffRefusal(DIAGNOSTIC_VERIFY, "INCOMPLETE_ROW_REASON")
        provenance = entry["provenance"]
        if type(provenance) is not dict or set(provenance) != set(PROVENANCE_KEYS):
            raise HandoffRefusal(DIAGNOSTIC_VERIFY, "INCOMPLETE_ROW_PROVENANCE")
        if (
            provenance["row_source"] != SOURCE_M02
            or provenance["caller"] != CALLER_M04
            or provenance["byte_limit"] != limit
            or provenance["row_digest_preserved"] is not True
            or provenance["payload"] != PAYLOAD_FULL
            or provenance["reported_complete"] is not False
        ):
            raise HandoffRefusal(DIAGNOSTIC_VERIFY, "INCOMPLETE_ROW_PROVENANCE")
        bytes_over = provenance["bytes_over"]
        if type(bytes_over) is not int or bytes_over <= 0:
            raise HandoffRefusal(DIAGNOSTIC_VERIFY, "INCOMPLETE_ROW_BYTES_OVER")
        if entry["reason"] == REASON_ROW_EXCEEDS:
            if (
                size <= limit
                or provenance["bounded_reader_called"] is not True
                or not provenance["bounded_reader_refusal"]
            ):
                raise HandoffRefusal(DIAGNOSTIC_VERIFY, "INCOMPLETE_ROW_OVERFLOW")
        elif (
            size > limit
            or provenance["bounded_reader_called"] is not False
            or provenance["bounded_reader_refusal"] is not None
        ):
            raise HandoffRefusal(DIAGNOSTIC_VERIFY, "INCOMPLETE_ROW_BUDGET")
        bytes_incomplete += size

    if seen_ids != set(digests):
        raise HandoffRefusal(DIAGNOSTIC_VERIFY, "REPORT_ROW_COVERAGE")
    if (
        report["bytes_reported"] != bytes_reported
        or report["bytes_incomplete"] != bytes_incomplete
        or report["bytes_received"] != bytes_reported + bytes_incomplete
        or bytes_reported > limit
    ):
        raise HandoffRefusal(DIAGNOSTIC_VERIFY, "REPORT_BYTES")
    if (
        report["truncated"] is not False
        or report["silent_truncation"] is not False
        or report["execution_authorized"] is not False
        or report["promotion"] is not False
    ):
        raise HandoffRefusal(DIAGNOSTIC_VERIFY, "REPORT_FLAGS")
    attested = {key: report[key] for key in REPORT_KEYS if key != "handoff_sha256"}
    if report["handoff_sha256"] != digest(canonical(attested).encode("utf-8")):
        raise HandoffRefusal(DIAGNOSTIC_VERIFY, "REPORT_ATTESTATION")
    return True


def format_handoff(report):
    """Single-line rendering of the handoff status and its byte accounting."""
    verify_handoff(report)
    return (
        "{schema} source={source} caller={caller} status={status} "
        "rows_received={received} rows_reported={reported} rows_incomplete={incomplete} "
        "byte_limit={limit} bytes_received={bytes_received} "
        "bytes_reported={bytes_reported} bytes_incomplete={bytes_incomplete} "
        "truncated=false silent_truncation=false"
    ).format(
        schema=report["schema"],
        source=report["source"],
        caller=report["caller"],
        status=report["status"],
        received=report["rows_received"],
        reported=len(report["rows_reported"]),
        incomplete=len(report["rows_incomplete"]),
        limit=report["byte_limit"],
        bytes_received=report["bytes_received"],
        bytes_reported=report["bytes_reported"],
        bytes_incomplete=report["bytes_incomplete"],
    )


_FIXTURE_HIGH_B = json.dumps(
    [
        {"id": "A", "autorise": True, "preuve": True, "priorite": 1, "note": "tache A"},
        {"id": "B", "autorise": True, "preuve": True, "priorite": 3, "note": "tache B"},
    ]
)


def main(argv=None):
    """Demo handoff over two synthetic M02 deviation cases (no external effect)."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--byte-limit", type=int, default=None)
    args = parser.parse_args(argv)
    rows = expected_rows_from_deviation(
        [
            {"row_id": "row_match", "fixture": _FIXTURE_HIGH_B, "candidate": "B"},
            {"row_id": "row_mismatch", "fixture": _FIXTURE_HIGH_B, "candidate": "A"},
        ]
    )
    report = build_byte_limit_handoff(rows, args.byte_limit)
    print(json.dumps(report, sort_keys=True))
    return 0 if report["status"] == STATUS_COMPLETE else 1


if __name__ == "__main__":
    sys.exit(main())
