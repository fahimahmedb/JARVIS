"""V27 F19 change-signal integration (M03) -- pure local DEV candidate.

Integrates F19 page-change detection (browser/web adapter, L06) with two real
repository interfaces, inspected read-only at their exact paths:

* ``candidate_next/m02/source_freshness.py`` -- a change is actionable *only*
  when its identity/version is present in the freshness judgment's accepted
  evidence (:func:`source_freshness.select_current_evidence`).  A revoked,
  stale or conflicting source is therefore refused before any alert exists.
  :func:`select_fresh_evidence` wraps the real module (loaded by file path,
  no package assumptions); :func:`assess_change_signals` also accepts any
  duck-typed evidence (objects or mappings with ``identity``/``version``).
* ``candidate_next/m01/v27_host_health_telemetry.py`` -- bounded honest
  telemetry conventions: canonical JSON + SHA-256 binding (same semantics as
  ``jarvis.core``), soft "limited signal" statuses instead of fabricated
  verdicts, and hard rejections carrying a stable ``reason``.

Acceptance mapping (PRODUCT:F19):

* Substantial change from an admitted source -> ``ALERT`` record carrying a
  bounded diff signal; the per-watch :class:`StopCondition` is enforced via
  ``alert_counts`` feedback, so once ``max_alerts`` are consumed the record
  becomes ``HELD``/``STOP_REACHED`` with ``alertable=False`` (demonstrated
  stop condition -- no further Owner pressure is possible).  The feedback is
  monotone: ``updated_alert_counts`` always carries every known non-zero
  count forward (refusals, holds and stop-reached cycles included), so
  re-injecting a report's counts into the next cycle can never reset a
  consumed counter and revive an alert.
* Duplicate observations/watches and forbidden or non-fresh sources are
  refused *before* any diff is emitted or an alert becomes actionable.
* ``INACCESSIBLE`` or ``AMBIGUOUS`` pages yield only a bounded ``LIMITED``
  signal with no change ratio and no alert -- never a false change.
* A missing stop condition yields ``HELD``/``STOP_CONDITION_MISSING`` with no
  signal and ``alertable=False``, even for a real substantial change.

Hard boundaries (DEV_CANDIDATE_ONLY): pure stdlib, no I/O except the explicit
optional load of the read-only M02 file inside :func:`load_source_freshness`,
no network, no wall clock (all inputs are caller-supplied), no production
mutation, no secrets.  Every collection and string is bounded; overflow is a
hard :class:`ChangeSignalError`, never a silent truncation of an input.
This is a DEV candidate only: not product-qualified.
"""
from __future__ import annotations

import difflib
import hashlib
import importlib.util
import json
import sys
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

SCHEMA = "jarvis.f19_change_signal/1"
SOURCE_REFS = ("PRODUCT:F19",)

# ---------------------------------------------------------------------------
# Frozen bounds (inputs overflow hard; *outputs* are bounded by construction).
# ---------------------------------------------------------------------------
MAX_WATCHES = 128
MAX_OBSERVATIONS = 256
MAX_EVIDENCE = 128
MAX_FORBIDDEN = 128
MAX_BASELINES = 128
MAX_ALERT_COUNTS = 128
MAX_IDENTITY_LENGTH = 128
MAX_VERSION_LENGTH = 128
MAX_LABEL_LENGTH = 64
MAX_CONTENT_CHARS = 65536
MAX_BASELINE_CHARS = 65536
MAX_ALERTS_OBSERVED = 1_000_000
MAX_STOP_ALERTS = 64
MAX_EXCERPT_LINES = 16
MAX_EXCERPT_CHARS = 2000

# A changed-line fraction at or above this is substantial; strictly below is
# minor and never actionable.  Frozen here so a reviewer can reproduce it.
SUBSTANTIAL_RATIO = 0.34

# ---------------------------------------------------------------------------
# Outcomes, dispositions, reasons (frozen vocabularies keep telemetry bounded).
# ---------------------------------------------------------------------------
OUTCOME_FETCHED = "FETCHED"
OUTCOME_INACCESSIBLE = "INACCESSIBLE"
OUTCOME_AMBIGUOUS = "AMBIGUOUS"
OUTCOMES = (OUTCOME_FETCHED, OUTCOME_INACCESSIBLE, OUTCOME_AMBIGUOUS)

DISPOSITION_ALERT = "ALERT"
DISPOSITION_HELD = "HELD"
DISPOSITION_LIMITED = "LIMITED"
DISPOSITION_REFUSED = "REFUSED"
DISPOSITION_NONE = "NONE"
DISPOSITIONS = (
    DISPOSITION_ALERT,
    DISPOSITION_HELD,
    DISPOSITION_LIMITED,
    DISPOSITION_REFUSED,
    DISPOSITION_NONE,
)

REASON_SUBSTANTIAL_CHANGE = "SUBSTANTIAL_CHANGE"
REASON_STOP_REACHED = "STOP_REACHED"
REASON_STOP_CONDITION_MISSING = "STOP_CONDITION_MISSING"
REASON_BASELINE_MISSING = "BASELINE_MISSING"
REASON_VERSION_MISMATCH = "VERSION_MISMATCH"
REASON_FORBIDDEN_SOURCE = "FORBIDDEN_SOURCE"
REASON_NOT_IN_FRESH_EVIDENCE = "NOT_IN_FRESH_EVIDENCE"
REASON_DUPLICATE_WATCH = "DUPLICATE_WATCH"
REASON_DUPLICATE_OBSERVATION = "DUPLICATE_OBSERVATION"
REASON_PAGE_INACCESSIBLE = "PAGE_INACCESSIBLE"
REASON_PAGE_AMBIGUOUS = "PAGE_AMBIGUOUS"
REASON_NO_CHANGE = "NO_CHANGE"
REASON_MINOR_CHANGE = "MINOR_CHANGE"
REASONS = (
    REASON_SUBSTANTIAL_CHANGE,
    REASON_STOP_REACHED,
    REASON_STOP_CONDITION_MISSING,
    REASON_BASELINE_MISSING,
    REASON_VERSION_MISMATCH,
    REASON_FORBIDDEN_SOURCE,
    REASON_NOT_IN_FRESH_EVIDENCE,
    REASON_DUPLICATE_WATCH,
    REASON_DUPLICATE_OBSERVATION,
    REASON_PAGE_INACCESSIBLE,
    REASON_PAGE_AMBIGUOUS,
    REASON_NO_CHANGE,
    REASON_MINOR_CHANGE,
)

SIGNAL_SUBSTANTIAL = "SUBSTANTIAL"
SIGNAL_MINOR = "MINOR"
SIGNAL_UNCHANGED = "UNCHANGED"
SIGNAL_LIMITED = "LIMITED"
SIGNAL_KINDS = (SIGNAL_SUBSTANTIAL, SIGNAL_MINOR, SIGNAL_UNCHANGED, SIGNAL_LIMITED)

# Hard-rejection reasons (structurally impossible inputs, m01-style).
REASON_INVALID_READING = "INVALID_READING"
REASON_DUPLICATE_EVIDENCE = "DUPLICATE_EVIDENCE_CONFLICT"

TRUNCATION_MARKER = "..."


class ChangeSignalError(ValueError):
    """Hard rejection with a stable ``reason`` for an impossible input."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


# ---------------------------------------------------------------------------
# Shared canonicalization (same semantics as jarvis.core / m01 telemetry).
# ---------------------------------------------------------------------------
def canonical(value: Any) -> str:
    """Canonical JSON (sorted keys, compact, no NaN)."""
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def digest(data: bytes) -> str:
    """SHA-256 hex digest."""
    return hashlib.sha256(data).hexdigest()


def _content_sha256(text: str) -> str:
    return digest(text.encode("utf-8"))


# ---------------------------------------------------------------------------
# Validation helpers (m02 token conventions).
# ---------------------------------------------------------------------------
def _validate_token(name: str, value: object, limit: int) -> str:
    if (
        type(value) is not str
        or not value
        or len(value) > limit
        or value != value.strip()
    ):
        raise ChangeSignalError(
            REASON_INVALID_READING,
            f"{name} must be a non-empty, trimmed string of at most {limit} chars",
        )
    return value


def _validate_content(name: str, value: object, limit: int) -> str:
    if type(value) is not str or len(value) > limit:
        raise ChangeSignalError(
            REASON_INVALID_READING,
            f"{name} must be a str of at most {limit} chars",
        )
    return value


def _validate_bounded_int(name: str, value: object, low: int, high: int) -> int:
    if isinstance(value, bool) or type(value) is not int or not low <= value <= high:
        raise ChangeSignalError(
            REASON_INVALID_READING,
            f"{name} must be an int in [{low}, {high}]",
        )
    return value


# ---------------------------------------------------------------------------
# Inputs.
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class StopCondition:
    """Explicit stop rule: at most ``max_alerts`` actionable alerts per watch.

    ``label`` is a short reviewer-facing tag bound into every emitted signal,
    so a record always shows *which* stop rule gates it.
    """

    max_alerts: int
    label: str = "f19-stop"

    def __post_init__(self) -> None:
        _validate_bounded_int("max_alerts", self.max_alerts, 1, MAX_STOP_ALERTS)
        _validate_token("label", self.label, MAX_LABEL_LENGTH)

    def is_exhausted(self, used: int) -> bool:
        return used >= self.max_alerts

    def remaining(self, used: int) -> int:
        return max(self.max_alerts - used, 0)


@dataclass(frozen=True)
class Watch:
    """One monitored page. ``stop_condition=None`` disables all alerting."""

    identity: str
    version: str
    stop_condition: StopCondition | None = None

    def __post_init__(self) -> None:
        _validate_token("identity", self.identity, MAX_IDENTITY_LENGTH)
        _validate_token("version", self.version, MAX_VERSION_LENGTH)
        if self.stop_condition is not None and not isinstance(self.stop_condition, StopCondition):
            raise ChangeSignalError(REASON_INVALID_READING, "stop_condition must be a StopCondition or None")


@dataclass(frozen=True)
class PageObservation:
    """One F19 fetch outcome for an identity. No clock is stored or inferred.

    ``INACCESSIBLE`` must carry no content (there is nothing to diff); an
    ``AMBIGUOUS`` page may carry content, but it is never diffed: ambiguity
    must not become a false change.
    """

    identity: str
    outcome: str
    content: str | None = None
    version: str | None = None

    def __post_init__(self) -> None:
        _validate_token("identity", self.identity, MAX_IDENTITY_LENGTH)
        if self.outcome not in OUTCOMES:
            raise ChangeSignalError(REASON_INVALID_READING, f"outcome must be one of {OUTCOMES}")
        if self.outcome == OUTCOME_FETCHED:
            _validate_content("content", self.content, MAX_CONTENT_CHARS)
        elif self.outcome == OUTCOME_INACCESSIBLE:
            if self.content is not None:
                raise ChangeSignalError(
                    REASON_INVALID_READING, "INACCESSIBLE observation must not carry content"
                )
        elif self.content is not None:
            _validate_content("content", self.content, MAX_CONTENT_CHARS)
        if self.version is not None:
            _validate_token("version", self.version, MAX_VERSION_LENGTH)


# ---------------------------------------------------------------------------
# Outputs.
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class DiffSignal:
    """Bounded diff evidence; excerpt size is capped by construction."""

    identity: str
    kind: str
    change_ratio: float | None
    changed_lines: int
    excerpt: tuple[str, ...]
    truncated: bool
    baseline_sha256: str | None
    observed_sha256: str | None
    stop_label: str | None
    signal_sha256: str

    def payload(self) -> dict:
        return {
            "schema": SCHEMA,
            "identity": self.identity,
            "kind": self.kind,
            "change_ratio": self.change_ratio,
            "changed_lines": self.changed_lines,
            "excerpt": list(self.excerpt),
            "truncated": self.truncated,
            "baseline_sha256": self.baseline_sha256,
            "observed_sha256": self.observed_sha256,
            "stop_label": self.stop_label,
        }


@dataclass(frozen=True)
class ChangeRecord:
    """Per-watch verdict. Only ``ALERT`` is actionable Owner pressure."""

    identity: str
    disposition: str
    reason: str
    alertable: bool
    stop_remaining: int | None
    signal: DiffSignal | None


@dataclass(frozen=True)
class ChangeReport:
    """Deterministic batch result with bounded non-identifying telemetry."""

    records: tuple[ChangeRecord, ...]
    telemetry: dict
    actionable_count: int
    updated_alert_counts: dict
    report_sha256: str

    def by_identity(self) -> dict:
        return {record.identity: record for record in self.records}

    def payload(self) -> dict:
        return {
            "schema": SCHEMA,
            "records": [
                {
                    "identity": r.identity,
                    "disposition": r.disposition,
                    "reason": r.reason,
                    "alertable": r.alertable,
                    "stop_remaining": r.stop_remaining,
                    "signal_sha256": None if r.signal is None else r.signal.signal_sha256,
                }
                for r in self.records
            ],
            "telemetry": self.telemetry,
            "actionable_count": self.actionable_count,
            "updated_alert_counts": dict(self.updated_alert_counts),
        }


# ---------------------------------------------------------------------------
# Diff computation (pure, bounded).
# ---------------------------------------------------------------------------
def _split(text: str) -> list:
    return text.splitlines()


def compute_diff(baseline: str, observed: str) -> tuple:
    """Return (change_ratio, changed_lines, excerpt, truncated), all bounded.

    ``change_ratio`` is the fraction of changed lines relative to the longer
    document, clamped to [0, 1].  The excerpt is a unified diff capped to
    :data:`MAX_EXCERPT_LINES` lines and :data:`MAX_EXCERPT_CHARS` characters;
    ``truncated`` says whether content was dropped from the *output* only.
    """
    a = _split(baseline)
    b = _split(observed)
    if a == b:
        return 0.0, 0, (), False

    changed = 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        if tag == "replace":
            changed += max(i2 - i1, j2 - j1)
        else:
            changed += max(i2 - i1, j2 - j1)
    total = max(len(a), len(b), 1)
    ratio = min(changed / total, 1.0)

    excerpt: list = []
    used_chars = 0
    truncated = False
    for line in difflib.unified_diff(a, b, lineterm="", n=1):
        if line.startswith("---") or line.startswith("+++"):
            continue
        if len(excerpt) >= MAX_EXCERPT_LINES or used_chars + len(line) + 1 > MAX_EXCERPT_CHARS:
            truncated = True
            break
        excerpt.append(line)
        used_chars += len(line) + 1
    if truncated and excerpt:
        excerpt[-1] = TRUNCATION_MARKER
    return ratio, changed, tuple(excerpt), truncated


def _make_signal(identity: str, kind: str, ratio, changed_lines, excerpt, truncated,
                 baseline_sha, observed_sha, stop_label) -> DiffSignal:
    signal = DiffSignal(
        identity=identity,
        kind=kind,
        change_ratio=ratio,
        changed_lines=changed_lines,
        excerpt=tuple(excerpt),
        truncated=truncated,
        baseline_sha256=baseline_sha,
        observed_sha256=observed_sha,
        stop_label=stop_label,
        signal_sha256="",
    )
    bound = digest(canonical(signal.payload()).encode("utf-8"))
    return DiffSignal(
        identity=signal.identity,
        kind=signal.kind,
        change_ratio=signal.change_ratio,
        changed_lines=signal.changed_lines,
        excerpt=signal.excerpt,
        truncated=signal.truncated,
        baseline_sha256=signal.baseline_sha256,
        observed_sha256=signal.observed_sha256,
        stop_label=signal.stop_label,
        signal_sha256=bound,
    )


def _record(identity: str, disposition: str, reason: str, *, alertable: bool = False,
            stop_remaining: int | None = None, signal: DiffSignal | None = None) -> ChangeRecord:
    return ChangeRecord(
        identity=identity,
        disposition=disposition,
        reason=reason,
        alertable=alertable,
        stop_remaining=stop_remaining,
        signal=signal,
    )


# ---------------------------------------------------------------------------
# M02 source-freshness connection (read-only integration target).
# ---------------------------------------------------------------------------
_FRESHNESS_PATH = Path(__file__).resolve().parents[1] / "m02" / "source_freshness.py"


def load_source_freshness() -> ModuleType:
    """Load the real M02 freshness module by file path (no package guesses).

    The module is registered in ``sys.modules`` before execution because its
    ``@dataclass`` declarations resolve annotations through that registry on
    CPython 3.12.  Repeated calls reuse that registered instance so callers
    always share one ``SourceRef`` class (M02 checks ``isinstance``).
    """
    cached = sys.modules.get("jarvis_f19_source_freshness")
    if isinstance(cached, ModuleType) and getattr(cached, "__file__", None) == str(_FRESHNESS_PATH):
        return cached
    spec = importlib.util.spec_from_file_location("jarvis_f19_source_freshness", _FRESHNESS_PATH)
    if spec is None or spec.loader is None:
        raise ChangeSignalError(REASON_INVALID_READING, f"cannot load freshness module at {_FRESHNESS_PATH}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(spec.name, None)
        raise
    return module


def select_fresh_evidence(sources: Iterable, *, current_versions: Mapping, current_acl: Mapping,
                          reference_time: Any, freshness: ModuleType | None = None) -> tuple:
    """Delegate to M02 ``select_current_evidence``; entire output is admissible."""
    module = freshness if freshness is not None else load_source_freshness()
    return tuple(module.select_current_evidence(
        sources, current_versions=current_versions, current_acl=current_acl, reference_time=reference_time,
    ))


def _evidence_index(fresh_evidence: Iterable) -> dict:
    """Map identity -> admitted version. Accepts EvidenceRef-like or mappings."""
    entries = tuple(fresh_evidence)
    if len(entries) > MAX_EVIDENCE:
        raise ChangeSignalError(REASON_INVALID_READING, f"at most {MAX_EVIDENCE} evidence entries are accepted")
    index: dict = {}
    for entry in entries:
        if isinstance(entry, Mapping):
            identity, version = entry.get("identity"), entry.get("version")
        else:
            identity, version = getattr(entry, "identity", None), getattr(entry, "version", None)
        _validate_token("evidence identity", identity, MAX_IDENTITY_LENGTH)
        _validate_token("evidence version", version, MAX_VERSION_LENGTH)
        if identity in index and index[identity] != version:
            raise ChangeSignalError(
                REASON_DUPLICATE_EVIDENCE, f"conflicting fresh evidence versions for {identity}"
            )
        index[identity] = version
    return index


# ---------------------------------------------------------------------------
# Main entry point.
# ---------------------------------------------------------------------------
def assess_change_signals(
    watches: Iterable[Watch],
    observations: Iterable[PageObservation],
    *,
    baselines: Mapping[str, str],
    fresh_evidence: Iterable,
    forbidden_identities: Collection[str] = (),
    alert_counts: Mapping[str, int] | None = None,
) -> ChangeReport:
    """Judge F19 observations against admitted fresh evidence and stop rules.

    Ordering enforces the SFD: forbidden, duplicate, missing-stop and missing
    evidence are resolved *before* any diff signal can become actionable.
    ``baselines`` maps identity to the previously accepted page text; a fetch
    without a baseline is held (no first-run alert, never a false change).
    ``alert_counts`` feeds prior actionable alerts per identity so the
    :class:`StopCondition` demonstrably stops Owner pressure.
    """
    watch_items = tuple(watches)
    if len(watch_items) > MAX_WATCHES:
        raise ChangeSignalError(REASON_INVALID_READING, f"at most {MAX_WATCHES} watches are accepted")
    if any(not isinstance(watch, Watch) for watch in watch_items):
        raise ChangeSignalError(REASON_INVALID_READING, "watches must contain only Watch instances")

    obs_items = tuple(observations)
    if len(obs_items) > MAX_OBSERVATIONS:
        raise ChangeSignalError(REASON_INVALID_READING, f"at most {MAX_OBSERVATIONS} observations are accepted")
    if any(not isinstance(obs, PageObservation) for obs in obs_items):
        raise ChangeSignalError(REASON_INVALID_READING, "observations must contain only PageObservation instances")

    if not isinstance(baselines, Mapping) or len(baselines) > MAX_BASELINES:
        raise ChangeSignalError(
            REASON_INVALID_READING, f"baselines must be a mapping of at most {MAX_BASELINES} entries"
        )
    safe_baselines: dict = {}
    for identity, text in baselines.items():
        _validate_token("baseline identity", identity, MAX_IDENTITY_LENGTH)
        safe_baselines[identity] = _validate_content("baseline content", text, MAX_BASELINE_CHARS)

    if not isinstance(forbidden_identities, Collection):
        raise ChangeSignalError(REASON_INVALID_READING, "forbidden_identities must be a collection")
    forbidden = frozenset(
        _validate_token("forbidden identity", item, MAX_IDENTITY_LENGTH) for item in forbidden_identities
    )
    if len(forbidden_identities) > MAX_FORBIDDEN:
        raise ChangeSignalError(REASON_INVALID_READING, f"at most {MAX_FORBIDDEN} forbidden identities are accepted")

    if alert_counts is None:
        alert_counts = {}
    if not isinstance(alert_counts, Mapping) or len(alert_counts) > MAX_ALERT_COUNTS:
        raise ChangeSignalError(
            REASON_INVALID_READING, f"alert_counts must be a mapping of at most {MAX_ALERT_COUNTS} entries"
        )
    used_counts: dict = {}
    for identity, used in alert_counts.items():
        _validate_token("alert identity", identity, MAX_IDENTITY_LENGTH)
        used_counts[identity] = _validate_bounded_int("alert count", used, 0, MAX_ALERTS_OBSERVED)

    evidence = _evidence_index(fresh_evidence)

    obs_by_identity: dict = {}
    duplicate_identities: set = set()
    for obs in obs_items:
        if obs.identity in obs_by_identity:
            duplicate_identities.add(obs.identity)
            continue
        obs_by_identity[obs.identity] = obs

    watch_identities: dict = {}
    duplicated_watch_ids: set = set()
    for watch in watch_items:
        if watch.identity in watch_identities:
            duplicated_watch_ids.add(watch.identity)
        else:
            watch_identities[watch.identity] = watch

    records: list = []
    updated: dict = {}
    for identity in sorted(watch_identities):
        watch = watch_identities[identity]
        stop = watch.stop_condition
        used = used_counts.get(identity, 0)
        stop_label = None if stop is None else stop.label
        remaining = None if stop is None else stop.remaining(used)
        obs = obs_by_identity.get(identity)
        if used > 0:
            # Monotone stop-rule memory: every known count is carried into
            # ``updated_alert_counts`` -- including refusal, hold and limited
            # paths -- so re-injecting a report's counts can never reset a
            # partially or fully consumed StopCondition.  A watch that has
            # reached its stop stays stopped across cycles.
            updated[identity] = used

        # Refusals that must precede any diff or alert, in fail-closed order.
        if identity in duplicated_watch_ids:
            records.append(_record(identity, DISPOSITION_REFUSED, REASON_DUPLICATE_WATCH))
            continue
        if identity in forbidden:
            records.append(_record(identity, DISPOSITION_REFUSED, REASON_FORBIDDEN_SOURCE))
            continue
        if stop is None:
            records.append(_record(identity, DISPOSITION_HELD, REASON_STOP_CONDITION_MISSING))
            continue
        if obs is None:
            continue
        if identity in duplicate_identities:
            records.append(_record(identity, DISPOSITION_REFUSED, REASON_DUPLICATE_OBSERVATION))
            continue
        admitted_version = evidence.get(identity)
        if admitted_version is None:
            records.append(_record(identity, DISPOSITION_REFUSED, REASON_NOT_IN_FRESH_EVIDENCE))
            continue
        if obs.version is not None and obs.version != admitted_version:
            records.append(_record(identity, DISPOSITION_HELD, REASON_VERSION_MISMATCH, stop_remaining=remaining))
            continue

        if obs.outcome == OUTCOME_INACCESSIBLE:
            signal = _make_signal(
                identity, SIGNAL_LIMITED, None, 0, (), False,
                None if identity not in safe_baselines else _content_sha256(safe_baselines[identity]),
                None, stop_label,
            )
            records.append(_record(identity, DISPOSITION_LIMITED, REASON_PAGE_INACCESSIBLE,
                                   stop_remaining=remaining, signal=signal))
            continue
        if obs.outcome == OUTCOME_AMBIGUOUS:
            signal = _make_signal(
                identity, SIGNAL_LIMITED, None, 0, (), False,
                None if identity not in safe_baselines else _content_sha256(safe_baselines[identity]),
                None if obs.content is None else _content_sha256(obs.content), stop_label,
            )
            records.append(_record(identity, DISPOSITION_LIMITED, REASON_PAGE_AMBIGUOUS,
                                   stop_remaining=remaining, signal=signal))
            continue

        baseline = safe_baselines.get(identity)
        observed_sha = _content_sha256(obs.content)
        if baseline is None:
            # First observation: held, no alert. An unknown baseline must not
            # manufacture a "change" against nothing.
            records.append(_record(identity, DISPOSITION_HELD, REASON_BASELINE_MISSING, stop_remaining=remaining))
            continue
        baseline_sha = _content_sha256(baseline)
        if baseline_sha == observed_sha:
            signal = _make_signal(identity, SIGNAL_UNCHANGED, 0.0, 0, (), False,
                                  baseline_sha, observed_sha, stop_label)
            records.append(_record(identity, DISPOSITION_NONE, REASON_NO_CHANGE,
                                   stop_remaining=remaining, signal=signal))
            continue

        ratio, changed_lines, excerpt, truncated = compute_diff(baseline, obs.content)
        if ratio < SUBSTANTIAL_RATIO:
            signal = _make_signal(identity, SIGNAL_MINOR, ratio, changed_lines, excerpt, truncated,
                                  baseline_sha, observed_sha, stop_label)
            records.append(_record(identity, DISPOSITION_NONE, REASON_MINOR_CHANGE,
                                   stop_remaining=remaining, signal=signal))
            continue

        signal = _make_signal(identity, SIGNAL_SUBSTANTIAL, ratio, changed_lines, excerpt, truncated,
                              baseline_sha, observed_sha, stop_label)
        if stop.is_exhausted(used):
            records.append(_record(identity, DISPOSITION_HELD, REASON_STOP_REACHED,
                                   stop_remaining=0, signal=signal))
            continue
        updated[identity] = used + 1
        records.append(_record(identity, DISPOSITION_ALERT, REASON_SUBSTANTIAL_CHANGE,
                               alertable=True, stop_remaining=stop.remaining(used + 1), signal=signal))

    # Counts for identities with no current watch are carried forward too:
    # dropping them would silently reset the counter the moment a watch is
    # re-added, letting a stopped identity alert again.  The merged tracker is
    # itself re-validated on the next cycle, so it must stay within bounds.
    for identity, used in used_counts.items():
        if used > 0:
            updated.setdefault(identity, used)
    if len(updated) > MAX_ALERT_COUNTS:
        raise ChangeSignalError(
            REASON_INVALID_READING,
            f"alert tracking would exceed {MAX_ALERT_COUNTS} identities",
        )

    by_disposition = {name: 0 for name in DISPOSITIONS}
    by_reason = {name: 0 for name in REASONS}
    for record in records:
        by_disposition[record.disposition] += 1
        by_reason[record.reason] += 1
    telemetry = {
        "schema": SCHEMA + ".telemetry",
        # Counts only: identities and content never enter the telemetry.
        "counts": {
            # Honest submission count: every watch counts, including each
            # duplicate (3 watches on one identity report 3, not 2).
            "watches": len(watch_items),
            "duplicate_watch_identities": len(duplicated_watch_ids),
            "observations": len(obs_items),
            "duplicate_observation_identities": len(duplicate_identities),
            "unmatched_observations": len(set(obs_by_identity) - set(watch_identities)),
            "by_disposition": by_disposition,
            "by_reason": by_reason,
        },
        "actionable_count": sum(1 for r in records if r.alertable),
        "signals_emitted": sum(1 for r in records if r.signal is not None),
        "signals_truncated": sum(1 for r in records if r.signal is not None and r.signal.truncated),
        "limits": {
            "max_excerpt_lines": MAX_EXCERPT_LINES,
            "max_excerpt_chars": MAX_EXCERPT_CHARS,
            "substantial_ratio": SUBSTANTIAL_RATIO,
        },
    }

    actionable = telemetry["counts"]["by_disposition"][DISPOSITION_ALERT]
    report = ChangeReport(
        records=tuple(records),
        telemetry=telemetry,
        actionable_count=actionable,
        updated_alert_counts=updated,
        report_sha256="",
    )
    bound = digest(canonical(report.payload()).encode("utf-8"))
    return ChangeReport(
        records=report.records,
        telemetry=report.telemetry,
        actionable_count=report.actionable_count,
        updated_alert_counts=report.updated_alert_counts,
        report_sha256=bound,
    )


__all__ = [
    "ChangeRecord",
    "ChangeReport",
    "ChangeSignalError",
    "DiffSignal",
    "PageObservation",
    "StopCondition",
    "SUBSTANTIAL_RATIO",
    "Watch",
    "assess_change_signals",
    "canonical",
    "compute_diff",
    "digest",
    "load_source_freshness",
    "select_fresh_evidence",
]
