#!/usr/bin/env python3
"""OWNER-1227H retained pilot bundle receipt read-back candidate (M06, BUILD).

Parity report of the receipt SHA256 an operator holds independently of a
retained F24 pilot archive directory, obtained through the versioned
``read_bundle`` contract of ``tools/m06_f24_retained_pilot.py`` (component
pin below, revision 631367edd514c0bc2f2c27147369a21398ef07b3). The report
compares expected versus observed receipt digest and receipt-declared versus
observed archive digest, and preserves the snapshot and inventory verbatim.

Content-blind and read-only: payload bytes are only hashed, never decoded,
decrypted or interpreted beyond SHA256, so fingerprints are recorded whatever
the bytes contain; on refusal the report records the absence of evidence
instead of a claim. No key input, no GPG, no recovery, no network and no
write of any kind. Synthetic fixtures only.

The component pin is re-checked at every load: a drifted interface is
refused (PILOT_SOURCE_DRIFT) rather than executed, so parity always binds to
the exact versioned source this candidate was written against.

Scope DEV_CANDIDATE_ONLY: local verification increment, not product
qualification, no production or shared effect.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

CANDIDATE_PATH = Path(__file__).resolve()
REPO_ROOT = CANDIDATE_PATH.parents[2]
PILOT_RELATIVE_PATH = "tools/m06_f24_retained_pilot.py"
PILOT_SOURCE_SHA256 = "17681db6b42b223ee52c048aa9507b97662eb77a7784eae63dd418386255a148"
PILOT_SOURCE_REVISION = "631367edd514c0bc2f2c27147369a21398ef07b3"
PILOT_MODULE_NAME = "_jarvis_m06_f24_retained_pilot"

SCOPE = "DEV_CANDIDATE_ONLY"
VERIFIED = "RECEIPT_PARITY_VERIFIED_SYNTHETIC_ONLY"
CONTENT_USE = "SHA256_ONLY_NO_DECRYPTION"

_PILOT_CACHE = {}


class Refused(Exception):
    """Same contract name and reason codes as the versioned pilot Refused.

    Raised by the component-pin guard before load, and when a versioned
    ``read_bundle`` refusal propagates: the reason string is preserved
    verbatim, so callers keep one catch point for every refusal code.
    """


def _require(ok, reason):
    if not ok:
        raise Refused(reason)


def load_pilot(pilot_path=None):
    """Load the pinned versioned pilot interface, reusing its real contract.

    The source is hashed before execution; a different or unavailable file is
    refused instead of executed, mirroring the versioned DURABLE_PIN guard.
    """
    path = Path(pilot_path) if pilot_path is not None else (REPO_ROOT / PILOT_RELATIVE_PATH)
    key = str(path)
    if key in _PILOT_CACHE:
        return _PILOT_CACHE[key]
    _require(not path.is_symlink() and path.is_file(), "PILOT_SOURCE_UNAVAILABLE")
    raw = path.read_bytes()
    _require(hashlib.sha256(raw).hexdigest() == PILOT_SOURCE_SHA256, "PILOT_SOURCE_DRIFT")
    spec = importlib.util.spec_from_file_location(PILOT_MODULE_NAME, str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    _PILOT_CACHE[key] = module
    return module


def read_bundle(directory, expected_receipt):
    """The versioned read_bundle: identical semantics, result and refusals."""
    pilot = load_pilot()
    try:
        return pilot.read_bundle(directory, expected_receipt)
    except pilot.Refused as exc:
        raise Refused(str(exc)) from exc


def parity_readback(directory, expected_receipt):
    """Receipt parity report; never raises.

    VERIFIED carries the fingerprints read; every refusal or fault carries
    evidence ``None`` so the absence of proof is preserved independently of
    what the payload bytes contain. Unexpected faults are BLOCK, mirroring
    the versioned CLI, never a claim.
    """
    report = {
        "scope": SCOPE,
        "interface": "read_bundle",
        "pilot_source": PILOT_RELATIVE_PATH,
        "pilot_source_revision": PILOT_SOURCE_REVISION,
        "pilot_source_sha256": PILOT_SOURCE_SHA256,
        "content_use": CONTENT_USE,
        "status": None,
        "reason": None,
        "expected_receipt_sha256": expected_receipt,
        "observed_receipt_sha256": None,
        "receipt_parity": False,
        "declared_archive_sha256": None,
        "observed_archive_sha256": None,
        "archive_parity": False,
        "snapshot": None,
        "inventory": None,
        "evidence": None,
    }
    try:
        data = read_bundle(directory, expected_receipt)
    except Refused as exc:
        report["status"] = "REFUSED"
        report["reason"] = str(exc)
        return report
    except Exception as exc:
        report["status"] = "BLOCK"
        report["reason"] = type(exc).__name__
        return report
    pilot = load_pilot()
    receipt = data["receipt.json"]
    archive = data["backup.gpg"]
    meta = json.loads(receipt)
    observed_receipt = pilot.sha(receipt)
    observed_archive = pilot.sha(archive)
    report.update({
        "status": VERIFIED,
        "reason": None,
        "observed_receipt_sha256": observed_receipt,
        "receipt_parity": observed_receipt == expected_receipt,
        "declared_archive_sha256": meta["archive_sha256"],
        "observed_archive_sha256": observed_archive,
        "archive_parity": meta["archive_sha256"] == observed_archive,
        "snapshot": meta["snapshot"],
        "inventory": meta["inventory"],
        "evidence": {
            "receipt_sha256": observed_receipt,
            "receipt_bytes": len(receipt),
            "archive_sha256": observed_archive,
            "archive_bytes": len(archive),
            "bundle_paths": sorted(data),
        },
    })
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Receipt parity read-back of a retained F24 pilot bundle "
                    "(synthetic, read-only, no key and no recovery).")
    parser.add_argument("--directory", required=True, type=Path,
                        help="Private jarvis-f24-pilot-* archive directory")
    parser.add_argument("--receipt-sha256", required=True,
                        help="Receipt SHA256 held independently by the operator")
    args = parser.parse_args(argv)
    report = parity_readback(args.directory, args.receipt_sha256)
    print(json.dumps(report, sort_keys=True), flush=True)
    if report["status"] == VERIFIED:
        return 0
    if report["status"] == "REFUSED":
        print("READBACK_REFUSED: " + report["reason"], file=sys.stderr, flush=True)
        return 2
    print("READBACK_BLOCK: " + report["reason"], file=sys.stderr, flush=True)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
