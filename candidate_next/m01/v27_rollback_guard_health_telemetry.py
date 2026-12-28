"""Rollback-safe systemd drop-in application gated by honest health telemetry.

DEV candidate for PRODUCT:F05, PRODUCT:F06 and PRODUCT:F07.  The module REUSES
``v27_host_health_telemetry`` for snapshot semantics and
``v27_systemd_dropin_guard`` for unit/drop-in analysis.  It adds the missing
transaction boundary between a valid candidate and a caller-supplied activation
operation.

Safety properties (local files only, never a production path selected here):

* Health is fail closed.  A snapshot must be well formed, digest-bound, fresh,
  explicitly timestamped, ``OK`` and ``NOMINAL``.  Missing/stale/future
  timestamps, malformed values and a modified snapshot all deny application.
* A candidate is staged and fsynced in the destination directory before an
  atomic ``os.replace``.  A short or failed write never touches the target and
  never invokes activation.  The existing target is copied to a durable backup
  before replacement.
* An activation exception restores the exact previous bytes and invokes the
  same injected activation operation for the restored configuration.  If
  restoration fails, the backup is retained and the result carries a non-zero
  ``exit_code`` and an explicit ``ROLLBACK_FAILED`` status.
* Applying identical bytes is a no-op: no append, activation, duplicate drop-in
  or backup churn.  A backup uses a ``.bak`` suffix, not ``.conf``, and is never
  a systemd drop-in entry.

There is no subprocess, network, systemctl call, wall-clock read, secret or
implicit production mutation.  ``activate`` is an injected Python callable;
when omitted, file application is reported without claiming unit activation.
Tests use temporary isolated directories.  Atomic replacement addresses process
interruption around writes; power-loss durability and concurrent external
writers are outside this DEV candidate's claim.
"""
from __future__ import annotations

import hmac
import math
import os
import re
import stat
import sys
import tempfile
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

try:  # pragma: no cover - unittest discovery normally has this directory
    import v27_host_health_telemetry as health
    import v27_systemd_dropin_guard as unit_guard
except ImportError:  # pragma: no cover - direct import from another cwd
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import v27_host_health_telemetry as health
    import v27_systemd_dropin_guard as unit_guard

SCHEMA = "jarvis.v27_rollback_guard_health_telemetry/1"
SOURCE_REFS = ("PRODUCT:F05", "PRODUCT:F06", "PRODUCT:F07")

DECISION_ALLOW = "ALLOW"
DECISION_BLOCK = "BLOCK"
STATUS_APPLIED = "APPLIED"
STATUS_UNCHANGED = "UNCHANGED"
STATUS_BLOCKED = "BLOCKED"
STATUS_ERROR = "ERROR"
STATUS_ROLLED_BACK = "ROLLED_BACK"
STATUS_ROLLBACK_FAILED = "ROLLBACK_FAILED"

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_BLOCKED = 2
EXIT_ROLLBACK_FAILED = 3

REASON_MISSING_TIMESTAMP = "MISSING_TIMESTAMP"
REASON_STALE_TELEMETRY = "STALE_TELEMETRY"
REASON_FUTURE_TIMESTAMP = "FUTURE_TIMESTAMP"
REASON_INCONSISTENT_TIMESTAMP = "INCONSISTENT_TIMESTAMP"
REASON_CORRUPT_TELEMETRY = "CORRUPT_TELEMETRY"
REASON_HEALTH_UNKNOWN = "HEALTH_UNKNOWN"
REASON_HEALTH_THRESHOLD_BREACH = "HEALTH_THRESHOLD_BREACH"
REASON_INVALID_EVALUATION = "INVALID_EVALUATION_PARAMETERS"
REASON_GUARD_DRIFT = "DROPIN_GUARD_DRIFT"
REASON_INVALID_DROPIN = "INVALID_DROPIN"
REASON_APPLICATION_FAILED = "APPLICATION_FAILED"
REASON_ACTIVATION_FAILED = "ACTIVATION_FAILED"
REASON_ROLLBACK_FAILED = "ROLLBACK_FAILED"

ACTIVATION_NOT_ATTEMPTED = "NOT_ATTEMPTED"
ACTIVATION_NOT_REQUESTED = "NOT_REQUESTED"
ACTIVATION_NOT_NEEDED = "NOT_NEEDED"
ACTIVATION_CANDIDATE = "CANDIDATE"
ACTIVATION_PREVIOUS_RESTORED = "PREVIOUS_RESTORED"
ACTIVATION_UNCERTAIN = "UNCERTAIN"

_SHA256_RE = re.compile(r"[0-9a-f]{64}")


def _blocked(reason: str, detail: str) -> dict[str, Any]:
    return {
        "decision": DECISION_BLOCK,
        "allowed": False,
        "reason": reason,
        "detail": detail,
    }


def _allowed(detail: str) -> dict[str, Any]:
    return {
        "decision": DECISION_ALLOW,
        "allowed": True,
        "reason": None,
        "detail": detail,
    }


def _finite_number(value: Any) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(value)
    )


def _timestamp_problem(
    value: Any,
    *,
    label: str,
    now: float,
    stale_after_s: float,
    future_tolerance_s: float,
) -> tuple[dict[str, Any] | None, float | None]:
    """Return ``(denial, normalized_stamp)`` for one required timestamp."""
    if not _finite_number(value):
        return _blocked(
            REASON_CORRUPT_TELEMETRY,
            f"{label} must be a finite numeric timestamp, got {value!r}",
        ), None
    stamp = float(value)
    if stamp > now + future_tolerance_s:
        return _blocked(
            REASON_FUTURE_TIMESTAMP,
            f"{label} {stamp} is after evaluation time {now} plus tolerance "
            f"{future_tolerance_s}",
        ), None
    age = now - stamp
    if age > stale_after_s:
        return _blocked(
            REASON_STALE_TELEMETRY,
            f"{label} is stale: age {age}s exceeds {stale_after_s}s",
        ), None
    return None, stamp


def assess_health_telemetry(
    snapshot: Any,
    *,
    now: float,
    stale_after_s: float = health.DEFAULT_STALE_AFTER_S,
    future_tolerance_s: float = health.DEFAULT_FUTURE_TOLERANCE_S,
) -> dict[str, Any]:
    """Return a fail-closed guard decision for a host-health snapshot.

    The function returns a denial rather than raising for adversarial snapshot
    content.  Invalid evaluation parameters also deny: a caller cannot turn a
    bad clock or freshness window into permission to mutate a unit.  Freshness
    is inclusive at ``age == stale_after_s`` and becomes stale immediately
    above it, matching the reused telemetry collector.
    """
    if not _finite_number(now):
        return _blocked(REASON_INVALID_EVALUATION, "now must be a finite number")
    if not _finite_number(stale_after_s) or stale_after_s < 0:
        return _blocked(
            REASON_INVALID_EVALUATION,
            "stale_after_s must be a finite non-negative number",
        )
    if not _finite_number(future_tolerance_s) or future_tolerance_s < 0:
        return _blocked(
            REASON_INVALID_EVALUATION,
            "future_tolerance_s must be a finite non-negative number",
        )
    evaluation_now = float(now)
    stale_window = float(stale_after_s)
    future_tolerance = float(future_tolerance_s)

    if not isinstance(snapshot, Mapping):
        return _blocked(
            REASON_CORRUPT_TELEMETRY,
            f"snapshot must be a mapping, got {type(snapshot).__name__}",
        )
    if snapshot.get("schema") != health.SCHEMA:
        return _blocked(
            REASON_CORRUPT_TELEMETRY,
            f"schema must be {health.SCHEMA!r}, got {snapshot.get('schema')!r}",
        )

    stamps: dict[str, float] = {}
    for key in ("now", "observed_at"):
        if key not in snapshot or snapshot.get(key) is None:
            return _blocked(
                REASON_MISSING_TIMESTAMP,
                f"required top-level timestamp {key!r} is missing",
            )
        denial, stamp = _timestamp_problem(
            snapshot.get(key),
            label=key,
            now=evaluation_now,
            stale_after_s=stale_window,
            future_tolerance_s=future_tolerance,
        )
        if denial is not None:
            return denial
        assert stamp is not None
        stamps[key] = stamp
    if stamps["observed_at"] > stamps["now"] + future_tolerance:
        return _blocked(
            REASON_INCONSISTENT_TIMESTAMP,
            "snapshot observed_at is later than its own collection clock",
        )

    status = snapshot.get("status")
    if status not in (health.STATUS_OK, health.STATUS_UNKNOWN):
        return _blocked(
            REASON_CORRUPT_TELEMETRY,
            f"unknown telemetry status {status!r}",
        )

    # An honest UNKNOWN snapshot may legitimately contain null metric values and
    # timestamps.  Only an OK claim must prove every required probe and stamp.
    if status == health.STATUS_OK:
        metrics = snapshot.get("metrics")
        if not isinstance(metrics, Mapping):
            return _blocked(REASON_CORRUPT_TELEMETRY, "metrics must be a mapping")
        for probe in health.REQUIRED_PROBES:
            metric = metrics.get(probe)
            if not isinstance(metric, Mapping):
                return _blocked(
                    REASON_CORRUPT_TELEMETRY,
                    f"required metric {probe!r} is missing or malformed",
                )
            if metric.get("value") is None or not _finite_number(metric.get("value")):
                return _blocked(
                    REASON_CORRUPT_TELEMETRY,
                    f"OK metric {probe!r} has no finite numeric value",
                )
            if "observed_at" not in metric or metric.get("observed_at") is None:
                return _blocked(
                    REASON_MISSING_TIMESTAMP,
                    f"required timestamp metrics.{probe}.observed_at is missing",
                )
            denial, stamp = _timestamp_problem(
                metric.get("observed_at"),
                label=f"metrics.{probe}.observed_at",
                now=evaluation_now,
                stale_after_s=stale_window,
                future_tolerance_s=future_tolerance,
            )
            if denial is not None:
                return denial
            assert stamp is not None
            if stamp > stamps["now"] + future_tolerance:
                return _blocked(
                    REASON_INCONSISTENT_TIMESTAMP,
                    f"metric {probe!r} is later than the snapshot collection clock",
                )

    claimed_hash = snapshot.get("snapshot_sha256")
    if not isinstance(claimed_hash, str) or not _SHA256_RE.fullmatch(claimed_hash):
        return _blocked(
            REASON_CORRUPT_TELEMETRY,
            "snapshot_sha256 must be a lowercase 64-digit SHA-256 value",
        )
    try:
        derived_hash = health.snapshot_hash(snapshot)
    except Exception as exc:  # adversarial mappings must fail closed, not escape
        return _blocked(
            REASON_CORRUPT_TELEMETRY,
            f"snapshot cannot be canonically hashed: {type(exc).__name__}: {exc}",
        )
    if not hmac.compare_digest(claimed_hash, derived_hash):
        return _blocked(
            REASON_CORRUPT_TELEMETRY,
            "snapshot_sha256 does not match the snapshot content",
        )

    if status == health.STATUS_UNKNOWN:
        reasons = snapshot.get("unknown_reasons")
        return _blocked(
            REASON_HEALTH_UNKNOWN,
            f"telemetry is UNKNOWN ({reasons!r}); no healthy heartbeat is inferred",
        )
    if snapshot.get("unknown_reasons"):
        return _blocked(
            REASON_CORRUPT_TELEMETRY,
            "an OK snapshot cannot carry non-empty unknown_reasons",
        )

    # A digest binds bytes; it is not proof that the claimed health semantics
    # are true (an adversary can modify a payload and recompute an unkeyed hash).
    # Rebuild from the individual readings with the reused collector and require
    # exact agreement, including derived pressure factors, ages and source tags.
    try:
        readings = {
            probe: {
                "value": snapshot["metrics"][probe]["value"],
                "observed_at": snapshot["metrics"][probe]["observed_at"],
                "source": snapshot["metrics"][probe].get("source"),
            }
            for probe in health.REQUIRED_PROBES
        }
        rebuilt = health.build_snapshot(
            readings,
            now=stamps["now"],
            observed_at=stamps["observed_at"],
            source=snapshot.get("source"),
            stale_after_s=stale_window,
            future_tolerance_s=future_tolerance,
        )
        if health.canonical(rebuilt) != health.canonical(snapshot):
            return _blocked(
                REASON_CORRUPT_TELEMETRY,
                "OK snapshot disagrees with collector-derived metrics or pressure tier",
            )
    except Exception as exc:
        return _blocked(
            REASON_CORRUPT_TELEMETRY,
            f"collector rejects the claimed OK readings: {type(exc).__name__}: {exc}",
        )

    tier = snapshot.get("tier")
    if tier in (health.TIER_ELEVATED, health.TIER_CRITICAL):
        return _blocked(
            REASON_HEALTH_THRESHOLD_BREACH,
            f"health pressure tier {tier} does not permit drop-in application",
        )
    if tier != health.TIER_NOMINAL or not health.is_heartbeat_ok(snapshot):
        return _blocked(
            REASON_CORRUPT_TELEMETRY,
            f"OK telemetry lacks a valid NOMINAL heartbeat (tier {tier!r})",
        )
    return _allowed("digest-bound telemetry is fresh, complete, OK and NOMINAL")


def is_telemetry_healthy(snapshot: Any, *, now: float, **kwargs: Any) -> bool:
    """Boolean convenience wrapper; never trusts a claimed status by itself."""
    return assess_health_telemetry(snapshot, now=now, **kwargs)["allowed"]


def _result(
    status: str,
    exit_code: int,
    *,
    target: Path,
    backup: Path,
    decision: Mapping[str, Any],
    detail: str,
    changed: bool = False,
    activation: str = ACTIVATION_NOT_ATTEMPTED,
    guard_report: Mapping[str, Any] | None = None,
    rollback_attempted: bool = False,
    rollback_restored: bool = False,
    original_error: str | None = None,
    rollback_error: str | None = None,
    result_reason: str | None = None,
) -> dict[str, Any]:
    """Build the stable, JSON-serializable caller result."""
    return {
        "schema": SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "status": status,
        "ok": exit_code == EXIT_OK,
        "exit_code": exit_code,
        "reason": result_reason if result_reason is not None else (
            decision.get("reason") if exit_code == EXIT_BLOCKED else (
                REASON_ROLLBACK_FAILED if exit_code == EXIT_ROLLBACK_FAILED else (
                    None if exit_code == EXIT_OK else REASON_APPLICATION_FAILED
                )
            )
        ),
        "detail": detail,
        "target": str(target),
        "backup": str(backup),
        "changed": changed,
        "activation": activation,
        "health_decision": dict(decision),
        "guard_report": dict(guard_report) if guard_report is not None else None,
        "rollback": {
            "attempted": rollback_attempted,
            "restored": rollback_restored,
            "backup_preserved": backup.is_file(),
            "original_error": original_error,
            "rollback_error": rollback_error,
        },
    }


def _write_stream(stream: Any, data: bytes) -> None:
    """Write all bytes, then flush and fsync; reject a silent short write."""
    written = stream.write(data)
    if written != len(data):
        raise OSError(f"short staged write: {written!r} of {len(data)} bytes")
    stream.flush()
    os.fsync(stream.fileno())


def _stage_bytes(destination: Path, data: bytes, mode: int) -> Path:
    """Create a same-directory staged file without changing ``destination``."""
    fd, raw_name = tempfile.mkstemp(
        prefix=f".{destination.name}.", suffix=".tmp", dir=str(destination.parent)
    )
    stage = Path(raw_name)
    open_fd: int | None = fd
    try:
        with os.fdopen(fd, "wb") as stream:
            open_fd = None
            _write_stream(stream, data)
        os.chmod(stage, mode)
        return stage
    except BaseException:
        if open_fd is not None:
            os.close(open_fd)
        try:
            stage.unlink()
        except FileNotFoundError:
            pass
        raise


def _best_effort_unlink(path: Path | None) -> None:
    if path is None:
        return
    try:
        path.unlink()
    except FileNotFoundError:
        pass
    except OSError:
        # Preserve the primary application/rollback error in the caller result.
        pass


def _restore_previous(target: Path, previous: bytes | None, mode: int) -> None:
    """Restore through a new stage so the durable backup is never consumed."""
    if previous is None:
        target.unlink()
        return
    restore_stage: Path | None = None
    try:
        restore_stage = _stage_bytes(target, previous, mode)
        os.replace(restore_stage, target)
        restore_stage = None
    finally:
        _best_effort_unlink(restore_stage)


def _read_existing_target(target: Path) -> tuple[bytes | None, int]:
    try:
        info = target.lstat()
    except FileNotFoundError:
        return None, 0o644
    if not stat.S_ISREG(info.st_mode):
        raise OSError("target must be a regular non-symlink file")
    return target.read_bytes(), stat.S_IMODE(info.st_mode)


def apply_guarded_dropin(
    target: str | os.PathLike[str],
    content: str | bytes,
    health_snapshot: Any,
    *,
    now: float,
    activate: Callable[[Path], None] | None = None,
    backup_path: str | os.PathLike[str] | None = None,
    base_unit_text: str | None = None,
    allowed_units: Iterable[str] | None = None,
    stale_after_s: float = health.DEFAULT_STALE_AFTER_S,
    future_tolerance_s: float = health.DEFAULT_FUTURE_TOLERANCE_S,
) -> dict[str, Any]:
    """Apply one guarded drop-in transaction and return a non-zero-on-error report.

    ``target`` and ``backup_path`` are caller-selected local paths.  No system
    path is implied.  ``base_unit_text`` optionally supplies the base unit for
    the reused static guard; the candidate itself is always analyzed.  Any
    verdict other than PASS blocks before staging.  ``activate`` performs only
    caller-defined local activation and is never invoked for blocked, partial or
    unchanged writes.
    """
    target_path = Path(target)
    backup = (
        target_path.with_name(target_path.name + ".bak")
        if backup_path is None
        else Path(backup_path)
    )
    decision = assess_health_telemetry(
        health_snapshot,
        now=now,
        stale_after_s=stale_after_s,
        future_tolerance_s=future_tolerance_s,
    )
    if not decision["allowed"]:
        return _result(
            STATUS_BLOCKED,
            EXIT_BLOCKED,
            target=target_path,
            backup=backup,
            decision=decision,
            detail="health guard denied application before any file operation",
        )
    if backup == target_path:
        denial = _blocked(REASON_INVALID_DROPIN, "backup path must differ from target")
        return _result(
            STATUS_ERROR, EXIT_ERROR, target=target_path, backup=backup,
            decision=decision, detail=denial["detail"],
        )
    if activate is not None and not callable(activate):
        return _result(
            STATUS_ERROR, EXIT_ERROR, target=target_path, backup=backup,
            decision=decision, detail="activate must be callable or None",
        )
    if isinstance(content, str):
        candidate = content.encode("utf-8")
        candidate_text = content
    elif isinstance(content, bytes):
        candidate = content
        try:
            candidate_text = content.decode("utf-8")
        except UnicodeDecodeError as exc:
            return _result(
                STATUS_ERROR, EXIT_ERROR, target=target_path, backup=backup,
                decision=decision, detail=f"drop-in is not valid UTF-8: {exc}",
            )
    else:
        return _result(
            STATUS_ERROR, EXIT_ERROR, target=target_path, backup=backup,
            decision=decision,
            detail=f"content must be str or bytes, got {type(content).__name__}",
        )
    if base_unit_text is not None and not isinstance(base_unit_text, str):
        return _result(
            STATUS_ERROR, EXIT_ERROR, target=target_path, backup=backup,
            decision=decision, detail="base_unit_text must be str or None",
        )

    unit_name = (
        target_path.parent.name[:-2]
        if target_path.parent.name.endswith(".d")
        else target_path.name
    )
    layers: list[tuple[str, str]] = []
    if base_unit_text is not None:
        layers.append((f"{unit_name}:base", base_unit_text))
    layers.append((str(target_path), candidate_text))
    try:
        static_report = unit_guard.analyze_unit_content(
            layers, name=unit_name, allowed_units=allowed_units
        )
    except Exception as exc:
        return _result(
            STATUS_ERROR, EXIT_ERROR, target=target_path, backup=backup,
            decision=decision,
            detail=f"drop-in analysis failed: {type(exc).__name__}: {exc}",
        )
    guard_payload = static_report.to_payload()
    if static_report.verdict != unit_guard.VERDICT_PASS:
        denial = _blocked(
            REASON_GUARD_DRIFT,
            f"drop-in guard verdict {static_report.verdict}; application refused",
        )
        return _result(
            STATUS_BLOCKED,
            EXIT_BLOCKED,
            target=target_path,
            backup=backup,
            decision=denial,
            detail=denial["detail"],
            guard_report=guard_payload,
            result_reason=REASON_GUARD_DRIFT,
        )

    stage: Path | None = None
    replaced = False
    previous: bytes | None = None
    previous_mode = 0o644
    try:
        parent_info = target_path.parent.lstat()
        if not stat.S_ISDIR(parent_info.st_mode):
            raise OSError("target parent must be a real non-symlink directory")
        backup_parent_info = backup.parent.lstat()
        if not stat.S_ISDIR(backup_parent_info.st_mode):
            raise OSError("backup parent must be a real non-symlink directory")
        previous, previous_mode = _read_existing_target(target_path)
        if previous == candidate:
            return _result(
                STATUS_UNCHANGED,
                EXIT_OK,
                target=target_path,
                backup=backup,
                decision=decision,
                detail="target already contains exactly the requested drop-in",
                activation=ACTIVATION_NOT_NEEDED,
                guard_report=guard_payload,
            )

        stage = _stage_bytes(target_path, candidate, previous_mode)
        if previous is not None:
            backup_stage: Path | None = None
            try:
                backup_stage = _stage_bytes(backup, previous, previous_mode)
                os.replace(backup_stage, backup)
                backup_stage = None
            finally:
                _best_effort_unlink(backup_stage)

        os.replace(stage, target_path)
        stage = None
        replaced = True
        if activate is not None:
            activate(target_path)
        return _result(
            STATUS_APPLIED,
            EXIT_OK,
            target=target_path,
            backup=backup,
            decision=decision,
            detail="drop-in committed; injected activation completed",
            changed=True,
            activation=ACTIVATION_CANDIDATE if activate is not None else ACTIVATION_NOT_REQUESTED,
            guard_report=guard_payload,
        )
    except BaseException as exc:
        _best_effort_unlink(stage)
        original = f"{type(exc).__name__}: {exc}"
        if not replaced:
            if not isinstance(exc, Exception):
                raise
            return _result(
                STATUS_ERROR,
                EXIT_ERROR,
                target=target_path,
                backup=backup,
                decision=decision,
                detail=f"application failed before target replacement: {original}",
                activation=ACTIVATION_NOT_ATTEMPTED,
                guard_report=guard_payload,
                original_error=original,
            )

        rollback_error: str | None = None
        restored = False
        try:
            _restore_previous(target_path, previous, previous_mode)
            restored = True
            if activate is not None:
                activate(target_path)
        except BaseException as restore_exc:
            if not isinstance(restore_exc, Exception):
                raise
            rollback_error = f"{type(restore_exc).__name__}: {restore_exc}"

        if not isinstance(exc, Exception):
            # Preserve interruption semantics after restoring the last known
            # good configuration (or after a best-effort rollback refusal).
            raise
        if rollback_error is not None:
            return _result(
                STATUS_ROLLBACK_FAILED,
                EXIT_ROLLBACK_FAILED,
                target=target_path,
                backup=backup,
                decision=decision,
                detail=(
                    f"activation/application failed ({original}); rollback also failed "
                    f"({rollback_error}); backup retained when available"
                ),
                changed=True,
                activation=ACTIVATION_UNCERTAIN,
                guard_report=guard_payload,
                rollback_attempted=True,
                rollback_restored=restored,
                original_error=original,
                rollback_error=rollback_error,
            )
        return _result(
            STATUS_ROLLED_BACK,
            EXIT_ERROR,
            target=target_path,
            backup=backup,
            decision=decision,
            detail=f"application failed ({original}); previous configuration restored",
            changed=False,
            activation=(
                ACTIVATION_PREVIOUS_RESTORED
                if activate is not None
                else ACTIVATION_NOT_REQUESTED
            ),
            guard_report=guard_payload,
            rollback_attempted=True,
            rollback_restored=True,
            original_error=original,
            result_reason=REASON_ACTIVATION_FAILED,
        )


# Short integration aliases; both retain the same explicit result contract.
evaluate_health_guard = assess_health_telemetry
apply_dropin_guard = apply_guarded_dropin


__all__ = [
    "SCHEMA",
    "SOURCE_REFS",
    "DECISION_ALLOW",
    "DECISION_BLOCK",
    "STATUS_APPLIED",
    "STATUS_UNCHANGED",
    "STATUS_BLOCKED",
    "STATUS_ERROR",
    "STATUS_ROLLED_BACK",
    "STATUS_ROLLBACK_FAILED",
    "EXIT_OK",
    "EXIT_ERROR",
    "EXIT_BLOCKED",
    "EXIT_ROLLBACK_FAILED",
    "REASON_MISSING_TIMESTAMP",
    "REASON_STALE_TELEMETRY",
    "REASON_FUTURE_TIMESTAMP",
    "REASON_INCONSISTENT_TIMESTAMP",
    "REASON_CORRUPT_TELEMETRY",
    "REASON_HEALTH_UNKNOWN",
    "REASON_HEALTH_THRESHOLD_BREACH",
    "REASON_GUARD_DRIFT",
    "assess_health_telemetry",
    "evaluate_health_guard",
    "is_telemetry_healthy",
    "apply_guarded_dropin",
    "apply_dropin_guard",
]
