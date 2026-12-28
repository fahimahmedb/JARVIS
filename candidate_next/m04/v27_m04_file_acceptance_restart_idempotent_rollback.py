"""M04/F04 restart-safe, idempotent file acceptance with rollback evidence.

A caller submits a source file and its receipt to :class:`FileAcceptanceJourney`.
The request is fully validated before the first write.  A new request is then
persisted as STAGED, together with deterministic rollback evidence, before one
atomic rename commits the accepted file.  Replaying the request after a restart
finishes a STAGED record or returns an already COMMITTED record without writing
anything.  The per-request ``acceptance_count`` therefore remains one.

Only the caller-supplied store is mutated.  The source is read once for a new
request; recovery uses the staged bytes, so a caller may remove its source after
staging.  There is no network, wall clock, secret, production mutation or
product-qualification claim.  This is an isolated DEV component.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import pathlib
import re
import tempfile

REQUEST_SCHEMA = "jarvis.m04.file-acceptance-request.v1"
RECEIPT_SCHEMA = "jarvis.m04.file-acceptance-receipt.v1"
LEDGER_SCHEMA = "jarvis.m04.file-acceptance-ledger.v1"
ROLLBACK_SCHEMA = "jarvis.m04.file-acceptance-rollback.v1"
RESULT_SCHEMA = "jarvis.m04.file-acceptance-result.v1"

STAGED = "STAGED"
COMMITTED = "COMMITTED"
MAX_FILE_BYTES = 1_048_576
MAX_LEDGER_BYTES = 1_048_576
MAX_ACCEPTANCES = 100

_REQUEST_FIELDS = frozenset({"schema", "request_id", "source_path", "receipt"})
_RECEIPT_FIELDS = frozenset({"schema", "receipt_id", "file_sha256"})
_LEDGER_FIELDS = frozenset({"schema", "acceptances"})
_RECORD_FIELDS = frozenset({"request", "request_sha256", "status", "rollback_sha256"})
_ROLLBACK_FIELDS = frozenset({
    "schema", "request_id", "request_sha256", "receipt", "accepted_path",
    "accepted_sha256", "prior_state", "rollback_operation",
})
_ID = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}\Z")
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")


class _Reject(Exception):
    def __init__(self, reason, violations=()):
        super().__init__(reason)
        self.reason = reason
        self.violations = list(violations)


def _violation(code, path):
    return {"code": code, "path": path}


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False)


def _json_bytes(value):
    return (_canonical(value) + "\n").encode("utf-8")


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def request_sha256(request):
    """Stable idempotency identity for an already schema-valid request."""
    return _sha256(_canonical(request).encode("utf-8"))


def _request_violations(request):
    problems = []
    if type(request) is not dict:
        return [_violation("WRONG_TYPE", "$")]
    for field in sorted(_REQUEST_FIELDS - set(request)):
        problems.append(_violation("MISSING_FIELD", "$." + field))
    for field in sorted(set(request) - _REQUEST_FIELDS):
        problems.append(_violation("UNKNOWN_FIELD", "$." + field))
    if "schema" in request and request["schema"] != REQUEST_SCHEMA:
        problems.append(_violation("INVALID_SCHEMA", "$.schema"))
    if "request_id" in request:
        value = request["request_id"]
        if type(value) is not str or not _ID.fullmatch(value):
            problems.append(_violation("INVALID_REQUEST_ID", "$.request_id"))
    if "source_path" in request:
        value = request["source_path"]
        if (type(value) is not str or not value or len(value) > 4096
                or "\x00" in value):
            problems.append(_violation("INVALID_SOURCE_PATH", "$.source_path"))
    if "receipt" in request:
        receipt = request["receipt"]
        if type(receipt) is not dict:
            problems.append(_violation("WRONG_TYPE", "$.receipt"))
        else:
            for field in sorted(_RECEIPT_FIELDS - set(receipt)):
                problems.append(_violation("MISSING_FIELD", "$.receipt." + field))
            for field in sorted(set(receipt) - _RECEIPT_FIELDS):
                problems.append(_violation("UNKNOWN_FIELD", "$.receipt." + field))
            if "schema" in receipt and receipt["schema"] != RECEIPT_SCHEMA:
                problems.append(_violation("INVALID_SCHEMA", "$.receipt.schema"))
            if "receipt_id" in receipt:
                value = receipt["receipt_id"]
                if type(value) is not str or not _ID.fullmatch(value):
                    problems.append(_violation("INVALID_RECEIPT_ID", "$.receipt.receipt_id"))
            if "file_sha256" in receipt:
                value = receipt["file_sha256"]
                if type(value) is not str or not _SHA256.fullmatch(value):
                    problems.append(_violation("INVALID_FILE_SHA256", "$.receipt.file_sha256"))
    return problems


def _validate_request(request):
    problems = _request_violations(request)
    if problems:
        raise _Reject("INVALID_REQUEST", problems)


def _new_ledger():
    return {"schema": LEDGER_SCHEMA, "acceptances": []}


def _no_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError("non-finite JSON constant: " + value)


def _decode_json(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=_no_duplicate_keys,
                      parse_constant=_reject_constant)


def _paths(request_id):
    return {
        "accepted": "accepted/" + request_id + ".file",
        "staged": "staging/" + request_id + ".file",
        "rollback": "rollback/" + request_id + ".json",
    }


def _rollback_document(request, digest):
    request_id = request["request_id"]
    return {
        "schema": ROLLBACK_SCHEMA,
        "request_id": request_id,
        "request_sha256": digest,
        "receipt": copy.deepcopy(request["receipt"]),
        "accepted_path": _paths(request_id)["accepted"],
        "accepted_sha256": request["receipt"]["file_sha256"],
        "prior_state": "ABSENT",
        "rollback_operation": "REMOVE_COMMITTED_FILE",
    }


def _result(request_id, status, *, accepted=False, duplicate=False, recovered=False,
            acceptance_count=0, evidence=None, reason=None, violations=()):
    paths = _paths(request_id) if request_id is not None else {}
    return {
        "schema": RESULT_SCHEMA,
        "status": status,
        "reason": reason,
        "request_id": request_id,
        "accepted": accepted,
        "duplicate": duplicate,
        "recovered": recovered,
        "acceptance_count": acceptance_count,
        "accepted_path": paths.get("accepted"),
        "rollback_path": paths.get("rollback"),
        "rollback_evidence_retained": evidence is not None,
        "rollback_evidence": copy.deepcopy(evidence),
        "violations": copy.deepcopy(list(violations)),
    }


class FileAcceptanceJourney:
    """Durable file-acceptance journey rooted at one isolated caller directory."""

    def __init__(self, store_dir):
        if not isinstance(store_dir, (str, pathlib.PurePath)):
            raise TypeError("store_dir must be a path or string")
        self.store_dir = pathlib.Path(store_dir)
        self.ledger_path = self.store_dir / "ledger.json"

    def _path(self, relative):
        return self.store_dir / pathlib.PurePosixPath(relative)

    def _read_bounded(self, path, limit=MAX_FILE_BYTES):
        with open(path, "rb") as handle:
            data = handle.read(limit + 1)
        if len(data) > limit:
            raise _Reject("FILE_TOO_LARGE")
        return data

    def _atomic_write(self, path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(prefix=".acceptance-", dir=path.parent)
        try:
            with os.fdopen(descriptor, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
        except BaseException:
            try:
                os.unlink(temporary)
            except OSError:
                pass
            raise

    def _write_ledger(self, ledger):
        payload = _json_bytes(ledger)
        if len(payload) > MAX_LEDGER_BYTES:
            raise _Reject("LEDGER_TOO_LARGE")
        self._atomic_write(self.ledger_path, payload)

    def _load_ledger(self):
        try:
            raw = self._read_bounded(self.ledger_path, MAX_LEDGER_BYTES)
        except FileNotFoundError:
            return _new_ledger()
        try:
            ledger = _decode_json(raw)
        except (UnicodeError, ValueError, RecursionError) as exc:
            raise _Reject("LEDGER_UNDECODABLE") from exc
        self._validate_ledger(ledger)
        return ledger

    def _validate_ledger(self, ledger):
        if type(ledger) is not dict or set(ledger) != _LEDGER_FIELDS:
            raise _Reject("LEDGER_INVALID")
        if ledger["schema"] != LEDGER_SCHEMA or type(ledger["acceptances"]) is not list:
            raise _Reject("LEDGER_INVALID")
        records = ledger["acceptances"]
        if len(records) > MAX_ACCEPTANCES:
            raise _Reject("LEDGER_INVALID")
        seen = set()
        for record in records:
            if type(record) is not dict or set(record) != _RECORD_FIELDS:
                raise _Reject("LEDGER_INVALID")
            request = record["request"]
            if _request_violations(request):
                raise _Reject("LEDGER_INVALID")
            if record["request_sha256"] != request_sha256(request):
                raise _Reject("LEDGER_INVALID")
            if record["status"] not in (STAGED, COMMITTED):
                raise _Reject("LEDGER_INVALID")
            rollback_sha = record["rollback_sha256"]
            if type(rollback_sha) is not str or not _SHA256.fullmatch(rollback_sha):
                raise _Reject("LEDGER_INVALID")
            request_id = request["request_id"]
            if request_id in seen:
                raise _Reject("LEDGER_INVALID")
            seen.add(request_id)

    def _verify_evidence(self, record):
        request = record["request"]
        path = self._path(_paths(request["request_id"])["rollback"])
        try:
            raw = self._read_bounded(path, MAX_LEDGER_BYTES)
        except FileNotFoundError as exc:
            raise _Reject("ROLLBACK_EVIDENCE_MISSING") from exc
        if _sha256(raw) != record["rollback_sha256"]:
            raise _Reject("ROLLBACK_EVIDENCE_MISMATCH")
        try:
            evidence = _decode_json(raw)
        except (UnicodeError, ValueError, RecursionError) as exc:
            raise _Reject("ROLLBACK_EVIDENCE_INVALID") from exc
        if (type(evidence) is not dict or set(evidence) != _ROLLBACK_FIELDS
                or evidence != _rollback_document(request, record["request_sha256"])):
            raise _Reject("ROLLBACK_EVIDENCE_INVALID")
        return evidence

    def _verify_accepted(self, request):
        relative = _paths(request["request_id"])["accepted"]
        try:
            data = self._read_bounded(self._path(relative))
        except FileNotFoundError as exc:
            raise _Reject("ACCEPTED_FILE_MISSING") from exc
        if _sha256(data) != request["receipt"]["file_sha256"]:
            raise _Reject("ACCEPTED_FILE_MISMATCH")

    @staticmethod
    def _commit_staged(staged_path, accepted_path):
        """The sole commit operation: one atomic rename, never a second copy."""
        os.replace(staged_path, accepted_path)

    def _commit_record(self, ledger, record, recovered):
        request = record["request"]
        request_id = request["request_id"]
        paths = _paths(request_id)
        staged_path = self._path(paths["staged"])
        accepted_path = self._path(paths["accepted"])
        evidence = self._verify_evidence(record)
        staged_exists = staged_path.exists()
        accepted_exists = accepted_path.exists()
        if staged_exists and accepted_exists:
            raise _Reject("AMBIGUOUS_STAGED_STATE")
        if not staged_exists and not accepted_exists:
            raise _Reject("STAGED_FILE_MISSING")
        if staged_exists:
            staged = self._read_bounded(staged_path)
            if _sha256(staged) != request["receipt"]["file_sha256"]:
                raise _Reject("STAGED_FILE_MISMATCH")
            accepted_path.parent.mkdir(parents=True, exist_ok=True)
            self._commit_staged(staged_path, accepted_path)
        self._verify_accepted(request)
        record["status"] = COMMITTED
        self._write_ledger(ledger)
        return _result(request_id, COMMITTED, accepted=True, recovered=recovered,
                       acceptance_count=1, evidence=evidence)

    def _replay(self, ledger, record):
        request = record["request"]
        request_id = request["request_id"]
        if record["status"] == STAGED:
            return self._commit_record(ledger, record, recovered=True)
        paths = _paths(request_id)
        if self._path(paths["staged"]).exists():
            raise _Reject("AMBIGUOUS_COMMITTED_STATE")
        evidence = self._verify_evidence(record)
        self._verify_accepted(request)
        return _result(request_id, "REPLAYED", accepted=True, duplicate=True,
                       acceptance_count=1, evidence=evidence)

    def _fresh(self, ledger, request, digest):
        if len(ledger["acceptances"]) >= MAX_ACCEPTANCES:
            raise _Reject("LEDGER_FULL")
        request_id = request["request_id"]
        paths = _paths(request_id)
        if any(self._path(paths[key]).exists() for key in paths):
            raise _Reject("ORPHANED_ACCEPTANCE_STATE")
        try:
            source = self._read_bounded(pathlib.Path(request["source_path"]))
        except FileNotFoundError as exc:
            raise _Reject("SOURCE_FILE_MISSING") from exc
        if _sha256(source) != request["receipt"]["file_sha256"]:
            raise _Reject("RECEIPT_FILE_MISMATCH")
        evidence = _rollback_document(request, digest)
        evidence_raw = _json_bytes(evidence)
        record = {
            "request": copy.deepcopy(request),
            "request_sha256": digest,
            "status": STAGED,
            "rollback_sha256": _sha256(evidence_raw),
        }
        # Durable staging and rollback evidence precede the sole commit rename.
        self._atomic_write(self._path(paths["staged"]), source)
        self._atomic_write(self._path(paths["rollback"]), evidence_raw)
        ledger["acceptances"].append(record)
        self._write_ledger(ledger)
        return self._commit_record(ledger, record, recovered=False)

    def submit(self, request):
        """Submit or replay one request; malformed input never mutates the store.

        ``KeyboardInterrupt`` and other process-crash surrogates deliberately
        propagate.  A later instance over the same store can therefore exercise
        the real recovery path rather than an in-memory rollback simulation.
        """
        request_id = request.get("request_id") if type(request) is dict else None
        if type(request_id) is not str or not _ID.fullmatch(request_id):
            request_id = None
        try:
            _validate_request(request)
            digest = request_sha256(request)
            request_id = request["request_id"]
            ledger = self._load_ledger()
            matches = [record for record in ledger["acceptances"]
                       if record["request"]["request_id"] == request_id]
            if matches:
                record = matches[0]
                if record["request_sha256"] != digest:
                    raise _Reject("REQUEST_ID_CONFLICT")
                return self._replay(ledger, record)
            return self._fresh(ledger, request, digest)
        except _Reject as exc:
            return _result(request_id, "REJECTED", reason=exc.reason,
                           violations=exc.violations)
        except OSError:
            return _result(request_id, "REJECTED", reason="STORE_IO_ERROR")

    def acceptance_count(self, request_id):
        """Return zero or one committed acceptance for a well-formed request id."""
        if type(request_id) is not str or not _ID.fullmatch(request_id):
            raise ValueError("invalid request_id")
        ledger = self._load_ledger()
        return sum(record["status"] == COMMITTED
                   and record["request"]["request_id"] == request_id
                   for record in ledger["acceptances"])


def submit_file_acceptance(request, store_dir):
    """Functional entry point; each call is equivalent to a fresh process."""
    return FileAcceptanceJourney(store_dir).submit(request)


# Concise alias for a real caller whose operation is simply "accept this file".
accept_file = submit_file_acceptance


__all__ = [
    "COMMITTED", "FileAcceptanceJourney",
    "LEDGER_SCHEMA", "MAX_ACCEPTANCES", "MAX_FILE_BYTES", "MAX_LEDGER_BYTES",
    "RECEIPT_SCHEMA", "REQUEST_SCHEMA", "RESULT_SCHEMA", "ROLLBACK_SCHEMA",
    "STAGED", "accept_file", "request_sha256", "submit_file_acceptance",
]
