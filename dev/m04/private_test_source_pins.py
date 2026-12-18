"""Opt-in DEV: attach authenticated archive citations to their admitted file pins.

Server-private, for one current signed readback. The server validates the native
row and the signed question before calling this helper. It opens no document,
never infers an execution identity, and issues no execution or release right.
"""
from dataclasses import dataclass, field

from dev.m04.authorized_decision_facts import archived_tests_for_tool
from dev.m04.bound_tool_advice import ROLES, TOOLS, active, hex64
from dev.m04.scoped_documentary_advice import AdmittedToolQuestion, for_admitted_tool
from jarvis.authorized_document_reader import bind
from jarvis.authorized_documents import RECEIPT
from jarvis.core import Refusal, canonical, digest

_PATH_BY_ALIAS = {alias: path for path, (alias, stage) in ROLES.items() if stage == "TEST"}
_RECEIPT_FIELDS = {"schema", "result", "lease", "observation_sha256", "receipt_sha256"}


@dataclass(frozen=True)
class ArchiveTestSource:
    """Private server object, not a wire, statement of use or action scope."""
    ref: tuple[str, int]
    outcome: str
    receipt_sha256: str = field(repr=False)
    request_sha256: str = field(repr=False)
    commit: str = field(repr=False)
    source_blob_oid: str = field(repr=False)
    source_sha256: str = field(repr=False)
    kind: str = "ARCHIVED_TEST"


def archive_pins_for_admitted_question(admitted, native_recheck, *, question,
                                        verified_request, native_receipt, may_release,
                                        tests_only=False):
    """Reuse the current authenticated citation; retain private pins for server review.

    The caller obtains verified_request/native_receipt from the sealed Store row,
    not model text, client inputs, counters, an alias, or an external digest.
    question is from the trusted signed-question controller and is not an
    admission to read bodies. A missing SHA-256 suppresses the pin-backed set
    without altering the ordinary public archive view. The optional
    tests_only mode omits non-TEST references for this private purpose.
    """
    if type(tests_only) is not bool or not active(may_release):
        return None
    try:
        if (type(native_receipt) is not dict or set(native_receipt) != _RECEIPT_FIELDS
                or native_receipt["schema"] != RECEIPT or not hex64(native_receipt["observation_sha256"])
                or type(native_recheck) is not dict):
            return None
        rq, lease = bind(verified_request, native_receipt["lease"])
        rec_sha = native_receipt["receipt_sha256"]
        actual = digest(canonical({k: v for k, v in native_receipt.items()
                                   if k != "receipt_sha256"}).encode("utf-8"))
        if (not hex64(rec_sha) or actual != rec_sha or native_recheck.get("receipt_sha256") != rec_sha
                or lease["task_id"] != native_recheck.get("task_id")
                or canonical(native_receipt["result"]) != canonical(native_recheck.get("result"))):
            return None
        if tests_only:
            # Same trusted question, same current readback; this branch
            # never exports a PLAN or DELIVERY fact or authorizes execution.
            if (type(question) is not AdmittedToolQuestion or question.tool not in TOOLS
                    or question.task_id != native_recheck["task_id"]
                    or question.receipt_sha256 != rec_sha):
                return None
            archived=archived_tests_for_tool(admitted,native_recheck,tool=question.tool,may_release=may_release)
            if archived is None:
                return None
            state,refs=archived["state"],archived["references"]
        else:
            advice=for_admitted_tool(admitted,native_recheck,question=question,may_release=may_release)
            if advice is None:
                return None
            state,refs=advice["etat_du_test"],advice["justifications"]
        if state in ("NON_ETABLI", "IDENTITE_CONTRADICTOIRE"):
            return () if active(may_release) else None
        files = {f["path"]: f for f in rq["files"]}
        pins = []
        for fact in refs:
            ref = fact["ref"]
            if fact["stage"] != "TEST" or fact["constat"] not in ("PASS", "FAIL"):
                return None
            source = files.get(_PATH_BY_ALIAS.get(ref["source"]))
            if source is None or not hex64(source.get("sha256")):
                return () if active(may_release) else None
            pins.append(ArchiveTestSource((ref["source"], ref["ligne"]), fact["constat"],
                         rec_sha, lease["request_sha256"], rq["commit"],
                         source["blob_oid"], source["sha256"]))
        return tuple(pins) if active(may_release) else None
    except (Refusal, ValueError, TypeError, KeyError, AttributeError, RecursionError):
        return None
