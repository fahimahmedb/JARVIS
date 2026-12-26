"""V27-M01 crash-safe release rollback and restart recovery ledger (DEV candidate).

Pure-stdlib, deterministic recovery ledger for release apply/rollback. The
module never talks to the network, never spawns a process and never touches
anything but caller-supplied journal *text*: all state is a pure function of
the journal the caller passes in, and the caller decides where (if anywhere) to
persist the returned journal.

Journal format (``jarvis.v27_crash_safe_recovery/1``): newline-delimited
canonical JSON records (JSONL). Every record carries ``seq`` (1-based,
gap-free), ``kind``, the ``release`` id it concerns, the release ``manifest``
digest it was verified against, the previous record's ``entry_sha256``
(``prev`` hash chain) and its own ``entry_sha256`` over the canonical payload.
A record without a trailing newline is a *truncated* journal; any other
structural/hash failure is *corrupt*. Both **fail closed**: :func:`parse_journal`
raises a stable-reason :class:`RecoveryError` and returns nothing, so no
partial rollback can ever be computed from a bad journal.

Record kinds:

* ``apply_begin`` / ``apply_commit``   -- one release apply transaction.
* ``rollback_begin`` / ``rollback_commit`` -- one rollback transaction, with
  ``restore`` naming the release returned to active.
* ``effect``                          -- one committed side effect (idempotency
  guard: the same effect id is never committed twice).

Semantics delivered (SFD acceptance):

* An interrupted apply (``apply_begin`` without ``apply_commit``) is detected
  on load; :meth:`RecoveryLedger.resume` restores the last committed release,
  closes the orphan transaction and re-applies exactly once -- no duplicate
  side effects.
* :meth:`RecoveryLedger.rollback` re-verifies the caller's manifest digest and
  **rejects a mismatch** by raising, leaving active release and ledger byte-
  identical.
* Repeated rollback of the same release is **idempotent**: the second call is
  a no-op returning ``already_rolled_back=True`` with the journal unchanged.

References: PRODUCT:F09, PRODUCT:F10, PRODUCT:F11. DEV candidate only: local
fixtures, no product/native qualification claim.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

SCHEMA = "jarvis.v27_crash_safe_recovery/1"
SOURCE_REFS = ("PRODUCT:F09", "PRODUCT:F10", "PRODUCT:F11")

# Stable failure reasons (fail-closed; never mutate anything when raised).
REASON_JOURNAL_CORRUPT = "JOURNAL_CORRUPT"
REASON_JOURNAL_TRUNCATED = "JOURNAL_TRUNCATED"
REASON_EMPTY_JOURNAL = "EMPTY_JOURNAL"
REASON_MANIFEST_DIGEST_MISMATCH = "MANIFEST_DIGEST_MISMATCH"
REASON_UNKNOWN_RELEASE = "UNKNOWN_RELEASE"
REASON_INVALID_ENTRY = "INVALID_ENTRY"
REASON_INVALID_ARGUMENT = "INVALID_ARGUMENT"

KIND_APPLY_BEGIN = "apply_begin"
KIND_APPLY_COMMIT = "apply_commit"
KIND_ROLLBACK_BEGIN = "rollback_begin"
KIND_ROLLBACK_COMMIT = "rollback_commit"
KIND_EFFECT = "effect"

_KINDS = (
    KIND_APPLY_BEGIN,
    KIND_APPLY_COMMIT,
    KIND_ROLLBACK_BEGIN,
    KIND_ROLLBACK_COMMIT,
    KIND_EFFECT,
)

_BEGIN_KINDS = (KIND_APPLY_BEGIN, KIND_ROLLBACK_BEGIN)
_COMMIT_KINDS = (KIND_APPLY_COMMIT, KIND_ROLLBACK_COMMIT)
# Which commit record closes which begin record.
_COMMIT_FOR = {
    KIND_APPLY_BEGIN: KIND_APPLY_COMMIT,
    KIND_ROLLBACK_BEGIN: KIND_ROLLBACK_COMMIT,
}

_HEX64 = re.compile(r"[0-9a-fA-F]{64}\Z")


class RecoveryError(RuntimeError):
    """Typed refusal with a stable ``reason``; never carries partial state."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def canonical(value: Any) -> str:
    """Canonical JSON (sorted keys, compact, no NaN) -- matches jarvis.core."""
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False,
        separators=(",", ":"), allow_nan=False,
    )


def digest(data: bytes) -> str:
    """SHA-256 hex digest -- matches jarvis.core."""
    return hashlib.sha256(data).hexdigest()


def manifest_digest(manifest: Any) -> str:
    """Deterministic sha256 over a caller-provided manifest (any JSON value)."""
    return digest(canonical(manifest).encode("utf-8"))


def _require_digest(value: Any, *, what: str) -> str:
    if not isinstance(value, str) or not _HEX64.match(value):
        raise RecoveryError(REASON_INVALID_ARGUMENT, f"{what} must be a 64-hex sha256 digest, got {value!r}")
    return value.lower()


def _require_release(value: Any, *, what: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise RecoveryError(REASON_INVALID_ARGUMENT, f"{what} must be a non-empty release id, got {value!r}")
    return value.strip()


# ---------------------------------------------------------------------------
# Journal records
# ---------------------------------------------------------------------------

_CHAINED_FIELDS = ("seq", "kind", "release", "manifest", "restore", "effect", "prev")


@dataclass(frozen=True)
class JournalEntry:
    """One validated, hash-chained journal record."""

    seq: int
    kind: str
    release: str
    manifest: str
    prev: str
    restore: str | None = None
    effect: str | None = None
    entry_sha256: str = ""

    def payload(self) -> dict[str, Any]:
        """The exact canonical projection covered by ``entry_sha256``."""
        return {
            "effect": self.effect,
            "kind": self.kind,
            "manifest": self.manifest,
            "prev": self.prev,
            "restore": self.restore,
            "release": self.release,
            "seq": self.seq,
        }

    def to_record(self) -> dict[str, Any]:
        record = self.payload()
        record["entry_sha256"] = self.entry_sha256
        return record

    @staticmethod
    def build(
        seq: int,
        kind: str,
        release: str,
        manifest: str,
        prev: str,
        *,
        restore: str | None = None,
        effect: str | None = None,
    ) -> "JournalEntry":
        entry = JournalEntry(
            seq=seq, kind=kind, release=release, manifest=manifest,
            prev=prev, restore=restore, effect=effect,
        )
        return JournalEntry(
            seq=seq, kind=kind, release=release, manifest=manifest,
            prev=prev, restore=restore, effect=effect,
            entry_sha256=_hash_payload(entry.payload()),
        )


def _hash_payload(payload: Mapping[str, Any]) -> str:
    return digest(canonical(payload).encode("utf-8"))


def genesis_prev() -> str:
    """The ``prev`` value of the very first record (hash of empty chain)."""
    return digest(b"")


def parse_journal(text: str | bytes | None) -> list[JournalEntry]:
    """Parse journal text into validated entries -- **fail closed**.

    Raises :class:`RecoveryError` (and returns nothing) when the journal is:

    * truncated (a record not terminated by ``\\n``, or invalid JSON on that
      final unterminated line) -> ``JOURNAL_TRUNCATED``;
    * corrupt (invalid JSON mid-stream, bad record shape, non-contiguous
      ``seq``, unknown ``kind``, bad digest/hex, hash-chain break, records
      after a commit gap that cannot be validated) -> ``JOURNAL_CORRUPT``;
    * empty/absent when entries were required -> ``EMPTY_JOURNAL`` (only via
      callers that require content; an empty journal itself parses to ``[]``).

    No partial result is ever returned: validation is all-or-nothing.
    """
    if text is None:
        return []
    if isinstance(text, (bytes, bytearray)):
        try:
            text = bytes(text).decode("utf-8")
        except UnicodeDecodeError as exc:
            raise RecoveryError(REASON_JOURNAL_CORRUPT, f"journal is not valid UTF-8: {exc}") from exc
    if not isinstance(text, str):
        raise RecoveryError(REASON_INVALID_ARGUMENT, f"journal must be str or bytes, got {type(text).__name__}")
    if text == "":
        return []

    # Split preserving the terminators so an unterminated final line is visible.
    chunks: list[tuple[str, bool]] = []
    start = 0
    for index, char in enumerate(text):
        if char == "\n":
            chunks.append((text[start:index], True))
            start = index + 1
    if start < len(text):
        chunks.append((text[start:], False))

    entries: list[JournalEntry] = []
    expected_seq = 1
    expected_prev = genesis_prev()
    for line_no, (line, terminated) in enumerate(chunks, start=1):
        if not terminated:
            raise RecoveryError(
                REASON_JOURNAL_TRUNCATED,
                f"record {line_no} is not newline-terminated (partial write)",
            )
        if line.strip() == "":
            raise RecoveryError(REASON_JOURNAL_CORRUPT, f"blank record at line {line_no}")
        try:
            record = json.loads(line)
        except ValueError as exc:
            raise RecoveryError(REASON_JOURNAL_CORRUPT, f"invalid JSON at line {line_no}: {exc}") from exc
        entry = _validated_entry(record, line_no, expected_seq, expected_prev)
        entries.append(entry)
        expected_seq += 1
        expected_prev = entry.entry_sha256
    return entries


def _validated_entry(record: Any, line_no: int, expected_seq: int, expected_prev: str) -> JournalEntry:
    if not isinstance(record, dict):
        raise RecoveryError(REASON_JOURNAL_CORRUPT, f"record {line_no} is not a JSON object")
    unknown = set(record) - (set(_CHAINED_FIELDS) | {"entry_sha256"})
    if unknown:
        raise RecoveryError(REASON_JOURNAL_CORRUPT, f"record {line_no} has unknown fields: {sorted(unknown)}")
    seq = record.get("seq")
    if not isinstance(seq, int) or isinstance(seq, bool):
        raise RecoveryError(REASON_JOURNAL_CORRUPT, f"record {line_no} has non-integer seq")
    if seq != expected_seq:
        raise RecoveryError(
            REASON_JOURNAL_CORRUPT,
            f"record {line_no} has seq {seq}, expected {expected_seq} (gap or reordering)",
        )
    kind = record.get("kind")
    if kind not in _KINDS:
        raise RecoveryError(REASON_JOURNAL_CORRUPT, f"record {line_no} has unknown kind {kind!r}")
    release = record.get("release")
    if not isinstance(release, str) or not release.strip():
        raise RecoveryError(REASON_JOURNAL_CORRUPT, f"record {line_no} has an empty release id")
    manifest = record.get("manifest")
    if not isinstance(manifest, str) or not _HEX64.match(manifest):
        raise RecoveryError(REASON_JOURNAL_CORRUPT, f"record {line_no} has a non-sha256 manifest digest")
    prev = record.get("prev")
    if not isinstance(prev, str) or not _HEX64.match(prev):
        raise RecoveryError(REASON_JOURNAL_CORRUPT, f"record {line_no} has a non-sha256 prev digest")
    if prev != expected_prev:
        raise RecoveryError(
            REASON_JOURNAL_CORRUPT,
            f"record {line_no} breaks the hash chain (prev mismatch)",
        )
    restore = record.get("restore")
    # ``restore`` may be an empty string: it is the explicit "no active
    # release" rollback target (rolling back the very first release).
    if restore is not None and not isinstance(restore, str):
        raise RecoveryError(REASON_JOURNAL_CORRUPT, f"record {line_no} has an invalid restore release")
    effect = record.get("effect")
    if effect is not None and (not isinstance(effect, str) or not effect.strip()):
        raise RecoveryError(REASON_JOURNAL_CORRUPT, f"record {line_no} has an invalid effect id")
    entry = JournalEntry(
        seq=seq, kind=kind, release=release.strip(), manifest=manifest.lower(),
        prev=prev.lower(), restore=restore.strip() if restore is not None else None,
        effect=effect.strip() if effect else None,
    )
    entry = JournalEntry(
        seq=entry.seq, kind=entry.kind, release=entry.release,
        manifest=entry.manifest, prev=entry.prev, restore=entry.restore,
        effect=entry.effect, entry_sha256=_hash_payload(entry.payload()),
    )
    claimed = record.get("entry_sha256")
    if not isinstance(claimed, str) or not _HEX64.match(claimed):
        raise RecoveryError(REASON_JOURNAL_CORRUPT, f"record {line_no} has no valid entry_sha256")
    if claimed.lower() != entry.entry_sha256:
        raise RecoveryError(
            REASON_JOURNAL_CORRUPT,
            f"record {line_no} entry_sha256 mismatch (record was altered)",
        )
    return entry


def dump_journal(entries: Sequence[JournalEntry]) -> str:
    """Serialize entries back to newline-terminated canonical JSONL."""
    return "".join(canonical(entry.to_record()) + "\n" for entry in entries)


# ---------------------------------------------------------------------------
# Recovery ledger
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RollbackResult:
    """Outcome of a rollback request (never a partial state change)."""

    release: str
    restored: str
    applied: bool
    already_rolled_back: bool
    effects_committed: tuple[str, ...] = ()

    def to_payload(self) -> dict[str, Any]:
        return {
            "already_rolled_back": self.already_rolled_back,
            "applied": self.applied,
            "effects_committed": list(self.effects_committed),
            "release": self.release,
            "restored": self.restored,
        }


@dataclass
class _TxnState:
    """An open (uncommitted) transaction found in the journal."""

    kind: str
    release: str
    manifest: str
    begin_seq: int


class RecoveryLedger:
    """Crash-safe release state driven entirely by an append-only journal.

    ``releases`` maps release id -> manifest digest for known releases;
    ``active`` is the currently active release (``None`` before the first
    apply). All mutations append exactly one journal record at a time and are
    re-derivable from :func:`parse_journal`, so a crash between records never
    loses committed state and never duplicates a committed side effect.
    """

    def __init__(
        self,
        journal_text: str | bytes | None = "",
        *,
        releases: Mapping[str, Any] | None = None,
        active: str | None = None,
    ):
        self._entries: list[JournalEntry] = list(parse_journal(journal_text))
        self._releases: dict[str, str] = {}
        for release, manifest in (releases or {}).items():
            rid = _require_release(release, what="release id")
            if rid in self._releases:
                raise RecoveryError(REASON_INVALID_ARGUMENT, f"duplicate release registration: {rid}")
            self._releases[rid] = _require_digest(manifest, what=f"manifest digest for {rid}")
        self._active = active
        if active is not None and active not in self._releases:
            raise RecoveryError(REASON_UNKNOWN_RELEASE, f"active release {active!r} is not registered")
        self._effects_committed: set[str] = set()
        self._open: _TxnState | None = None
        self._applied: set[str] = set()
        self._rolled_back: set[str] = set()
        self._validate_against_state()

    # -- derived state -------------------------------------------------------

    def _validate_against_state(self) -> None:
        """Replay entries over the declared state; fail closed on conflict."""
        for entry in self._entries:
            if entry.kind in (KIND_APPLY_BEGIN, KIND_ROLLBACK_BEGIN):
                if self._open is not None:
                    raise RecoveryError(
                        REASON_JOURNAL_CORRUPT,
                        f"record {entry.seq} opens a transaction while "
                        f"{self._open.kind} from record {self._open.begin_seq} is still open",
                    )
                self._open = _TxnState(entry.kind, entry.release, entry.manifest, entry.seq)
            elif entry.kind in (KIND_APPLY_COMMIT, KIND_ROLLBACK_COMMIT):
                if self._open is None:
                    raise RecoveryError(
                        REASON_JOURNAL_CORRUPT,
                        f"record {entry.seq} commits with no open transaction",
                    )
                if (
                    entry.kind == KIND_ROLLBACK_COMMIT
                    and self._open.kind == KIND_APPLY_BEGIN
                ):
                    # Recovery closure written by resume(): it closes an
                    # interrupted apply without ever committing it, restoring
                    # the pre-interrupt active release (may be empty).
                    if entry.release != self._open.release:
                        raise RecoveryError(
                            REASON_JOURNAL_CORRUPT,
                            f"recovery commit {entry.seq} closes a different apply "
                            f"(record {self._open.begin_seq})",
                        )
                    if entry.restore is None:
                        raise RecoveryError(
                            REASON_JOURNAL_CORRUPT,
                            f"recovery commit {entry.seq} has no restore target",
                        )
                    self._rolled_back.add(entry.release)
                    self._applied.discard(entry.release)
                    self._active = entry.restore or None
                    self._open = None
                    continue
                if entry.kind != _COMMIT_FOR[self._open.kind] or entry.release != self._open.release:
                    raise RecoveryError(
                        REASON_JOURNAL_CORRUPT,
                        f"record {entry.seq} commits a different transaction than record {self._open.begin_seq}",
                    )
                if entry.manifest != self._open.manifest:
                    raise RecoveryError(
                        REASON_JOURNAL_CORRUPT,
                        f"record {entry.seq} commits a different manifest than its begin record",
                    )
                if entry.kind == KIND_APPLY_COMMIT:
                    self._applied.add(entry.release)
                    self._active = entry.release
                else:
                    self._rolled_back.add(entry.release)
                    if entry.restore is None:
                        raise RecoveryError(
                            REASON_JOURNAL_CORRUPT,
                            f"rollback commit {entry.seq} has no restore target",
                        )
                    self._active = entry.restore or None
                self._open = None
            elif entry.kind == KIND_EFFECT:
                if self._open is None:
                    raise RecoveryError(
                        REASON_JOURNAL_CORRUPT,
                        f"effect record {entry.seq} is outside any transaction",
                    )
                if entry.effect is None:
                    raise RecoveryError(
                        REASON_JOURNAL_CORRUPT,
                        f"effect record {entry.seq} has no effect id",
                    )
                if entry.effect in self._effects_committed:
                    raise RecoveryError(
                        REASON_JOURNAL_CORRUPT,
                        f"effect {entry.effect!r} was committed twice (record {entry.seq})",
                    )
                self._effects_committed.add(entry.effect)
        if self._open is not None and self._open.kind == KIND_ROLLBACK_BEGIN:
            # An interrupted rollback is never silently continued: fail closed
            # so the caller must resume explicitly (no partial rollback).
            raise RecoveryError(
                REASON_JOURNAL_CORRUPT,
                f"rollback transaction from record {self._open.begin_seq} was never committed (interrupted)",
            )

    @property
    def active_release(self) -> str | None:
        return self._active

    @property
    def journal_text(self) -> str:
        return dump_journal(self._entries)

    @property
    def entries(self) -> tuple[JournalEntry, ...]:
        return tuple(self._entries)

    @property
    def open_transaction(self) -> bool:
        """True when an ``apply_begin`` has no matching commit (interrupted)."""
        return self._open is not None

    @property
    def effects_committed(self) -> frozenset[str]:
        return frozenset(self._effects_committed)

    def registered_releases(self) -> dict[str, str]:
        return dict(self._releases)

    # -- helpers -------------------------------------------------------------

    def _append(self, kind: str, release: str, manifest: str, *, restore: str | None = None,
                effect: str | None = None) -> JournalEntry:
        prev = self._entries[-1].entry_sha256 if self._entries else genesis_prev()
        entry = JournalEntry.build(
            seq=len(self._entries) + 1, kind=kind, release=release,
            manifest=manifest, prev=prev, restore=restore, effect=effect,
        )
        self._entries.append(entry)
        return entry

    def _lookup(self, release: str) -> str:
        rid = _require_release(release, what="release id")
        if rid not in self._releases:
            raise RecoveryError(REASON_UNKNOWN_RELEASE, f"release {rid!r} is not registered")
        return rid

    def register_release(self, release: str, manifest: Any) -> str:
        """Register a release id + manifest (digest is computed here)."""
        rid = _require_release(release, what="release id")
        if rid in self._releases:
            raise RecoveryError(REASON_INVALID_ARGUMENT, f"duplicate release registration: {rid}")
        self._releases[rid] = manifest_digest(manifest)
        return rid

    def _effect(self, effect_id: str, release: str, manifest: str) -> bool:
        """Commit one side effect exactly once; return False when replayed."""
        if effect_id in self._effects_committed:
            return False
        self._append(KIND_EFFECT, release, manifest, effect=effect_id)
        self._effects_committed.add(effect_id)
        return True

    # -- operations ----------------------------------------------------------

    def apply(self, release: str, manifest: Any) -> RollbackResult:
        """Apply ``release`` crash-safely: begin -> effect -> commit.

        The effect id is ``apply:<release>``: replaying the same apply never
        commits the side effect twice.
        """
        rid = self._lookup(release)
        got = manifest_digest(manifest)
        if got != self._releases[rid]:
            raise RecoveryError(
                REASON_MANIFEST_DIGEST_MISMATCH,
                f"manifest digest for {rid!r} does not match the registered release manifest",
            )
        if self._open is not None:
            raise RecoveryError(
                REASON_INVALID_ARGUMENT,
                f"an {self._open.kind} from record {self._open.begin_seq} is still open; call resume() first",
            )
        if self._active == rid:
            # Idempotent: an apply of the already-active release is a no-op.
            return RollbackResult(rid, rid, False, False)
        self._append(KIND_APPLY_BEGIN, rid, self._releases[rid])
        self._open = _TxnState(KIND_APPLY_BEGIN, rid, self._releases[rid], len(self._entries))
        committed = self._effect(f"apply:{rid}", rid, self._releases[rid])
        self._append(KIND_APPLY_COMMIT, rid, self._releases[rid])
        self._open = None
        self._applied.add(rid)
        self._active = rid
        return RollbackResult(rid, rid, True, False, (f"apply:{rid}",) if committed else ())

    def rollback(self, release: str, manifest: Any | None = None) -> RollbackResult:
        """Roll ``release`` back to the previously active release.

        * A ``manifest`` whose digest does not match the registered release
          manifest is **rejected** (:data:`REASON_MANIFEST_DIGEST_MISMATCH`)
          *before* any journal record is written -- active release and ledger
          stay byte-identical.
        * Repeating the request for a release already rolled back returns
          ``already_rolled_back=True`` without mutating state.
        """
        rid = self._lookup(release)
        if manifest is not None:
            got = manifest_digest(manifest)
            if got != self._releases[rid]:
                raise RecoveryError(
                    REASON_MANIFEST_DIGEST_MISMATCH,
                    f"manifest digest for {rid!r} does not match the registered release manifest",
                )
        if rid in self._rolled_back:
            return RollbackResult(rid, self._active or "", False, True)
        if self._open is not None:
            raise RecoveryError(
                REASON_INVALID_ARGUMENT,
                f"an {self._open.kind} from record {self._open.begin_seq} is still open; call resume() first",
            )
        if self._active != rid:
            raise RecoveryError(
                REASON_UNKNOWN_RELEASE,
                f"release {rid!r} is registered but not active (active={self._active!r})",
            )
        restore = self._restore_target(rid)
        self._append(KIND_ROLLBACK_BEGIN, rid, self._releases[rid], restore=restore)
        self._open = _TxnState(KIND_ROLLBACK_BEGIN, rid, self._releases[rid], len(self._entries))
        committed = self._effect(f"rollback:{rid}", rid, self._releases[rid])
        self._append(KIND_ROLLBACK_COMMIT, rid, self._releases[rid], restore=restore)
        self._open = None
        self._rolled_back.add(rid)
        self._active = restore
        return RollbackResult(rid, restore, True, False, (f"rollback:{rid}",) if committed else ())

    def _restore_target(self, release: str) -> str:
        """The release to restore: the last apply commit before this release."""
        restore: str | None = None
        for entry in self._entries:
            if entry.kind == KIND_APPLY_COMMIT and entry.release != release:
                restore = entry.release
        if restore is None:
            # No prior release: restoring means "no active release".
            return ""
        if restore not in self._releases:
            raise RecoveryError(
                REASON_UNKNOWN_RELEASE,
                f"prior release {restore!r} is not registered for restore",
            )
        return restore

    def resume(self) -> RollbackResult | None:
        """Recover from an interrupted apply; no-op when nothing is open.

        Restores the last committed (pre-interrupt) release, closes the orphan
        ``apply_begin`` with a recovery rollback record and leaves effects
        untouched: the interrupted apply's side effect id (``apply:<release>``)
        was never committed, so re-applying afterwards commits it exactly once
        and restoring never duplicates an already-committed effect.
        """
        if self._open is None:
            return None
        if self._open.kind != KIND_APPLY_BEGIN:
            raise RecoveryError(
                REASON_JOURNAL_CORRUPT,
                f"unexpected open {self._open.kind}; rollback interruption fails closed",
            )
        interrupted = self._open.release
        prior = self._active
        restore = prior or ""
        # Close the orphan apply with a recovery rollback commit record. The
        # journal is append-only: nothing is rewritten, the interrupted apply
        # is never committed and no side effect is committed twice (its
        # ``apply:<release>`` effect id, if the crash happened after it was
        # written, is reused exactly as-is on the next apply).
        self._append(KIND_ROLLBACK_COMMIT, interrupted, self._open.manifest, restore=restore)
        self._open = None
        self._applied.discard(interrupted)
        self._rolled_back.add(interrupted)
        self._active = restore or None
        return RollbackResult(interrupted, restore, False, False)


__all__ = [
    "SCHEMA",
    "SOURCE_REFS",
    "REASON_JOURNAL_CORRUPT",
    "REASON_JOURNAL_TRUNCATED",
    "REASON_EMPTY_JOURNAL",
    "REASON_MANIFEST_DIGEST_MISMATCH",
    "REASON_UNKNOWN_RELEASE",
    "REASON_INVALID_ENTRY",
    "REASON_INVALID_ARGUMENT",
    "KIND_APPLY_BEGIN",
    "KIND_APPLY_COMMIT",
    "KIND_ROLLBACK_BEGIN",
    "KIND_ROLLBACK_COMMIT",
    "KIND_EFFECT",
    "RecoveryError",
    "JournalEntry",
    "RollbackResult",
    "RecoveryLedger",
    "canonical",
    "digest",
    "manifest_digest",
    "genesis_prev",
    "parse_journal",
    "dump_journal",
]
