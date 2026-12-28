#!/usr/bin/env python3
"""Group-integrity report candidate over disposable multi-DB SQLite fixtures.

REUSE: every acceptance predicate comes from the versioned contract
``tools/m06_f24_sqlite_dev.py`` -- ``check_group``, ``state``,
``expected_rows``, ``read_uri``, ``DBS`` and ``RejectedSnapshot`` -- loaded
at runtime and bound to that exact source file. This candidate adds
reporting only; it invents no acceptance rule and no incompatible API.

Delivered behaviour
    - Per-file proof for every database of ``DBS``, in contract order:
      presence (file/symlink/nlink), sidecar absence, integrity verdict,
      then the schema/epoch/business readback with observed vs expected
      values and the divergent components. After a failure the remaining
      checks are recorded as skipped, never as passing.
    - A group aggregate whose ``valid`` is True only when every per-file
      proof passes AND the real ``check_group(root, epoch, integrity)``
      returns True. A single failing database, a discordant epoch, or any
      contract rejection yields ``valid=False`` -- an errored file is never
      assimilated to a valid group.
    - Read-only by construction: the report reads fixtures through the
      contract ``read_uri`` (mode=ro, immutable=1) and plain byte reads; it
      never opens a writable connection and never creates files.

Scope: small disposable SQLite files in caller-provided temp directories.
The seed and negative-stimulus helpers write only those throwaway
fixtures; no production state.db/shared-state.db, no network, no service,
no receipt/log/metadata output, no product qualification claim.

Executable self-demonstration (exit 0 = expected verdict reached):
    python3 owner_1227f_sqlite_fixture_integrity_readback.py --mode valid
    python3 owner_1227f_sqlite_fixture_integrity_readback.py --mode discordant_epoch
"""
from __future__ import annotations

import argparse
import contextlib
import importlib
import json
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

REPORT_CONTRACT = "tools/m06_f24_sqlite_dev.py::check_group(root, epoch, integrity)"
REPO_ROOT = Path(__file__).resolve().parents[2]
TOOLS_DIR = REPO_ROOT / "tools"

CHECK_ORDER = ("presence", "sidecars", "integrity", "state_readback")
SIDECAR_SUFFIXES = ("-wal", "-shm", "-journal")
NEGATIVE_MODES = (
    "missing_db",
    "discordant_epoch",
    "corrupt_db",
    "sidecar",
    "symlink",
    "wrong_expected_epoch",
)

_CONTRACT = None


def load_contract():
    """Bind to the versioned source that owns check_group (REUSE > BUILD)."""
    global _CONTRACT
    if _CONTRACT is None:
        source = TOOLS_DIR / "m06_f24_sqlite_dev.py"
        if not source.is_file():
            raise RuntimeError(f"versioned contract source missing: {source}")
        tools = str(TOOLS_DIR)
        if tools not in sys.path:
            sys.path.append(tools)
        module = importlib.import_module("m06_f24_sqlite_dev")
        bound = Path(getattr(module, "__file__", "") or "").resolve()
        if bound != source.resolve():
            raise RuntimeError(f"contract bound to unexpected module: {bound}")
        _CONTRACT = module
    return _CONTRACT


def fixture_integrity(path):
    """Read-only integrity verdict shaped like the contract's integrity hook.

    PRAGMA integrity_check on a read-only immutable URI; a database that
    cannot even be read (corrupt header, non-database bytes) is reported as
    invalid instead of raised, so one bad file is a proof of failure.
    """
    contract = load_contract()
    try:
        with contextlib.closing(sqlite3.connect(contract.read_uri(path), uri=True)) as conn:
            rows = conn.execute("PRAGMA integrity_check(10)").fetchall()
    except sqlite3.Error as exc:
        return {"valid": False, "message": f"sqlite error: {exc}"}
    ok = rows == [("ok",)]
    return {"valid": ok, "message": "ok" if ok else "; ".join(str(r[0]) for r in rows)}


def _record(entry, name, ok, detail, error=None):
    entry["checks"][name] = {"ok": ok, "detail": detail, "error": error, "skipped": False}
    if not ok and entry["failed_check"] is None:
        entry["failed_check"] = name
        entry["error"] = error


def _skip(entry, name):
    entry["checks"][name] = {"ok": None, "detail": None, "error": None, "skipped": True}


def evaluate_file(root, rel, epoch, integrity=None, contract=None):
    """Run check_group's per-file predicates, keeping each proof separate.

    The same predicate order and error wording as the contract are used, so
    an entry's ``error`` equals what ``check_group`` raises for that file.
    """
    contract = contract or load_contract()
    integrity = fixture_integrity if integrity is None else integrity
    entry = {"path": rel, "ok": False, "failed_check": None, "error": None, "checks": {}}
    path = Path(root) / rel

    # 1. presence: "not is_file or is_symlink or nlink != 1" as in check_group.
    detail = {"is_file": False, "is_symlink": False, "nlink": None}
    try:
        detail["is_file"] = path.is_file()
        detail["is_symlink"] = path.is_symlink()
        detail["nlink"] = path.stat().st_nlink if detail["is_file"] else None
    except OSError as exc:
        detail["stat_error"] = str(exc)
    if detail["is_file"] and not detail["is_symlink"] and detail["nlink"] == 1:
        _record(entry, "presence", True, detail)
    else:
        _record(entry, "presence", False, detail, f"missing or linked {rel}")

    # 2. sidecars: same suffix scan as check_group.
    if entry["failed_check"]:
        _skip(entry, "sidecars")
    else:
        found = [s for s in SIDECAR_SUFFIXES if Path(str(path) + s).exists()]
        if found:
            _record(entry, "sidecars", False, {"found": found}, f"unexpected sidecars {rel}")
        else:
            _record(entry, "sidecars", True, {"found": []})

    # 3. integrity: same "valid is not True" rejection as check_group.
    if entry["failed_check"]:
        _skip(entry, "integrity")
    else:
        try:
            result = integrity(path)
        except (OSError, sqlite3.Error) as exc:
            _record(entry, "integrity", False, {"raised": f"{type(exc).__name__}: {exc}"},
                    f"integrity {rel}: {exc}")
        else:
            detail = {"valid": result.get("valid"), "message": result.get("message")}
            if result.get("valid") is not True:
                _record(entry, "integrity", False, detail,
                        f"integrity {rel}: {result.get('message')}")
            else:
                _record(entry, "integrity", True, detail)

    # 4. state readback: same tuple comparison as check_group, decomposed.
    if entry["failed_check"]:
        _skip(entry, "state_readback")
    else:
        try:
            version, generation, rows = contract.state(path)
            expected = contract.expected_rows(rel, epoch)
        except (OSError, sqlite3.Error) as exc:
            _record(entry, "state_readback", False,
                    {"raised": f"{type(exc).__name__}: {exc}"}, str(exc))
        else:
            mismatch = []
            if version != 1:
                mismatch.append("user_version")
            if generation != [(epoch,)]:
                mismatch.append("epoch")
            if rows != expected:
                mismatch.append("business_rows")
            detail = {
                "observed": {"user_version": version,
                             "epochs": [list(r) for r in generation],
                             "rows": [list(r) for r in rows]},
                "expected": {"user_version": 1, "epochs": [[epoch]],
                             "rows": [list(r) for r in expected]},
                "mismatch": mismatch,
            }
            if mismatch:
                # Exact wording of check_group for this predicate.
                _record(entry, "state_readback", False, detail,
                        f"schema/epoch/business mismatch {rel}: {version} {generation}")
            else:
                _record(entry, "state_readback", True, detail)

    entry["ok"] = entry["failed_check"] is None
    return entry


def contract_verdict(root, epoch, integrity=None, contract=None):
    """Verdict of the real versioned check_group: VALID / REJECTED / ERROR.

    The rejected tuple matches the one the source itself catches in
    publish_checked/capture_checked/recover. Any outcome other than a clean
    True return is a non-valid group.
    """
    contract = contract or load_contract()
    integrity = fixture_integrity if integrity is None else integrity
    try:
        contract.check_group(Path(root), epoch, integrity)
    except (contract.RejectedSnapshot, OSError, sqlite3.Error) as exc:
        return "REJECTED", str(exc)
    except Exception as exc:  # a crashing contract is never a valid group
        return "ERROR", f"{type(exc).__name__}: {exc}"
    return "VALID", None


def build_report(root, epoch, integrity=None):
    """Full report: per-file proofs plus the group aggregate."""
    contract = load_contract()
    integrity = fixture_integrity if integrity is None else integrity
    root = Path(root)
    files = [evaluate_file(root, rel, epoch, integrity, contract) for rel in contract.DBS]
    failed = [entry["path"] for entry in files if not entry["ok"]]
    verdict, verdict_error = contract_verdict(root, epoch, integrity, contract)
    group = {
        "files_total": len(files),
        "files_ok": len(files) - len(failed),
        "files_failed": len(failed),
        "failed_files": failed,
        "contract_verdict": verdict,
        "contract_error": verdict_error,
        "valid": bool(verdict == "VALID" and not failed),
    }
    return {
        "contract": REPORT_CONTRACT,
        "root": str(root),
        "epoch": int(epoch),
        "files": files,
        "group": group,
    }


def seed_disposable_group(home, epoch):
    """Create the three disposable fixtures (journal=delete, no sidecars).

    Writes only under the caller-provided temp home, only the schema,
    user_version and expected_rows oracle of the contract. Never a real or
    shared database.
    """
    contract = load_contract()
    home = Path(home)
    for rel in contract.DBS:
        path = home / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        with contextlib.closing(sqlite3.connect(path)) as conn:
            conn.execute("CREATE TABLE epoch (generation INTEGER NOT NULL)")
            conn.execute("CREATE TABLE item (project TEXT PRIMARY KEY, task TEXT, proof TEXT)")
            conn.execute("INSERT INTO epoch VALUES (?)", (int(epoch),))
            conn.executemany("INSERT INTO item VALUES (?, ?, ?)",
                             contract.expected_rows(rel, int(epoch)))
            conn.execute("PRAGMA user_version=1")
            conn.commit()
    leaked = [str(Path(str(home / rel) + s)) for rel in contract.DBS
              for s in SIDECAR_SUFFIXES if Path(str(home / rel) + s).exists()]
    if leaked:
        raise AssertionError(f"fixture sidecars leaked: {leaked}")
    return home


def apply_negative(mode, home, epoch, contract=None):
    """Apply one rejection stimulus to disposable fixtures only.

    Returns (expected_failed_check, expected_failed_files_in_contract_order)
    for the report built afterwards, or None for the valid mode.
    """
    if mode == "valid":
        return None
    if mode not in NEGATIVE_MODES:
        raise ValueError(f"unknown mode: {mode}")
    contract = contract or load_contract()
    home = Path(home)
    if mode == "missing_db":
        (home / contract.DBS[1]).unlink()
        return "presence", [contract.DBS[1]]
    if mode == "discordant_epoch":
        path = home / contract.DBS[2]
        with contextlib.closing(sqlite3.connect(path)) as conn:
            conn.execute("UPDATE epoch SET generation = ?", (int(epoch) + 1,))
            conn.commit()
        return "state_readback", [contract.DBS[2]]
    if mode == "corrupt_db":
        path = home / contract.DBS[0]
        data = path.read_bytes()
        path.write_bytes(bytes([data[0] ^ 1]) + data[1:])
        return "integrity", [contract.DBS[0]]
    if mode == "sidecar":
        Path(str(home / contract.DBS[0]) + "-wal").write_bytes(b"stray sidecar")
        return "sidecars", [contract.DBS[0]]
    if mode == "symlink":
        db = home / contract.DBS[1]
        outside = home / "outside.db"
        shutil.copyfile(db, outside)
        db.unlink()
        db.symlink_to(outside)
        return "presence", [contract.DBS[1]]
    # wrong_expected_epoch: no mutation; the report is built one epoch off.
    return "state_readback", list(contract.DBS)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mode", choices=("valid",) + NEGATIVE_MODES, default="valid")
    parser.add_argument("--epoch", type=int, default=1)
    args = parser.parse_args(argv)

    contract = load_contract()
    expected_check = expected_files = None
    with tempfile.TemporaryDirectory(prefix="m06-readback-") as tmp:
        home = Path(tmp) / "fixtures"
        home.mkdir()
        seed_disposable_group(home, args.epoch)
        expectation = apply_negative(args.mode, home, args.epoch, contract)
        if expectation is not None:
            expected_check, expected_files = expectation
        check_epoch = args.epoch + 1 if args.mode == "wrong_expected_epoch" else args.epoch
        report = build_report(home, check_epoch)
    print(json.dumps(report, indent=2, sort_keys=True))

    group = report["group"]
    if args.mode == "valid":
        ok = (group["valid"] is True
              and group["files_failed"] == 0
              and group["contract_verdict"] == "VALID"
              and all(entry["ok"] for entry in report["files"]))
        expected = "valid group"
    else:
        failing = [entry for entry in report["files"] if not entry["ok"]]
        ok = (group["valid"] is False
              and group["failed_files"] == expected_files
              and group["contract_verdict"] == "REJECTED"
              and [entry["path"] for entry in failing] == expected_files
              and all(entry["failed_check"] == expected_check for entry in failing))
        expected = f"rejection at {expected_check} on {expected_files}"
    print(f"SELF_DEMO mode={args.mode} expected={expected} "
          f"valid={group['valid']} verdict={group['contract_verdict']}", file=sys.stderr)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
