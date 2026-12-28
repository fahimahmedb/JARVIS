"""Tests for the M05 lease-age/unit candidate formatter (OWNER-20261227-F).

Positive: deterministic age display with an explicit unit from injected
timestamps, executable standalone, byte-compatible with the versioned
``jarvis.dashboard._lease_text`` on their shared branches.

Negative: a missing, invalid or future timestamp stays explicitly
unavailable -- never an invented "recently active" lease -- and formatting
uses no clock, no network and no cockpit access.
"""
from __future__ import annotations

import ast
import contextlib
import importlib
import importlib.util
import io
import re
import subprocess
import sys
import types
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
CANDIDATE_PATH = HERE / "owner_1227f_dashboard_lease_age_unit_display.py"
REPO_ROOT = HERE.parents[1]  # candidate_next/m05 -> candidate_next -> repo root


def _load_candidate():
    spec = importlib.util.spec_from_file_location(
        "owner_1227f_dashboard_lease_age_unit_display", CANDIDATE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_versioned():
    """Return the versioned ``jarvis.dashboard`` helpers, never ``None``.

    First try the normal package import. If that is unavailable (missing
    sibling dependencies, relative imports, sandbox import limits), extract
    the two pure functions under test straight from the versioned source of
    ``jarvis/dashboard.py``: parity is then still asserted against the real
    shipped text instead of being skipped.
    """
    root = str(REPO_ROOT)
    if root not in sys.path:
        sys.path.insert(0, root)
    try:
        module = importlib.import_module("jarvis.dashboard")
        if hasattr(module, "_lease_text") and hasattr(module, "_utc_timestamp"):
            if Path(module.__file__).resolve().is_relative_to(REPO_ROOT):
                return module
    except Exception:
        pass
    source = REPO_ROOT / "jarvis" / "dashboard.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    namespace = {"datetime": datetime, "timezone": timezone}
    extracted = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in ("_utc_timestamp", "_lease_text"):
            exec(compile(ast.Module(body=[node], type_ignores=[]),
                        str(source), "exec"), namespace)
            extracted[node.name] = namespace[node.name]
    if set(extracted) != {"_utc_timestamp", "_lease_text"}:
        raise AssertionError(
            f"versioned helpers missing from {source}: {sorted(extracted)}")
    return types.SimpleNamespace(**extracted)


CAND = _load_candidate()
REAL_MOD = _load_versioned()

# Golden outputs: every displayed value comes from the injected epochs only.
STAMP_1000 = "1970-01-01T00:16:40+00:00"
GOLDEN_EXPIRED = f"{STAMP_1000} · expiré à la lecture · il y a 45 s"
GOLDEN_FUTURE = ("1970-01-01T00:17:40+00:00 · non échu à la lecture · "
                  "ancienneté indisponible (échéance future à la lecture)")
GOLDEN_MIN = "1970-01-01T00:00:00+00:00 · expiré à la lecture · il y a 2 min"
GOLDEN_HOUR = "1970-01-01T00:00:00+00:00 · expiré à la lecture · il y a 2 h"
GOLDEN_DAY = "1970-01-01T00:00:00+00:00 · expiré à la lecture · il y a 1 j"
GOLDEN_FRACTIONAL = ("1970-01-01T00:16:40.500000+00:00 · expiré à la lecture · "
                     "il y a 1 min")
GOLDEN_BOUNDARY = "1970-01-01T00:17:25+00:00 · expiré à la lecture · il y a 0 s"
GOLDEN_UNATTESTED = f"{STAMP_1000} · UNKNOWN (lecture non attestée)"

DURATION_RE = re.compile(r"\d+ (?:s|min|h|j)\b")


def assert_no_fabricated_age(case, text):
    """No observed age may appear where none could be observed."""
    case.assertNotIn("il y a", text)
    case.assertIsNone(DURATION_RE.search(text),
                      f"fabricated duration in: {text!r}")


class LeaseAgeFormatterPositiveTests(unittest.TestCase):
    """Injected timestamps -> deterministic age with an explicit unit."""

    def test_expired_lease_golden_text_with_unit(self):
        text = CAND.lease_age_text({"status": "LEASED", "lease_until": 1000}, 1045)
        self.assertEqual(text, GOLDEN_EXPIRED)
        match = DURATION_RE.search(text)
        self.assertIsNotNone(match)
        self.assertEqual(match.group(0), "45 s")

    def test_duration_units_from_injected_delta(self):
        for seconds, expected in ((0, "0 s"), (45, "45 s"), (59.9, "59 s"),
                                  (60, "1 min"), (125, "2 min"), (3599, "59 min"),
                                  (3600, "1 h"), (7300, "2 h"), (86399, "23 h"),
                                  (86400, "1 j"), (200000, "2 j")):
            with self.subTest(seconds=seconds):
                self.assertEqual(CAND._format_duration(seconds), expected)

    def test_full_text_minute_hour_day_units(self):
        for read_at, golden in ((125, GOLDEN_MIN), (7300, GOLDEN_HOUR),
                                (90061, GOLDEN_DAY)):
            with self.subTest(read_at=read_at):
                text = CAND.lease_age_text(
                    {"status": "LEASED", "lease_until": 0}, read_at)
                self.assertEqual(text, golden)
                self.assertTrue(text.endswith(DURATION_RE.search(text).group(0)))

    def test_fractional_timestamps_deterministic(self):
        text = CAND.lease_age_text({"status": "LEASED", "lease_until": 1000.5},
                                   1060.75)
        self.assertEqual(text, GOLDEN_FRACTIONAL)

    def test_exact_boundary_equal_timestamps(self):
        text = CAND.lease_age_text({"status": "LEASED", "lease_until": 1045}, 1045)
        self.assertEqual(text, GOLDEN_BOUNDARY)

    def test_deterministic_without_wall_clock(self):
        with patch("time.time", side_effect=AssertionError("wall clock forbidden")), \
             patch("time.monotonic", side_effect=AssertionError("wall clock forbidden")):
            first = CAND.lease_age_text({"status": "LEASED", "lease_until": 1000}, 1045)
            second = CAND.lease_age_text({"status": "LEASED", "lease_until": 1000}, 1045)
        self.assertEqual(first, second)
        self.assertEqual(first, GOLDEN_EXPIRED)

    def test_candidate_imports_are_isolated(self):
        tree = ast.parse(CANDIDATE_PATH.read_text(encoding="utf-8"))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        self.assertEqual(imported, {"__future__", "argparse", "datetime", "math", "sys"})
        self.assertFalse(imported & {"time", "socket", "http", "urllib",
                                     "requests", "jarvis"})

    def test_executable_as_standalone_script(self):
        for argv, golden in ((["1000", "1045"], GOLDEN_EXPIRED),
                             (["1060", "1045"], GOLDEN_FUTURE),
                             (["1000", "none"], GOLDEN_UNATTESTED)):
            with self.subTest(argv=argv):
                proc = subprocess.run([sys.executable, str(CANDIDATE_PATH), *argv],
                                      capture_output=True, text=True, timeout=60)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(proc.stdout.strip(), golden)

    def test_main_entry_point_uses_only_injected_arguments(self):
        for argv, golden in ((["1000", "1045"], GOLDEN_EXPIRED),
                             (["1000", "none"], GOLDEN_UNATTESTED),
                             (["none", "1045", "--status", "PENDING"],
                              CAND.AUCUN_BAIL)):
            with self.subTest(argv=argv):
                buffer = io.StringIO()
                with contextlib.redirect_stdout(buffer):
                    code = CAND.main(argv)
                self.assertEqual(code, 0)
                self.assertEqual(buffer.getvalue().strip(), golden)


class LeaseAgeFormatterNegativeTests(unittest.TestCase):
    """Missing/future/invalid dates stay explicitly unavailable."""

    def test_future_lease_golden_explicitly_unavailable(self):
        text = CAND.lease_age_text({"status": "LEASED", "lease_until": 1060}, 1045)
        self.assertEqual(text, GOLDEN_FUTURE)
        self.assertIn(CAND.STATE_NON_ECHU, text)
        self.assertIn(CAND.AGE_FUTURE, text)
        assert_no_fabricated_age(self, text)

    def test_future_lease_never_invents_recent_active_mission(self):
        read_at = 1045
        for offset in (1, 60, 3600, 86400, 10 ** 9):
            for status in ("LEASED", "BLOCK"):
                with self.subTest(offset=offset, status=status):
                    text = CAND.lease_age_text(
                        {"status": status, "lease_until": read_at + offset}, read_at)
                    self.assertIn(CAND.STATE_NON_ECHU, text)
                    self.assertIn(CAND.AGE_FUTURE, text)
                    assert_no_fabricated_age(self, text)

    def test_missing_date_never_yields_an_active_mission(self):
        for task in ({"status": "LEASED"}, {"status": "LEASED", "lease_until": None},
                     {"status": "PENDING"}, {}):
            with self.subTest(task=task):
                text = CAND.lease_age_text(task, 1045)
                expected = (CAND.AUCUN_BAIL
                            if task.get("status") != "LEASED"
                            else CAND.UNKNOWN_ECHEANCE)
                self.assertEqual(text, expected)
                assert_no_fabricated_age(self, text)

    def test_invalid_deadline_values_explicitly_unavailable(self):
        for bad in ("1000", -1, -0.001, float("nan"), float("inf"), 1e30,
                    True, b"1000"):
            with self.subTest(deadline=bad):
                text = CAND.lease_age_text(
                    {"status": "LEASED", "lease_until": bad}, 1045)
                self.assertEqual(text, CAND.UNKNOWN_ECHEANCE)
                assert_no_fabricated_age(self, text)

    def test_unattested_or_invalid_read_at_explicitly_unavailable(self):
        for bad in (None, "x", -5, float("nan"), float("inf")):
            with self.subTest(read_at=bad):
                text = CAND.lease_age_text(
                    {"status": "LEASED", "lease_until": 1000}, bad)
                self.assertEqual(text, GOLDEN_UNATTESTED)
                assert_no_fabricated_age(self, text)

    def test_format_duration_rejects_invalid_values(self):
        for bad in (-1, -0.5, float("nan"), float("inf"), float("-inf"),
                    "5", None, True):
            with self.subTest(seconds=bad):
                self.assertIsNone(CAND._format_duration(bad))

    def test_no_network_access_during_formatting(self):
        with patch("socket.socket.connect",
                   side_effect=AssertionError("network forbidden")), \
             patch("socket.socket.connect_ex",
                   side_effect=AssertionError("network forbidden")):
            text = CAND.lease_age_text({"status": "LEASED", "lease_until": 1000}, 1045)
        self.assertEqual(text, GOLDEN_EXPIRED)


class VersionedContractCompatibilityTests(unittest.TestCase):
    """The candidate extends _lease_text instead of inventing an API."""

    def test_utc_timestamp_parity_with_versioned_source(self):
        for value in (0, 1000, 1000.5, -1, "x", None, True,
                      float("nan"), float("inf"), 1e30, 10 ** 9 + 1045):
            with self.subTest(value=value):
                self.assertEqual(CAND._utc_timestamp(value),
                                 REAL_MOD._utc_timestamp(value))

    def test_shared_refusal_branches_identical_to_versioned_output(self):
        for task, read_at in (({"status": "PENDING"}, 1045),
                              ({"status": "BLOCK"}, None),
                              ({"status": "LEASED"}, 1045),
                              ({"status": "LEASED", "lease_until": None}, 1045),
                              ({"status": "LEASED", "lease_until": "x"}, 1045),
                              ({"status": "LEASED", "lease_until": -1}, 1045),
                              ({"status": "LEASED", "lease_until": 1000}, None)):
            with self.subTest(task=task, read_at=read_at):
                self.assertEqual(CAND.lease_age_text(task, read_at),
                                 REAL_MOD._lease_text(task, read_at))

    def test_expired_extension_keeps_versioned_prefix(self):
        task = {"status": "LEASED", "lease_until": 1000}
        versioned = REAL_MOD._lease_text(task, 1045)
        self.assertEqual(versioned, f"{STAMP_1000} · expiré à la lecture")
        self.assertEqual(CAND.lease_age_text(task, 1045),
                         f"{versioned} · il y a 45 s")

    def test_future_extension_keeps_versioned_prefix_and_marks_unavailable(self):
        task = {"status": "LEASED", "lease_until": 1060}
        versioned = REAL_MOD._lease_text(task, 1045)
        self.assertEqual(CAND.lease_age_text(task, 1045),
                         f"{versioned} · {CAND.AGE_FUTURE}")


if __name__ == "__main__":
    unittest.main()
