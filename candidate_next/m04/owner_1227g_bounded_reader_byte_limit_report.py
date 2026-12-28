"""Per-file documentary byte-limit report for check_file_limit (M04).

Mission: read the versioned ``check_file_limit`` interface and report, per
file, the injected size, the applicable per-file byte limit, and the absence
of any size measurement — without opening, stat-ing or reading a file.

Reused versioned contracts (jarvis/authorized_document_reader.py):
``check_file_limit`` validates the applicable limit, ``MAX_FILE`` /
``L06_MAX_FILE`` bound the admissible limit window, ``path_ok`` is the
document path predicate, and ``jarvis.core.Refusal`` is the refusal type.
Reports are self-attested with the canonical SHA-256 pattern already used by
the versioned reader's observation payloads. Sizes are always injected by the
caller (controller-owned loader boundary); they are never measured here.
"""
from __future__ import annotations

import pathlib
import sys

_REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from jarvis.authorized_document_reader import (  # noqa: E402
    L06_MAX_FILE,
    MAX_FILE,
    check_file_limit,
    path_ok,
)
from jarvis.core import Refusal, canonical, digest  # noqa: E402

REPORT_SCHEMA = "JARVIS-M04-FILE-LIMIT-DIAGNOSTIC/1"
BATCH_SCHEMA = "JARVIS-M04-FILE-LIMIT-BATCH/1"
NO_MEASUREMENT = "NOT_PERFORMED"
REPORT_KEYS = {
    "schema",
    "injected_size_bytes",
    "applicable_limit_bytes",
    "limit_window_bytes",
    "size_measurement",
    "file_read",
    "headroom_bytes",
    "report_sha256",
}
BATCH_KEYS = {"schema", "applicable_limit_bytes", "files", "batch_sha256"}


def _refuse(reason):
    raise Refusal("M04_FILE_LIMIT_REPORT_" + reason)


def _attest(body):
    return digest(canonical(body).encode("utf-8"))


def diagnose_file_limit(injected_size, max_file_bytes=MAX_FILE):
    """Return the per-file diagnostic without reading any file.

    The applicable limit goes through the versioned ``check_file_limit``.
    A boolean, an absent (non-int) size, a negative value or a value above the
    applicable limit is refused; absence of size is never coerced to zero.
    """
    limit = check_file_limit(max_file_bytes)
    if type(injected_size) is bool:
        _refuse("SIZE_BOOL")
    if type(injected_size) is not int:
        _refuse("SIZE_ABSENT_OR_NON_INT")
    if injected_size < 0:
        _refuse("SIZE_NEGATIVE")
    if injected_size > limit:
        _refuse("SIZE_OVERFLOW")
    body = {
        "schema": REPORT_SCHEMA,
        "injected_size_bytes": injected_size,
        "applicable_limit_bytes": limit,
        "limit_window_bytes": {"floor": MAX_FILE, "ceiling": L06_MAX_FILE},
        "size_measurement": NO_MEASUREMENT,
        "file_read": False,
        "headroom_bytes": limit - injected_size,
    }
    return dict(body, report_sha256=_attest(body))


def verify_limit_report(report):
    """Recheck a report from its own fields; raise Refusal on any drift."""
    if type(report) is not dict or set(report) != REPORT_KEYS:
        _refuse("REPORT_SHAPE")
    if report["schema"] != REPORT_SCHEMA:
        _refuse("REPORT_SCHEMA")
    size = report["injected_size_bytes"]
    if type(size) is bool or type(size) is not int or size < 0:
        _refuse("REPORT_SIZE")
    limit = report["applicable_limit_bytes"]
    if type(limit) is bool or type(limit) is not int or not (MAX_FILE <= limit <= L06_MAX_FILE):
        _refuse("REPORT_LIMIT")
    if size > limit:
        _refuse("REPORT_SIZE")
    if report["limit_window_bytes"] != {"floor": MAX_FILE, "ceiling": L06_MAX_FILE}:
        _refuse("REPORT_WINDOW")
    if report["headroom_bytes"] != limit - size:
        _refuse("REPORT_HEADROOM")
    if report["size_measurement"] != NO_MEASUREMENT or report["file_read"] is not False:
        _refuse("REPORT_MEASUREMENT")
    if report["report_sha256"] != _attest(
        {key: report[key] for key in REPORT_KEYS if key != "report_sha256"}
    ):
        _refuse("REPORT_ATTESTATION")
    return True


def format_limit_report(report):
    """Single-line rendering of the injected size, limit and absent measure."""
    verify_limit_report(report)
    return (
        "{schema} injected_size_bytes={size} applicable_limit_bytes={limit} "
        "headroom_bytes={headroom} size_measurement={measurement} file_read=false"
    ).format(
        schema=report["schema"],
        size=report["injected_size_bytes"],
        limit=report["applicable_limit_bytes"],
        headroom=report["headroom_bytes"],
        measurement=report["size_measurement"],
    )


def diagnose_files(injected_sizes, max_file_bytes=MAX_FILE):
    """Per-file batch: one validated diagnostic per document path."""
    limit = check_file_limit(max_file_bytes)
    if type(injected_sizes) is not dict or not injected_sizes:
        _refuse("BATCH_SHAPE")
    files = {}
    for name, size in injected_sizes.items():
        if type(name) is not str or not path_ok(name):
            _refuse("BATCH_FILE_NAME")
        files[name] = diagnose_file_limit(size, limit)
    body = {
        "schema": BATCH_SCHEMA,
        "applicable_limit_bytes": limit,
        "files": files,
    }
    return dict(body, batch_sha256=_attest(body))


def verify_file_batch(batch):
    """Recheck a per-file batch including every nested per-file report."""
    if type(batch) is not dict or set(batch) != BATCH_KEYS:
        _refuse("BATCH_REPORT_SHAPE")
    if batch["schema"] != BATCH_SCHEMA:
        _refuse("BATCH_REPORT_SCHEMA")
    limit = batch["applicable_limit_bytes"]
    if type(limit) is bool or type(limit) is not int or not (MAX_FILE <= limit <= L06_MAX_FILE):
        _refuse("BATCH_REPORT_LIMIT")
    files = batch["files"]
    if type(files) is not dict or not files:
        _refuse("BATCH_REPORT_FILES")
    for name, report in files.items():
        if type(name) is not str or not path_ok(name):
            _refuse("BATCH_REPORT_FILE_NAME")
        verify_limit_report(report)
    if batch["batch_sha256"] != _attest(
        {key: batch[key] for key in BATCH_KEYS if key != "batch_sha256"}
    ):
        _refuse("BATCH_REPORT_ATTESTATION")
    return True


if __name__ == "__main__":
    demo = diagnose_file_limit(MAX_FILE)
    print(format_limit_report(demo))
