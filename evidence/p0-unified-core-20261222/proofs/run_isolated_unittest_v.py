"""Isolated -I -B unittest -v runner emitting a pure unittest log + separate JSON summary.

Usage:
    python3 -I -B /home/antigravity/jarvis-p01-proofs/run_isolated_unittest_v.py <copy_root> <summary_json>
"""
from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path


def collect_test_modules(suite: unittest.TestSuite, out: set[str]) -> None:
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            collect_test_modules(item, out)
        elif hasattr(item, "__class__"):
            out.add(item.__class__.__module__)


def main() -> int:
    if len(sys.argv) != 3:
        print("Usage: run_isolated_unittest_v.py <copy_root> <summary_json>", file=sys.stderr)
        return 2

    copy_root = os.path.abspath(sys.argv[1])
    summary_path = Path(sys.argv[2])
    original_repo = "/home/antigravity/fahimahmedb/JARVIS"

    if not sys.flags.isolated:
        print("ERROR: must be run with python3 -I", file=sys.stderr)
        return 2

    sys.path.insert(0, copy_root)

    for entry in sys.path:
        if entry:
            resolved = os.path.abspath(entry)
            if resolved == original_repo or resolved.startswith(original_repo + os.sep):
                print(f"ERROR: original repo path found in sys.path: {resolved}", file=sys.stderr)
                return 2

    import jarvis
    import jarvis.core

    jarvis_file = os.path.abspath(jarvis.__file__)
    core_file = os.path.abspath(jarvis.core.__file__)
    if not jarvis_file.startswith(copy_root + os.sep) or not core_file.startswith(copy_root + os.sep):
        print(f"ERROR: unexpected jarvis origin: {jarvis_file}, {core_file}", file=sys.stderr)
        return 2

    tests_dir = Path(copy_root) / "tests"
    disk_files = sorted(p.name for p in tests_dir.glob("test*.py") if p.is_file())

    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=str(tests_dir), pattern="test*.py")

    discovered_mods: set[str] = set()
    collect_test_modules(suite, discovered_mods)
    discovered_files = set()
    for mod in discovered_mods:
        if mod.startswith("tests."):
            discovered_files.add(mod.split(".", 1)[1].split(".", 1)[0] + ".py")
        elif mod == "unittest.loader":
            pass
        else:
            discovered_files.add(mod.split(".", 1)[0] + ".py")

    runner = unittest.TextTestRunner(stream=sys.stdout, verbosity=2)
    result = runner.run(suite)
    sys.stdout.flush()

    bad_origins = {}
    for mod_name, mod in sorted(sys.modules.items()):
        if mod_name.split(".", 1)[0] in {"jarvis", "dev", "tools", "tests"}:
            f = getattr(mod, "__file__", None)
            if f:
                af = os.path.abspath(f)
                if not af.startswith(copy_root + os.sep):
                    bad_origins[mod_name] = af

    skip_reasons: dict[str, int] = {}
    for _, reason in result.skipped:
        skip_reasons[reason] = skip_reasons.get(reason, 0) + 1

    undiscovered_files = sorted(f for f in disk_files if f not in discovered_files)
    expected_failures = len(result.expectedFailures)
    unexpected_successes = len(result.unexpectedSuccesses)
    passed = (
        result.testsRun
        - len(result.failures)
        - len(result.errors)
        - len(result.skipped)
        - expected_failures
        - unexpected_successes
    )
    exit_code = 0 if (result.wasSuccessful() and not bad_origins) else 1

    summary = {
        "copy_root": copy_root,
        "python_version": sys.version,
        "isolated_flag": bool(sys.flags.isolated),
        "dont_write_bytecode": bool(sys.flags.dont_write_bytecode),
        "legacy_core_env": os.environ.get("JARVIS_M03_TEST_LEGACY_CORE"),
        "jarvis_file": jarvis_file,
        "jarvis_core_file": core_file,
        "bad_origins": bad_origins,
        "disk_test_files_count": len(disk_files),
        "discovered_files_count": len(disk_files) - len(undiscovered_files),
        "undiscovered_files": undiscovered_files,
        "tests_run": result.testsRun,
        "passed": passed,
        "failures": len(result.failures),
        "errors": len(result.errors),
        "skipped": len(result.skipped),
        "expected_failures": expected_failures,
        "unexpected_successes": unexpected_successes,
        "failed_ids": [t.id() for t, _ in result.failures],
        "error_ids": [t.id() for t, _ in result.errors],
        "skip_reasons": skip_reasons,
        "exit_code": exit_code,
    }
    summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
