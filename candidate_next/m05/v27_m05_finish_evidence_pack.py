"""M05 DEV candidate (V27) - finish evidence pack for F05/F06/F07 qualification.

Builds a deterministic, reproducible evidence pack that records one check per
criterion (``PRODUCT:F05``, ``PRODUCT:F06``, ``PRODUCT:F07``) together with the
receipt that backs it. Reference surfaces are read-only here: this module never
reads nor writes the repository, opens a route, mutates production or imports
any sibling candidate. Pure standard library, no network, no I/O, no secrets.

Acceptance mapped to hard rules (fail closed):

  * "Evidence pack records reproducible checks for F05, F06 and F07" ->
    every admitted pack carries exactly one entry per required criterion, and
    each entry carries a non-empty reproducible check command.
  * "Targeted tests fail when any required M05 evidence item is missing" ->
    an input omitting any of F05/F06/F07 raises ``MISSING_ITEM``.
  * "No evidence item is marked qualified without a matching receipt" ->
    ``qualified=True`` is admitted only when a supplied receipt matches the
    item's criterion, check command and passing result; anything else raises
    ``QUALIFICATION_NOT_ADMITTED``.
  * "No existing free-only work is converted or duplicated by this mission" ->
    the pack is append-only over its own items (no import, copy or conversion
    of pre-existing work) and requests to convert, migrate or duplicate such
    work are refused with ``FREE_ONLY_NOT_ADMITTED``.

Out of scope (documented, not implemented): executing the recorded checks,
model inference, network access, persistence, authentication, roadmap/ledger
production, product qualification itself. This pack records evidence; it never
declares a criterion qualified on its own.

Refusals (``Refusal.reason``), judged in this documented precedence order,
the first reason raised being the reported one:

  1. ``INPUT_INVALID``            - malformed pack, item or receipt,
  2. ``MISSING_ITEM``             - a required F05/F06/F07 item is absent,
  3. ``FREE_ONLY_NOT_ADMITTED``   - request to convert/migrate/duplicate
                                    pre-existing free-only work,
  4. ``MISSING_RECEIPT``          - an item references no supplied receipt,
  5. ``QUALIFICATION_NOT_ADMITTED`` - ``qualified`` without a matching receipt.
"""
from __future__ import annotations

from dataclasses import dataclass
import re

SCHEMA = "V27-M05-FINISH-EVIDENCE-PACK/1"

REQUIRED_ITEMS = ("PRODUCT:F05", "PRODUCT:F06", "PRODUCT:F07")

RESULT_PASS = "pass"
RESULT_FAIL = "fail"
ADMITTED_RESULTS = (RESULT_PASS, RESULT_FAIL)

INPUT_INVALID = "INPUT_INVALID"
MISSING_ITEM = "MISSING_ITEM"
MISSING_RECEIPT = "MISSING_RECEIPT"
QUALIFICATION_NOT_ADMITTED = "QUALIFICATION_NOT_ADMITTED"
FREE_ONLY_NOT_ADMITTED = "FREE_ONLY_NOT_ADMITTED"
REASONS = (
    INPUT_INVALID,
    MISSING_ITEM,
    MISSING_RECEIPT,
    QUALIFICATION_NOT_ADMITTED,
    FREE_ONLY_NOT_ADMITTED,
)

PACK_KEYS = frozenset({"items", "receipts"})
ITEM_KEYS = frozenset(
    {"criterion", "check", "result", "observed", "receipt_sha256", "qualified"}
)
RECEIPT_KEYS = frozenset({"criterion", "check", "result", "issued", "receipt_id"})

# Named-but-forbidden fields get their specific refusal reason so the consumer
# learns the exact rule instead of a generic INPUT_INVALID.
FORBIDDEN_KEYS = {
    "convert_free_only_work": FREE_ONLY_NOT_ADMITTED,
    "convert_to_free_only": FREE_ONLY_NOT_ADMITTED,
    "migrate_free_only_work": FREE_ONLY_NOT_ADMITTED,
    "duplicate_free_only_work": FREE_ONLY_NOT_ADMITTED,
    "duplicate_existing_work": FREE_ONLY_NOT_ADMITTED,
    "reuse_as_duplicate": FREE_ONLY_NOT_ADMITTED,
}

CRITERION_SHAPE = re.compile(r"PRODUCT:F0[567]")
SHA_FULL = re.compile(r"[a-f0-9]{40}|[a-f0-9]{64}")
CHECK_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,119}")
RECEIPT_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,119}")

MAX_ITEMS = 16
MAX_OBSERVED = 500
MAX_TEXT_FIELDS = 500


class Refusal(Exception):
    """A pack the builder must not certify, with the first reason."""

    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(reason)


@dataclass(frozen=True)
class Entry:
    """One recorded check: criterion, command, result, receipt linkage."""

    criterion: str
    check: str
    result: str
    observed: str
    receipt_sha256: str
    receipt_id: str
    qualified: bool

    @property
    def status(self) -> str:
        if not self.qualified:
            return "enregistré, non qualifié"
        return "qualifié par reçu" if self.result == RESULT_PASS else "reçu non conforme"

    def to_dict(self) -> dict:
        return {
            "criterion": self.criterion,
            "check": self.check,
            "result": self.result,
            "observed": self.observed or None,
            "receipt_sha256": self.receipt_sha256 or None,
            "receipt_id": self.receipt_id or None,
            "qualified": self.qualified,
            "status": self.status,
        }


@dataclass(frozen=True)
class EvidencePack:
    """Deterministic record of the F05/F06/F07 reproducible checks."""

    schema: str
    entries: tuple  # tuple[Entry, ...] in REQUIRED_ITEMS order
    missing: tuple  # criteria with no matching receipt, in pack order
    text: str

    @property
    def criteria(self) -> tuple:
        return tuple(entry.criterion for entry in self.entries)

    @property
    def qualified(self) -> tuple:
        return tuple(entry.criterion for entry in self.entries if entry.qualified)

    @property
    def complete(self) -> bool:
        return not self.missing

    def render(self) -> str:
        return self.text

    def to_dict(self) -> dict:
        return {
            "schema": self.schema,
            "criteria": list(self.criteria),
            "qualified": list(self.qualified),
            "missing_receipts": list(self.missing),
            "complete": self.complete,
            "entries": [entry.to_dict() for entry in self.entries],
            "text": self.text,
        }


def _invalid() -> Refusal:
    return Refusal(INPUT_INVALID)


def _scan_forbidden(obj: dict) -> None:
    for key, reason in FORBIDDEN_KEYS.items():
        if key in obj:
            raise Refusal(reason)


def _check_text(value, *, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        raise _invalid()
    if not allow_empty and not value.strip():
        raise _invalid()
    if len(value) > MAX_TEXT_FIELDS or any(
        ord(ch) < 32 or ord(ch) == 127 for ch in value
    ):
        raise _invalid()
    return value


def _validate_item(raw) -> dict:
    if not isinstance(raw, dict):
        raise _invalid()
    _scan_forbidden(raw)
    if set(raw) - ITEM_KEYS:
        raise _invalid()
    if {"criterion", "check", "result"} - set(raw):
        raise _invalid()
    criterion = raw["criterion"]
    if not isinstance(criterion, str) or not CRITERION_SHAPE.fullmatch(criterion):
        raise _invalid()
    if raw["result"] not in ADMITTED_RESULTS:
        raise _invalid()
    check = _check_text(raw["check"])
    if not CHECK_ID.fullmatch(check.split()[0] if check.split() else ""):
        # the command must start with a reproducible executable token
        raise _invalid()
    observed = raw.get("observed", "")
    if observed is None:
        observed = ""
    if not isinstance(observed, str) or len(observed) > MAX_OBSERVED:
        raise _invalid()
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in observed):
        raise _invalid()
    sha = raw.get("receipt_sha256")
    if sha is not None and (
        not isinstance(sha, str) or not SHA_FULL.fullmatch(sha)
    ):
        raise _invalid()
    qualified = raw.get("qualified", False)
    if not isinstance(qualified, bool):
        raise _invalid()
    if qualified and not sha:
        raise Refusal(QUALIFICATION_NOT_ADMITTED)
    return {
        "criterion": criterion,
        "check": check,
        "result": raw["result"],
        "observed": observed,
        "receipt_sha256": sha or "",
        "qualified": qualified,
    }


def _validate_receipt(raw) -> dict:
    if not isinstance(raw, dict):
        raise _invalid()
    _scan_forbidden(raw)
    if set(raw) - RECEIPT_KEYS:
        raise _invalid()
    if {"criterion", "check", "result"} - set(raw):
        raise _invalid()
    criterion = raw["criterion"]
    if not isinstance(criterion, str) or not CRITERION_SHAPE.fullmatch(criterion):
        raise _invalid()
    if raw["result"] not in ADMITTED_RESULTS:
        raise _invalid()
    check = _check_text(raw["check"])
    if not CHECK_ID.fullmatch(check.split()[0] if check.split() else ""):
        raise _invalid()
    receipt_id = raw.get("receipt_id", "")
    if receipt_id is None:
        receipt_id = ""
    if not isinstance(receipt_id, str) or not RECEIPT_ID.fullmatch(
        receipt_id or "r0"
    ):
        raise _invalid()
    issued = raw.get("issued", "")
    if not isinstance(issued, str) or len(issued) > MAX_TEXT_FIELDS:
        raise _invalid()
    return {
        "criterion": criterion,
        "check": check,
        "result": raw["result"],
        "issued": issued,
        "receipt_id": receipt_id,
    }


def build(pack) -> EvidencePack:
    """Validate one evidence pack and render it deterministically.

    Raises ``Refusal`` with the first reason in the documented precedence
    order. Never executes the recorded checks and never touches any state.
    """
    if not isinstance(pack, dict):
        raise _invalid()
    _scan_forbidden(pack)
    if set(pack) - PACK_KEYS:
        raise _invalid()
    items = pack.get("items")
    if not isinstance(items, list) or not items or len(items) > MAX_ITEMS:
        raise _invalid()
    receipts = pack.get("receipts", {})
    if not isinstance(receipts, dict):
        raise _invalid()

    validated = [_validate_item(item) for item in items]

    seen = set()
    for item in validated:
        if item["criterion"] in seen:
            raise _invalid()  # one entry per criterion, never two competing ones
        seen.add(item["criterion"])
    # Missing required item must be reported before any receipt handling so a
    # targeted test fails on the absent evidence item itself.
    missing_criteria = [c for c in REQUIRED_ITEMS if c not in seen]
    if missing_criteria:
        raise Refusal(MISSING_ITEM)

    validated_receipts = {}
    for key, raw in receipts.items():
        if not isinstance(key, str) or not SHA_FULL.fullmatch(key):
            raise _invalid()
        validated_receipts[key] = _validate_receipt(raw)

    order = {criterion: index for index, criterion in enumerate(REQUIRED_ITEMS)}
    validated.sort(key=lambda item: order[item["criterion"]])

    entries = []
    missing_receipts = []
    for item in validated:
        receipt_sha = item["receipt_sha256"]
        receipt = validated_receipts.get(receipt_sha)
        if item["qualified"]:
            # A qualified item needs a receipt that matches criterion, check
            # and a passing result - a sha pointing nowhere qualifies nothing.
            if (
                receipt is None
                or receipt["criterion"] != item["criterion"]
                or receipt["check"] != item["check"]
                or receipt["result"] != item["result"]
                or item["result"] != RESULT_PASS
            ):
                raise Refusal(QUALIFICATION_NOT_ADMITTED)
        elif receipt_sha and receipt is None:
            raise Refusal(MISSING_RECEIPT)
        if receipt is None:
            missing_receipts.append(item["criterion"])
            receipt_id = ""
        else:
            receipt_id = receipt["receipt_id"]
            if not item["qualified"] and item["result"] != receipt["result"]:
                raise Refusal(MISSING_RECEIPT)
        entries.append(
            Entry(
                criterion=item["criterion"],
                check=item["check"],
                result=item["result"],
                observed=item["observed"],
                receipt_sha256=receipt_sha,
                receipt_id=receipt_id,
                qualified=item["qualified"],
            )
        )

    return EvidencePack(
        schema=SCHEMA,
        entries=tuple(entries),
        missing=tuple(missing_receipts),
        text=_render(entries, tuple(missing_receipts)),
    )


def _render(entries: tuple, missing: tuple) -> str:
    lines = [
        f"Paquet de preuves M05 · F05–F07 · schéma {SCHEMA}",
        "Enregistrements reproductibles ; aucune exécution ni qualification produit ici.",
    ]
    for entry in entries:
        lines.append(
            f"  {entry.criterion} · vérification {entry.check} · résultat "
            f"{entry.result} · reçu {entry.receipt_sha256 or 'absent'}"
            f"{' (' + entry.receipt_id + ')' if entry.receipt_id else ''} · "
            f"{entry.status}"
        )
        if entry.observed:
            lines.append(f"      observation : {entry.observed}")
    if missing:
        lines.append(
            "  Receipts manquants : " + ", ".join(missing) + " — non qualifiable."
        )
    else:
        lines.append("  Tous les reçus requis sont appariés.")
    return "\n".join(lines)
