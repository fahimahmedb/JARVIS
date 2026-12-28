#!/usr/bin/env python3
"""OWNER-20261227-G · M06 — native-control fixture → pinned selection reference binding.

Read from the versioned source ``tools/m06_l10_native_controls_dev.py`` at
revision 631367edd514c0bc2f2c27147369a21398ef07b3, function ``selection_tests``:

* candidate tuple shape ``(tier, str(root), rank, path)``;
* ``pick_skill_candidate`` observables — a higher-precedence tier wins, and
  same-tier candidates of one root are ambiguous unless their bytes are
  provably identical (then native rank order decides), other roots ambiguous;
* ``selected_pin`` — the winner must not be a symlink and its git blob must
  equal ``SKILL_PIN``;
* the seven ``SKILL_VERSION`` scenario labels, bound one by one in
  ``NATIVE_CONTROL_SCENARIOS``;
* ``SKILL_PIN`` and ``PINS["agent/skill_utils.py"]`` as contract anchors.

Deliverable (DEV_CANDIDATE_ONLY): an executable candidate that builds pinned
selection identity from native control fixtures and compares it with the
expected input reference. Control is established only when the reference
belongs to this selection, is present in it, is the selected identity and
carries the pinned content. A reference absent from the selection, a
reference belonging to another selection, an ambiguous selection or an
unpinned winner never establishes control. No model call, no network, no
write outside the fixture base, no skill activation, no product
qualification.

Limits: the pinned native ``agent/skill_utils.py`` tree is absent from this
sandbox, so ``pick``/rank are reproduced on the seven observable scenarios of
the versioned source, not extracted from the pinned native file; the tier
labels are fixture labels and no native tier value is claimed.
"""

from __future__ import annotations

import argparse
import ast
from dataclasses import dataclass, field
import hashlib
import os
from pathlib import Path
import re
import tempfile
from typing import Any, Callable, Dict, Optional, Tuple

SOURCE_PATH = "tools/m06_l10_native_controls_dev.py"
SOURCE_REVISION = "631367edd514c0bc2f2c27147369a21398ef07b3"
PINNED_SKILL_FIXTURE = "evidence/m06/l10/receipt-skill/SKILL.md"
SKILL_PIN = "1418ea85f9c5747eae641af53969c5e849e0b109"
SKILL_UTILS_PIN = "8b8ef9fe2513bf5a45c59bfcf71c5b0e1f02d71f"

# Fixture tier labels: the precedence pair demonstrated by selection_tests;
# native tier values live in the pinned skill_utils tree, not claimed here.
TIER_PROJECT = "project"
TIER_LOCAL = "local"
TIER_PRECEDENCE = (TIER_PROJECT, TIER_LOCAL)

ESTABLISHED = "ESTABLISHED"
REFERENCE_IN_ANOTHER_SELECTION = "REFERENCE_IN_ANOTHER_SELECTION"
REFERENCE_ABSENT = "REFERENCE_ABSENT"
REFERENCE_CONTENT_MISMATCH = "REFERENCE_CONTENT_MISMATCH"
NO_UNIQUE_SELECTION = "NO_UNIQUE_SELECTION"
SELECTION_MISMATCH = "SELECTION_MISMATCH"
SELECTION_NOT_PINNED = "SELECTION_NOT_PINNED"

# Declared counters: model_calls/network_calls stay zero by construction and
# are proven by the test suite; fixture_writes counts every guarded write.
ACTIVITY = {"model_calls": 0, "network_calls": 0, "fixture_writes": 0}

# The seven versioned SKILL_VERSION scenarios, in versioned source order,
# mapped to the control outcome each one must produce on the DEV candidate.
NATIVE_CONTROL_SCENARIOS: Dict[str, str] = {
    "nominal": ESTABLISHED,
    "higher_precedence_shadow": SELECTION_NOT_PINNED,
    "same_tier_different": NO_UNIQUE_SELECTION,
    "same_root_identical": ESTABLISHED,
    "post_selection_change": SELECTION_NOT_PINNED,
    "rollback_exact_bytes": ESTABLISHED,
    "different_roots_same_tier": NO_UNIQUE_SELECTION,
}

_PIN_PATTERN = re.compile(r'SKILL_VERSION ([a-z_]+)[^"\n]*PASS')


class ControlRefusal(Exception):
    """Local DEV refusal: the candidate never bypasses it."""


@dataclass(frozen=True)
class Reference:
    """Input reference binding one selection to one fixture entry."""

    selection: str
    tier: str
    root: str
    relative: str
    sha: str

    @property
    def structural(self) -> Tuple[str, str, str]:
        return (self.tier, self.root, self.relative)


@dataclass(frozen=True)
class Outcome:
    """Result of comparing a selection identity with an expected reference."""

    selection: str
    expected: Reference
    reason: str
    winner: Optional[Reference]
    pin: str

    @property
    def established(self) -> bool:
        return self.reason == ESTABLISHED


@dataclass(frozen=True)
class VersionedContract:
    """Contract anchors read back from the versioned source."""

    source_path: str
    skill_pin: str
    pins: Dict[str, str]
    scenario_labels: Tuple[str, ...]
    selection_tests_present: bool
    blob: Callable[[bytes], str] = field(compare=False, repr=False)


def blob(raw: bytes) -> str:
    """Git blob id, identical to the versioned harness function."""
    return hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()


def fixture_directory(prefix: str = "m06-1227g-control-"):
    """Isolated fixture base; prefers the session-approved scratch if usable."""
    preferred = Path("/tmp/opencode")
    kwargs = {}
    if preferred.is_dir() and os.access(preferred, os.W_OK):
        kwargs["dir"] = str(preferred)
    return tempfile.TemporaryDirectory(prefix=prefix, **kwargs)


def load_versioned_contract(repo_root) -> VersionedContract:
    """Read the selection contract anchors out of the versioned source."""
    path = Path(repo_root) / SOURCE_PATH
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ControlRefusal("VERSIONED_SOURCE_UNAVAILABLE " + str(exc)) from exc
    try:
        tree = ast.parse(text, SOURCE_PATH)
    except SyntaxError as exc:
        raise ControlRefusal("VERSIONED_SOURCE_UNPARSEABLE " + str(exc)) from exc
    skill_pin: Optional[str] = None
    pins: Optional[Dict[str, str]] = None
    blob_node = None
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if isinstance(target, ast.Name) and target.id == "SKILL_PIN":
                skill_pin = ast.literal_eval(node.value)
            elif isinstance(target, ast.Name) and target.id == "PINS":
                pins = ast.literal_eval(node.value)
        elif isinstance(node, ast.FunctionDef) and node.name == "blob" and blob_node is None:
            blob_node = node
    if not isinstance(skill_pin, str) or not isinstance(pins, dict) or blob_node is None:
        raise ControlRefusal("VERSIONED_CONTRACT_INCOMPLETE " + SOURCE_PATH)
    namespace: Dict[str, Any] = {"hashlib": hashlib}
    exec(compile(ast.Module(body=[blob_node], type_ignores=[]), SOURCE_PATH, "exec"), namespace)
    labels = tuple(_PIN_PATTERN.findall(text))
    if not labels:
        raise ControlRefusal("VERSIONED_SCENARIO_LABELS_UNAVAILABLE " + SOURCE_PATH)
    return VersionedContract(
        source_path=SOURCE_PATH,
        skill_pin=skill_pin,
        pins=pins,
        scenario_labels=labels,
        selection_tests_present="def selection_tests(" in text,
        blob=namespace["blob"],
    )


def check_contract(repo_root) -> VersionedContract:
    """Refuse any drift between this candidate and the versioned contract."""
    contract = load_versioned_contract(repo_root)
    if contract.skill_pin != SKILL_PIN:
        raise ControlRefusal("SKILL_PIN_DRIFT")
    if contract.pins.get("agent/skill_utils.py") != SKILL_UTILS_PIN:
        raise ControlRefusal("SKILL_UTILS_PIN_DRIFT")
    if not contract.selection_tests_present:
        raise ControlRefusal("SELECTION_TESTS_MISSING " + SOURCE_PATH)
    if contract.scenario_labels != tuple(NATIVE_CONTROL_SCENARIOS):
        raise ControlRefusal("SCENARIO_LABEL_DRIFT " + repr(contract.scenario_labels))
    for sample in (b"", b"jarvis-fixture\n", b"0" * 65):
        if contract.blob(sample) != blob(sample):
            raise ControlRefusal("BLOB_CONTRACT_DRIFT")
    return contract


def pinned_skill_fixture(repo_root) -> bytes:
    """The native control input: pinned skill bytes at their versioned path."""
    path = Path(repo_root) / PINNED_SKILL_FIXTURE
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise ControlRefusal("PINNED_SKILL_FIXTURE_UNAVAILABLE " + str(exc)) from exc
    if blob(raw) != SKILL_PIN:
        raise ControlRefusal("PIN_MISMATCH " + PINNED_SKILL_FIXTURE)
    return raw


def _relative(path, root) -> str:
    try:
        return str(Path(path).relative_to(Path(root)))
    except ValueError:
        raise ControlRefusal("FIXTURE_PATH_OUTSIDE_ROOT " + str(path)) from None


def _reference(selection: str, candidate) -> Reference:
    tier, root, _rank, path = candidate
    path = Path(path)
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise ControlRefusal("SOURCE_UNAVAILABLE " + str(path)) from exc
    return Reference(selection, tier, str(root), _relative(path, root), blob(raw))


def _pin_status(candidate) -> str:
    path = Path(candidate[3])
    if path.is_symlink():
        return "SYMLINK"
    try:
        raw = path.read_bytes()
    except OSError:
        return "SOURCE_UNAVAILABLE"
    return "PIN_MATCH" if blob(raw) == SKILL_PIN else "PIN_MISMATCH"


def pick(candidates):
    """Fixture-level ``pick_skill_candidate`` contract (see module limits).

    Returns ``(index, note)``; ``index`` is ``None`` when the selection is
    not uniquely determined or no source is readable.
    """
    candidates = list(candidates)
    if not candidates:
        return None, "empty"
    tiers = {c[0] for c in candidates}
    if not tiers.issubset(TIER_PRECEDENCE):
        return None, "unsupported_tier"
    best = min(TIER_PRECEDENCE.index(t) for t in tiers)
    group = [(i, c) for i, c in enumerate(candidates)
             if TIER_PRECEDENCE.index(c[0]) == best]
    if len({c[1] for _i, c in group}) > 1:
        return None, "different_roots"
    shas = set()
    for _i, candidate in group:
        path = Path(candidate[3])
        if not path.is_file():
            return None, "source_unavailable"
        shas.add(blob(path.read_bytes()))
    if len(shas) > 1:
        return None, "same_tier_different"
    # Provably identical entries of one root: native rank order decides; the
    # fixture rank is arrival order and matches the native outcome index 0.
    index, _candidate = min(group, key=lambda item: item[1][2])
    return index, "unique"


def selected_pin(candidates) -> bool:
    """Native ``selected_pin`` semantics on a fixture candidate list."""
    index, _note = pick(candidates)
    if index is None:
        return False
    path = Path(candidates[index][3])
    return not path.is_symlink() and blob(path.read_bytes()) == SKILL_PIN


def _write_fixture_bytes(path, raw: bytes) -> None:
    Path(path).write_bytes(raw)
    ACTIVITY["fixture_writes"] += 1


class Selection:
    """One native-control fixture selection, built under an isolated base.

    Candidates keep the native tuple shape ``(tier, root, rank, path)``.
    """

    def __init__(self, name, base):
        if not isinstance(name, str) or not name:
            raise ControlRefusal("SELECTION_NAME_REQUIRED")
        self.name = name
        self.base = Path(base).resolve()
        self.base.mkdir(parents=True, exist_ok=True)
        self._registered = []
        self._rank = 0

    def tier_root(self, label):
        if (not isinstance(label, str) or not label or label in (".", "..")
                or "/" in label or "\\" in label):
            raise ControlRefusal("FIXTURE_ROOT_LABEL_INVALID " + str(label))
        path = self.base / label
        path.mkdir(parents=True, exist_ok=True)
        return path

    def add(self, root, relative, raw, tier, *, symlink_to=None):
        """Register one fixture entry as a native-shape candidate."""
        if tier not in TIER_PRECEDENCE:
            raise ControlRefusal("UNSUPPORTED_TIER " + str(tier))
        if not isinstance(relative, str) or not relative:
            raise ControlRefusal("FIXTURE_PATH_REQUIRED")
        rel = Path(relative)
        if rel.is_absolute() or ".." in rel.parts:
            raise ControlRefusal("FIXTURE_PATH_ESCAPE " + relative)
        root = Path(root)
        try:
            root.resolve().relative_to(self.base)
        except ValueError:
            raise ControlRefusal("FIXTURE_ROOT_OUTSIDE_BASE " + str(root)) from None
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if symlink_to is None:
            if raw is None:
                raise ControlRefusal("FIXTURE_BYTES_REQUIRED " + relative)
            _write_fixture_bytes(path, raw)
        else:
            if path.exists() or path.is_symlink():
                raise ControlRefusal("FIXTURE_PATH_OCCUPIED " + relative)
            target = Path(symlink_to)
            try:
                target.resolve().relative_to(self.base)
            except ValueError:
                raise ControlRefusal(
                    "SYMLINK_TARGET_OUTSIDE_BASE " + str(target)) from None
            path.symlink_to(target)
            ACTIVITY["fixture_writes"] += 1
        candidate = (tier, str(root), self._rank, path)
        self._rank += 1
        self._registered.append(candidate)
        return candidate

    def ref(self, candidate) -> Reference:
        """Expected input reference for a candidate of this selection."""
        self._require_registered(candidate)
        return _reference(self.name, candidate)

    def establish(self, candidates, expected) -> Outcome:
        """Compare selection identity with the expected input reference.

        Control is established only when the reference belongs to this
        selection, is present in it, is the selected identity, its winner is
        pinned (non-symlink, blob == SKILL_PIN) and its content matches.
        """
        candidates = tuple(candidates)
        for candidate in candidates:
            self._require_registered(candidate)
        if not isinstance(expected, Reference):
            raise ControlRefusal("REFERENCE_REQUIRED " + type(expected).__name__)
        if expected.selection != self.name:
            return Outcome(self.name, expected, REFERENCE_IN_ANOTHER_SELECTION,
                           None, "NO_WINNER")
        registered = {(c[0], c[1], _relative(c[3], c[1])) for c in self._registered}
        if expected.structural not in registered:
            return Outcome(self.name, expected, REFERENCE_ABSENT, None, "NO_WINNER")
        index, _note = pick(candidates)
        if index is None:
            return Outcome(self.name, expected, NO_UNIQUE_SELECTION, None,
                           "NO_WINNER")
        winner = candidates[index]
        winner_reference = _reference(self.name, winner)
        if winner_reference.structural != expected.structural:
            return Outcome(self.name, expected, SELECTION_MISMATCH,
                           winner_reference, _pin_status(winner))
        path = Path(winner[3])
        if path.is_symlink():
            return Outcome(self.name, expected, SELECTION_NOT_PINNED,
                           winner_reference, "SYMLINK")
        if winner_reference.sha != SKILL_PIN:
            return Outcome(self.name, expected, SELECTION_NOT_PINNED,
                           winner_reference, "PIN_MISMATCH")
        if winner_reference.sha != expected.sha:
            return Outcome(self.name, expected, REFERENCE_CONTENT_MISMATCH,
                           winner_reference, "PIN_MATCH")
        return Outcome(self.name, expected, ESTABLISHED, winner_reference,
                       "PIN_MATCH")

    def _require_registered(self, candidate) -> None:
        if not isinstance(candidate, tuple) or candidate not in self._registered:
            raise ControlRefusal("CANDIDATE_NOT_IN_SELECTION " + self.name)


def run_native_control_scenarios(skill_raw: bytes, base) -> Dict[str, Outcome]:
    """Replay the seven versioned ``selection_tests`` scenarios on DEV fixtures."""
    if blob(skill_raw) != SKILL_PIN:
        raise ControlRefusal("PIN_MISMATCH skill fixture")
    selection = Selection("native-control-fixture", Path(base))
    local_root = selection.tier_root("local")
    project_root = selection.tier_root("project")
    elsewhere_root = selection.tier_root("second-local")
    good = selection.add(local_root, "receipt/SKILL.md", skill_raw, TIER_LOCAL)
    outcomes: Dict[str, Outcome] = {}
    outcomes["nominal"] = selection.establish([good], selection.ref(good))
    shadow = selection.add(project_root, "receipt/SKILL.md",
                           skill_raw + b"\nFixture shadow.\n", TIER_PROJECT)
    outcomes["higher_precedence_shadow"] = selection.establish(
        [good, shadow], selection.ref(shadow))
    other = selection.add(local_root, "alternate/SKILL.md",
                          skill_raw + b"\nFixture alternative.\n", TIER_LOCAL)
    outcomes["same_tier_different"] = selection.establish(
        [good, other], selection.ref(good))
    identical = selection.add(local_root, "deep/receipt/SKILL.md",
                              skill_raw, TIER_LOCAL)
    outcomes["same_root_identical"] = selection.establish(
        [good, identical], selection.ref(good))
    # Actual byte mutation after selection, then rollback to exact bytes.
    good_path = Path(good[3])
    _write_fixture_bytes(good_path, skill_raw + b"\nFixture changed.\n")
    outcomes["post_selection_change"] = selection.establish(
        [good], selection.ref(good))
    _write_fixture_bytes(good_path, skill_raw)
    outcomes["rollback_exact_bytes"] = selection.establish(
        [good], selection.ref(good))
    same_elsewhere = selection.add(elsewhere_root, "receipt/SKILL.md",
                                   skill_raw, TIER_LOCAL)
    outcomes["different_roots_same_tier"] = selection.establish(
        [good, same_elsewhere], selection.ref(good))
    return outcomes


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="M06 DEV candidate: native-control fixture to pinned "
                    "selection reference binding.")
    parser.add_argument("--repo-root", type=Path,
                        default=Path(__file__).resolve().parents[2])
    args = parser.parse_args(argv)
    try:
        check_contract(args.repo_root)
        skill_raw = pinned_skill_fixture(args.repo_root)
        with fixture_directory("m06-1227g-run-") as tmp:
            outcomes = run_native_control_scenarios(skill_raw, Path(tmp))
    except ControlRefusal as exc:
        print("REFUSAL", exc, flush=True)
        return 2
    passed = 0
    for label, expected_reason in NATIVE_CONTROL_SCENARIOS.items():
        reason = outcomes[label].reason
        ok = reason == expected_reason
        passed += int(ok)
        print("CONTROL_FIXTURE_SELECTED_PIN_MAPPING", label, reason,
              "PASS" if ok else "FAIL", flush=True)
    total = len(NATIVE_CONTROL_SCENARIOS)
    print("PASS_NATIVE_CONTROL_FIXTURE_SELECTED_PIN_MAPPING=%d/%d"
          % (passed, total), flush=True)
    print("MODEL_CALLS=%d NETWORK_CALLS=%d FIXTURE_WRITES=%d SKILL_ACTIVATED=FALSE"
          % (ACTIVITY["model_calls"], ACTIVITY["network_calls"],
             ACTIVITY["fixture_writes"]), flush=True)
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
