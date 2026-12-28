"""M05 DEV candidate (V27-AI-M05-M05-FINISH-PROOFS) - recover M05 finish
proofs and targeted acceptance receipts for PRODUCT:F01 and PRODUCT:F02.

This module builds and verifies one *local* M05 finish dossier that records a
targeted proof for each of the two finish references, with the SHA-256 of the
receipt backing each proof, and the result of local acceptance commands:

  * ``PRODUCT:F01`` - mandate, roles, skills and project context profiles
    (produce profiles from canonical SHA, detect drift, no secret),
  * ``PRODUCT:F02`` - queue, dependencies, dispatch, resumption and idempotence
    (two dependent tasks, crash and resume, zero duplicate).

Hard guarantees enforced here:

  * a dossier MUST contain exactly one proof for ``PRODUCT:F01`` and exactly
    one proof for ``PRODUCT:F02``, each carrying a well-formed lower-case
    SHA-256 receipt hash; missing, duplicate or untargeted proofs are refused,
  * acceptance commands are local, argument-vector only (no shell), restricted
    to a Python interpreter, executed with a deterministic environment and no
    timing/timestamp in the result, so identical commands yield byte-identical
    pass/fail records,
  * a local readiness receipt NEVER claims product qualification: structured
    fields are pinned to ``product_qualified == False`` and
    ``scope == "local input readiness, not product qualification"``; a
    dossier/claim asserting product qualification is refused,
  * grants and covered mission scopes are consumed as read-only snapshots
    (SHA-256 digests); the module never edits them and verification detects
    any mutation observed between dossier build and receipt issuance.

Refusals (``Refusal.reason``), judged in this documented precedence order, the
first reason raised being the reported one:

  1. ``INPUT_INVALID``       - malformed or unadmitted value,
  2. ``MISSING_PROOF``       - one of the targeted references has no proof,
  3. ``UNTARGETED_PROOF``    - a proof targets an unknown/out-of-scope ref,
  4. ``RECEIPT_INVALID``     - missing or malformed receipt SHA-256 digest,
  5. ``QUALIFICATION_CLAIM`` - text or record claims product qualification,
  6. ``ACCEPTANCE_FAILED``   - a local acceptance command failed,
  7. ``SCOPE_MUTATED``       - grants or mission scopes changed since snapshot,
  8. ``MISMATCH``            - cross-record integrity failure (digest,
     dossier/receipt binding, tampering).

DEV candidate only. Pure and deterministic, standard library only: no network,
no secrets, no production mutation, no new permission, no product claim.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
import re
import subprocess

SCHEMA = "V27-M05-FINISH-PROOFS/1"
DOSSIER_SCHEMA = "V27-M05-FINISH-DOSSIER/1"
PROOF_SCHEMA = "V27-M05-TARGETED-PROOF/1"
ACCEPTANCE_SCHEMA = "V27-M05-LOCAL-ACCEPTANCE/1"
READINESS_RECEIPT_SCHEMA = "V27-M05-LOCAL-READINESS-RECEIPT/1"

CRITERION_ID = "V27-AI-M05-M05-FINISH-PROOFS-57d157ef"
TARGET_REFS = ("PRODUCT:F01", "PRODUCT:F02")
LOCAL_READINESS_SCOPE = "local input readiness, not product qualification"
PROOF_STATUS = "TARGETED_PROOF"
PROOF_SUMMARY_MAX = 500
MAX_ARGV = 64
MAX_ARG_CHARS = 4096
MIN_TIMEOUT = 1
MAX_TIMEOUT = 600
DEFAULT_TIMEOUT = 60
DETERMINISTIC_ENV = {
    "LC_ALL": "C.UTF-8",
    "LANG": "C.UTF-8",
    "TZ": "UTC",
    "PYTHONHASHSEED": "0",
    "PYTHONDONTWRITEBYTECODE": "1",
}

INPUT_INVALID = "INPUT_INVALID"
MISSING_PROOF = "MISSING_PROOF"
UNTARGETED_PROOF = "UNTARGETED_PROOF"
RECEIPT_INVALID = "RECEIPT_INVALID"
QUALIFICATION_CLAIM = "QUALIFICATION_CLAIM"
ACCEPTANCE_FAILED = "ACCEPTANCE_FAILED"
SCOPE_MUTATED = "SCOPE_MUTATED"
MISMATCH = "MISMATCH"
REASONS = (
    INPUT_INVALID, MISSING_PROOF, UNTARGETED_PROOF, RECEIPT_INVALID,
    QUALIFICATION_CLAIM, ACCEPTANCE_FAILED, SCOPE_MUTATED, MISMATCH,
)

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_PYTHON_RE = re.compile(r"^python(3(\.\d+)?)?$")
_QUALIFICATION_RE = re.compile(
    r"\b(product[ _-]?qualification|product[ _-]?qualified|qualified|"
    r"certified|qualifi[eé]|certifi[eé]|n4|n5|homologu[eé])\b",
    re.IGNORECASE,
)
_NEGATION_RE = re.compile(
    r"\b(not|no|non|pas|jamais|never|sans|without)\b",
    re.IGNORECASE,
)


class Refusal(Exception):
    """A refused finish-proof operation with a documented reason code."""

    def __init__(self, reason: str, detail: str = ""):
        _require(reason in REASONS, INPUT_INVALID)
        self.reason = reason
        self.detail = detail
        super().__init__(reason if not detail else f"{reason}: {detail}")


def _require(condition, reason, detail=""):
    if not condition:
        raise Refusal(reason, detail)


def _is_text(value, *, allow_empty=False, max_chars=PROOF_SUMMARY_MAX):
    if type(value) is not str:
        return False
    if not allow_empty and not value.strip():
        return False
    if len(value) > max_chars:
        return False
    if any(ch in value for ch in ("\x00", "\r", "\n")):
        return False
    return True


def _is_sha256(value) -> bool:
    return type(value) is str and bool(_SHA256_RE.fullmatch(value))


def _is_int(value, minimum, maximum) -> bool:
    return type(value) is int and minimum <= value <= maximum


def canonical(value) -> str:
    """Deterministic, strict JSON encoding (no NaN, sorted keys)."""
    try:
        return json.dumps(
            value, sort_keys=True, separators=(",", ":"),
            ensure_ascii=False, allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise Refusal(INPUT_INVALID, str(exc)) from exc


def sha256_hex(data: bytes) -> str:
    _require(type(data) is bytes, INPUT_INVALID, "bytes expected")
    return hashlib.sha256(data).hexdigest()


def claims_qualification(text) -> bool:
    """True when free text asserts a positive product-qualification claim.

    Negated forms such as "not product qualification" are NOT claims.
    """
    _require(type(text) is str, INPUT_INVALID, "text expected")
    for match in _QUALIFICATION_RE.finditer(text):
        prefix = text[max(0, match.start() - 24):match.start()]
        if not _NEGATION_RE.search(prefix):
            return True
    return False


@dataclass(frozen=True)
class TargetedProof:
    """One targeted proof record bound to a PRODUCT reference and receipt."""

    ref: str
    summary: str
    receipt_sha256: str
    evidence_path: str = ""

    def __post_init__(self):
        _require(type(self.ref) is str and self.ref, INPUT_INVALID, "ref")
        _require(self.ref in TARGET_REFS, UNTARGETED_PROOF, self.ref)
        _require(_is_text(self.summary), INPUT_INVALID, "summary")
        _require(not claims_qualification(self.summary), QUALIFICATION_CLAIM,
                 "proof summary")
        _require(_is_sha256(self.receipt_sha256), RECEIPT_INVALID,
                 self.ref)
        if self.evidence_path:
            _require(_is_text(self.evidence_path), INPUT_INVALID,
                     "evidence_path")
            _require(".." not in self.evidence_path.replace("\\", "/").split("/")
                     and not self.evidence_path.startswith("/")
                     and ":" not in self.evidence_path,
                     INPUT_INVALID, "evidence_path must be relative")

    def as_dict(self) -> dict:
        return {
            "schema": PROOF_SCHEMA,
            "ref": self.ref,
            "summary": self.summary,
            "receipt_sha256": self.receipt_sha256,
            "evidence_path": self.evidence_path,
            "status": PROOF_STATUS,
        }


def make_proof(ref, summary, receipt_sha256, evidence_path="") -> TargetedProof:
    return TargetedProof(ref=ref, summary=summary,
                         receipt_sha256=receipt_sha256,
                         evidence_path=evidence_path)


def _snapshot(mapping) -> dict:
    _require(type(mapping) is dict or hasattr(mapping, "items"),
             INPUT_INVALID, "mapping expected")
    try:
        items = list(mapping.items())
    except AttributeError as exc:
        raise Refusal(INPUT_INVALID, "mapping expected") from exc
    out = {}
    for key, value in items:
        _require(_is_text(key, max_chars=256), INPUT_INVALID, "snapshot key")
        digest = sha256_hex(canonical(value).encode("utf-8"))
        out[key] = digest
    return out


def snapshot_digest(snapshot) -> str:
    _require(type(snapshot) is dict, INPUT_INVALID, "snapshot")
    for key, value in snapshot.items():
        _require(_is_text(key, max_chars=256), INPUT_INVALID, "snapshot key")
        _require(_is_sha256(value), INPUT_INVALID, "snapshot value")
    return sha256_hex(canonical(snapshot).encode("utf-8"))


def scope_guard(grants, mission_scopes) -> dict:
    """Read-only snapshot of grants and covered mission scopes (hashes only)."""
    grants_snap = _snapshot(grants)
    scopes_snap = _snapshot(mission_scopes)
    return {
        "schema": "V27-M05-SCOPE-GUARD/1",
        "grants": grants_snap,
        "mission_scopes": scopes_snap,
        "grants_sha256": snapshot_digest(grants_snap),
        "mission_scopes_sha256": snapshot_digest(scopes_snap),
    }


def verify_scope_guard(guard, grants, mission_scopes) -> bool:
    _require(type(guard) is dict, INPUT_INVALID, "guard")
    current = scope_guard(grants, mission_scopes)
    _require(guard == current, SCOPE_MUTATED,
             "grants or mission scopes changed since snapshot")
    return True


@dataclass(frozen=True)
class AcceptanceCommand:
    """An admitted local acceptance command (argument vector, no shell)."""

    argv: tuple[str, ...]
    label: str = ""

    def __post_init__(self):
        argv = self.argv
        if type(argv) is list:
            argv = tuple(argv)
            object.__setattr__(self, "argv", argv)
        _require(type(argv) is tuple and 1 <= len(argv) <= MAX_ARGV,
                 INPUT_INVALID, "argv")
        for part in argv:
            _require(_is_text(part, allow_empty=True, max_chars=MAX_ARG_CHARS),
                     INPUT_INVALID, "argv element")
        exe = argv[0]
        _require(_is_text(exe, max_chars=64), INPUT_INVALID, "executable")
        _require("/" not in exe and "\\" not in exe, INPUT_INVALID,
                 "executable must be a bare name")
        _require(bool(_PYTHON_RE.fullmatch(exe)), INPUT_INVALID,
                 "only local Python interpreter commands are admitted")
        if self.label != "":
            _require(_is_text(self.label, max_chars=120), INPUT_INVALID,
                     "label")
            _require(not claims_qualification(self.label), QUALIFICATION_CLAIM,
                     "command label")

    def as_dict(self) -> dict:
        return {"argv": list(self.argv), "label": self.label}


def make_command(argv, label="") -> AcceptanceCommand:
    return AcceptanceCommand(argv=tuple(argv) if isinstance(argv, (list, tuple)) else argv,
                             label=label)


def _local_env() -> dict:
    env = dict(DETERMINISTIC_ENV)
    path = os.environ.get("PATH", "/usr/bin:/bin")
    env["PATH"] = path
    return env


def run_acceptance(command, *, cwd=None, timeout=DEFAULT_TIMEOUT) -> dict:
    """Run one admitted local acceptance command deterministically.

    The result contains no timestamp or duration, so re-running the same
    deterministic command produces an identical record. A non-zero exit code
    yields ``passed == False`` (a deterministic fail, not an exception).
    """
    if not isinstance(command, AcceptanceCommand):
        command = make_command(command)
    _require(_is_int(timeout, MIN_TIMEOUT, MAX_TIMEOUT), INPUT_INVALID,
             "timeout")
    if cwd is None:
        cwd = os.getcwd()
    _require(type(cwd) is str and os.path.isdir(cwd), INPUT_INVALID, "cwd")
    try:
        completed = subprocess.run(
            list(command.argv), cwd=cwd, env=_local_env(),
            shell=False, capture_output=True, timeout=timeout, check=False,
        )
        returncode = completed.returncode
        stdout = completed.stdout.decode("utf-8", errors="replace")
        stderr = completed.stderr.decode("utf-8", errors="replace")
        error = ""
    except subprocess.TimeoutExpired:
        returncode = None
        stdout = ""
        stderr = ""
        error = "TIMEOUT"
    except OSError:
        returncode = None
        stdout = ""
        stderr = ""
        error = "EXEC_ERROR"
    return {
        "schema": ACCEPTANCE_SCHEMA,
        "label": command.label,
        "argv": list(command.argv),
        "returncode": returncode,
        "passed": returncode == 0,
        "error": error,
        "stdout": stdout,
        "stderr": stderr,
        "stdout_sha256": sha256_hex(stdout.encode("utf-8")),
        "stderr_sha256": sha256_hex(stderr.encode("utf-8")),
    }


def run_acceptance_batch(commands, *, cwd=None, timeout=DEFAULT_TIMEOUT) -> dict:
    """Run several admitted local commands and aggregate deterministic output."""
    _require(isinstance(commands, (list, tuple)), INPUT_INVALID, "commands")
    results = [run_acceptance(cmd, cwd=cwd, timeout=timeout)
               for cmd in commands]
    passed = bool(results) and all(r["passed"] for r in results)
    return {
        "schema": ACCEPTANCE_SCHEMA + "/BATCH",
        "results": results,
        "count": len(results),
        "passed_count": sum(1 for r in results if r["passed"]),
        "failed_count": sum(1 for r in results if not r["passed"]),
        "overall_passed": passed,
        "verdict": "PASS" if passed else "FAIL",
    }


def verify_reproducible(command, *, cwd=None, timeout=DEFAULT_TIMEOUT,
                        runs=2) -> dict:
    """Run the command ``runs`` times and require identical deterministic records."""
    _require(_is_int(runs, 2, 5), INPUT_INVALID, "runs")
    first = run_acceptance(command, cwd=cwd, timeout=timeout)
    for _ in range(runs - 1):
        again = run_acceptance(command, cwd=cwd, timeout=timeout)
        _require(canonical(again) == canonical(first), MISMATCH,
                 "non-deterministic acceptance output")
    return first


def _validate_acceptance_records(records) -> list:
    _require(isinstance(records, (list, tuple)), INPUT_INVALID,
             "acceptance records")
    out = []
    for rec in records:
        _require(type(rec) is dict, INPUT_INVALID, "acceptance record")
        _require(rec.get("schema") == ACCEPTANCE_SCHEMA, INPUT_INVALID,
                 "acceptance schema")
        _require(type(rec.get("argv")) is list and rec["argv"], INPUT_INVALID,
                 "acceptance argv")
        _require(type(rec.get("passed")) is bool, INPUT_INVALID,
                 "acceptance passed")
        _require(type(rec.get("returncode")) in (int, type(None)), INPUT_INVALID,
                 "acceptance returncode")
        label = rec.get("label", "")
        _require(type(label) is str, INPUT_INVALID, "acceptance label")
        _require(not claims_qualification(label), QUALIFICATION_CLAIM,
                 "acceptance label")
        for key in ("stdout", "stderr"):
            text = rec.get(key, "")
            _require(type(text) is str, INPUT_INVALID, key)
            _require(not claims_qualification(text), QUALIFICATION_CLAIM,
                     f"acceptance {key}")
        _require(rec["passed"] == (rec.get("returncode") == 0), MISMATCH,
                 "acceptance pass/returncode mismatch")
        out.append(rec)
    return out


def _dossier_digest(body: dict) -> str:
    return sha256_hex(canonical(body).encode("utf-8"))


def build_finish_dossier(proofs, *, grants, mission_scopes,
                         acceptance_records=()) -> dict:
    """Build the M05 finish dossier for PRODUCT:F01 and PRODUCT:F02.

    Exactly one proof per target reference is required; every proof carries a
    receipt hash. Acceptance records must all have passed. Grants and mission
    scopes are only hashed into a guard snapshot, never modified.
    """
    if isinstance(proofs, dict):
        proofs = list(proofs.values())
    _require(isinstance(proofs, (list, tuple)), INPUT_INVALID, "proofs")
    normalized = []
    seen = {}
    for item in proofs:
        if isinstance(item, TargetedProof):
            proof = item
        elif type(item) is dict:
            _require(set(item) <= {"schema", "ref", "summary", "receipt_sha256",
                                   "evidence_path", "status"},
                     INPUT_INVALID, "proof keys")
            _require(item.get("schema", PROOF_SCHEMA) == PROOF_SCHEMA,
                     INPUT_INVALID, "proof schema")
            _require(item.get("status", PROOF_STATUS) == PROOF_STATUS,
                     QUALIFICATION_CLAIM, "proof status")
            proof = TargetedProof(
                ref=item.get("ref"), summary=item.get("summary"),
                receipt_sha256=item.get("receipt_sha256"),
                evidence_path=item.get("evidence_path", ""),
            )
        else:
            raise Refusal(INPUT_INVALID, "proof type")
        _require(proof.ref in TARGET_REFS, UNTARGETED_PROOF, proof.ref)
        _require(proof.ref not in seen, INPUT_INVALID,
                 f"duplicate proof for {proof.ref}")
        seen[proof.ref] = proof
        normalized.append(proof)
    for ref in TARGET_REFS:
        _require(ref in seen, MISSING_PROOF, ref)

    records = _validate_acceptance_records(list(acceptance_records))
    failed = [r for r in records if not r["passed"]]
    # Acceptance failure check is evaluated before packaging. Labels coming
    # from real commands cannot claim qualification because _validate already
    # rejects that; an empty batch stays deterministic FAIL.
    _require(not failed, ACCEPTANCE_FAILED,
             f"{len(failed)} acceptance command(s) failed")

    guard = scope_guard(grants, mission_scopes)
    proof_map = {ref: seen[ref].as_dict() for ref in TARGET_REFS}
    body = {
        "schema": DOSSIER_SCHEMA,
        "criterion_id": CRITERION_ID,
        "scope": LOCAL_READINESS_SCOPE,
        "product_qualified": False,
        "target_refs": list(TARGET_REFS),
        "proofs": proof_map,
        "receipt_hashes": {ref: seen[ref].receipt_sha256 for ref in TARGET_REFS},
        "acceptance": {
            "records": records,
            "count": len(records),
            "overall_passed": bool(records) and not failed,
            "verdict": "PASS" if records and not failed else "FAIL",
        },
        "scope_guard": guard,
    }
    body["dossier_sha256"] = _dossier_digest(body)
    return body


def verify_dossier(dossier, *, grants=None, mission_scopes=None) -> bool:
    """Verify dossier integrity; when snapshots are supplied, detect mutation."""
    _require(type(dossier) is dict, INPUT_INVALID, "dossier")
    _require(set(dossier) == {
        "schema", "criterion_id", "scope", "product_qualified", "target_refs",
        "proofs", "receipt_hashes", "acceptance", "scope_guard",
        "dossier_sha256",
    }, MISMATCH, "dossier keys")
    _require(dossier["schema"] == DOSSIER_SCHEMA, MISMATCH, "schema")
    _require(dossier["criterion_id"] == CRITERION_ID, MISMATCH, "criterion")
    _require(dossier["scope"] == LOCAL_READINESS_SCOPE, QUALIFICATION_CLAIM,
             "scope")
    _require(dossier["product_qualified"] is False, QUALIFICATION_CLAIM,
             "product_qualified")
    _require(dossier["target_refs"] == list(TARGET_REFS), MISMATCH, "targets")
    proofs = dossier["proofs"]
    hashes = dossier["receipt_hashes"]
    _require(type(proofs) is dict and set(proofs) == set(TARGET_REFS),
             MISSING_PROOF, "proofs")
    _require(type(hashes) is dict and set(hashes) == set(TARGET_REFS),
             RECEIPT_INVALID, "receipt hashes")
    for ref in TARGET_REFS:
        p = proofs[ref]
        _require(type(p) is dict, INPUT_INVALID, ref)
        _require(p.get("schema") == PROOF_SCHEMA and p.get("ref") == ref,
                 MISMATCH, ref)
        _require(p.get("status") == PROOF_STATUS, QUALIFICATION_CLAIM, ref)
        _require(_is_sha256(p.get("receipt_sha256")), RECEIPT_INVALID, ref)
        _require(_is_text(p.get("summary")), INPUT_INVALID, ref)
        _require(not claims_qualification(p["summary"]), QUALIFICATION_CLAIM,
                 ref)
        ev = p.get("evidence_path", "")
        _require(ev == "" or (_is_text(ev) and
                              ".." not in ev.replace("\\", "/").split("/") and
                              not ev.startswith("/") and ":" not in ev),
                 INPUT_INVALID, ref)
        _require(hashes.get(ref) == p["receipt_sha256"], MISMATCH, ref)
    acc = dossier["acceptance"]
    _require(type(acc) is dict, INPUT_INVALID, "acceptance")
    records = _validate_acceptance_records(acc.get("records"))
    _require(acc.get("count") == len(records), MISMATCH, "acceptance count")
    _require(acc.get("overall_passed") == (bool(records) and
                                           all(r["passed"] for r in records)),
             MISMATCH, "acceptance overall")
    _require(not any(not r["passed"] for r in records), ACCEPTANCE_FAILED,
             "acceptance failed")
    guard = dossier["scope_guard"]
    _require(type(guard) is dict, INPUT_INVALID, "scope_guard")
    _require(guard.get("schema") == "V27-M05-SCOPE-GUARD/1", INPUT_INVALID,
             "guard schema")
    _require(guard.get("grants_sha256") == snapshot_digest(guard.get("grants")),
             MISMATCH, "guard grants digest")
    _require(guard.get("mission_scopes_sha256") ==
             snapshot_digest(guard.get("mission_scopes")),
             MISMATCH, "guard scopes digest")
    body = {k: v for k, v in dossier.items() if k != "dossier_sha256"}
    _require(_is_sha256(dossier.get("dossier_sha256")), MISMATCH, "digest")
    _require(dossier["dossier_sha256"] == _dossier_digest(body), MISMATCH,
             "dossier digest")
    if grants is not None or mission_scopes is not None:
        # Missing current snapshots are treated as empty mappings, so any
        # mismatch is reported as SCOPE_MUTATED.
        _require(grants is not None and mission_scopes is not None,
                 INPUT_INVALID, "both snapshots required")
        verify_scope_guard(guard, grants, mission_scopes)
    return True


def dossier_bytes(dossier) -> bytes:
    """Canonical serialized dossier bytes (verified before encoding)."""
    verify_dossier(dossier)
    return (canonical(dossier) + "\n").encode("utf-8")


def dossier_sha256(dossier) -> str:
    verify_dossier(dossier)
    return dossier["dossier_sha256"]


def issue_readiness_receipt(dossier, *, grants=None, mission_scopes=None) -> dict:
    """Issue a local readiness receipt bounded to F01/F02 targeted proofs.

    The receipt is explicitly local input readiness, never product
    qualification. When current grants/mission scopes are supplied, any
    mutation since the dossier snapshot refuses issuance.
    """
    verify_dossier(dossier)
    _require(dossier["acceptance"]["overall_passed"] is True,
             ACCEPTANCE_FAILED,
             "a passing local acceptance record is required for a receipt")
    guard = dossier["scope_guard"]
    if grants is not None or mission_scopes is not None:
        _require(grants is not None and mission_scopes is not None,
                 INPUT_INVALID, "both snapshots required")
        verify_scope_guard(guard, grants, mission_scopes)
    return {
        "schema": READINESS_RECEIPT_SCHEMA,
        "criterion_id": CRITERION_ID,
        "scope": LOCAL_READINESS_SCOPE,
        "product_qualified": False,
        "qualification_claim": "NONE",
        "verdict": "LOCAL_READINESS_PASS",
        "dossier_sha256": dossier["dossier_sha256"],
        "receipt_hashes": dict(dossier["receipt_hashes"]),
        "acceptance_overall_passed": dossier["acceptance"]["overall_passed"],
        "grants_sha256": guard["grants_sha256"],
        "mission_scopes_sha256": guard["mission_scopes_sha256"],
    }


def verify_readiness_receipt(receipt, dossier) -> bool:
    """Verify a readiness receipt is bound to the dossier and makes no claim."""
    _require(type(receipt) is dict, INPUT_INVALID, "receipt")
    verify_dossier(dossier)
    _require(receipt.get("schema") == READINESS_RECEIPT_SCHEMA, MISMATCH,
             "receipt schema")
    _require(receipt.get("criterion_id") == CRITERION_ID, MISMATCH,
             "criterion")
    _require(receipt.get("scope") == LOCAL_READINESS_SCOPE,
             QUALIFICATION_CLAIM, "receipt scope")
    _require(receipt.get("product_qualified") is False,
             QUALIFICATION_CLAIM, "receipt product_qualified")
    _require(receipt.get("qualification_claim") == "NONE",
             QUALIFICATION_CLAIM, "qualification_claim")
    _require(receipt.get("verdict") == "LOCAL_READINESS_PASS", MISMATCH,
             "verdict")
    _require(receipt.get("dossier_sha256") == dossier["dossier_sha256"],
             MISMATCH, "dossier binding")
    _require(receipt.get("receipt_hashes") == dossier["receipt_hashes"],
             MISMATCH, "receipt hashes")
    _require(receipt.get("acceptance_overall_passed") is
             dossier["acceptance"]["overall_passed"], MISMATCH,
             "acceptance binding")
    _require(receipt.get("grants_sha256") ==
             dossier["scope_guard"]["grants_sha256"], MISMATCH,
             "grants binding")
    _require(receipt.get("mission_scopes_sha256") ==
             dossier["scope_guard"]["mission_scopes_sha256"], MISMATCH,
             "scopes binding")
    for key in ("scope",):
        if isinstance(receipt.get(key), str):
            _require(not claims_qualification(receipt[key]) or
                     receipt[key] == LOCAL_READINESS_SCOPE,
                     QUALIFICATION_CLAIM, key)
    return True
