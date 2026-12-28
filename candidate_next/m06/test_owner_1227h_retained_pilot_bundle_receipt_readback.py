"""OWNER-1227H retained pilot bundle receipt read-back tests (M06).

Positive and negative cases for
candidate_next/m06/owner_1227h_retained_pilot_bundle_receipt_readback.py
against the versioned tools/m06_f24_retained_pilot.py ``read_bundle``
contract: parity of the independently held receipt SHA256, fingerprints kept
independently of payload content, refusals for a different receipt, an
incomplete file and an extra path, and no key, GPG, recovery, network or
write anywhere in the candidate. Deterministic, local, standard library only.
Synthetic archive bytes are never OpenPGP and are never decrypted.

Run from the repository root with:

    python3 -m unittest discover -s candidate_next/m06 \\
        -p test_owner_1227h_retained_pilot_bundle_receipt_readback.py
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import owner_1227h_retained_pilot_bundle_receipt_readback as cand  # noqa: E402

MODULE_PATH = Path(cand.__file__).resolve()

# Not OpenPGP, not any real archive: content is irrelevant to read-back.
SYNTHETIC_ARCHIVE = (
    b"OWNER-1227H synthetic retained pilot payload; not a gpg message.\n"
    + bytes(range(128))
    + b"\nend-of-synthetic-archive\n"
)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_private(path, raw):
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(raw)
    os.chmod(str(path), 0o600)


def overwrite_private(path, raw):
    fd = os.open(str(path), os.O_WRONLY | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(raw)
    os.chmod(str(path), 0o600)


def make_bundle(base, *, archive=None, snapshot=None, inventory=None,
                declared_archive_sha256=None, receipt_bytes=None,
                prefix="jarvis-f24-pilot-"):
    """Build a private synthetic bundle honouring the versioned invariants."""
    directory = Path(tempfile.mkdtemp(prefix=prefix, dir=str(base)))
    os.chmod(str(directory), 0o700)
    archive = SYNTHETIC_ARCHIVE if archive is None else archive
    write_private(directory / "backup.gpg", archive)
    declared = sha256(archive) if declared_archive_sha256 is None else declared_archive_sha256
    meta = {
        "snapshot": {"label": "OWNER-1227H synthetic retained pilot",
                     "created": "2026-12-27"} if snapshot is None else snapshot,
        "inventory": [{"path": "backup.gpg", "sha256": declared,
                       "bytes": len(archive)}] if inventory is None else inventory,
        "archive_sha256": declared,
    }
    raw = json.dumps(meta, sort_keys=True).encode("utf-8") if receipt_bytes is None else receipt_bytes
    write_private(directory / "receipt.json", raw)
    return directory, sha256(raw), raw


def tree_state(root):
    """Content and mode fingerprint of a bundle tree, for read-only proofs."""
    root = Path(root)
    state = {"__root_mode__": stat.S_IMODE(root.stat().st_mode)}
    for entry in sorted(root.iterdir()):
        info = entry.lstat()
        if stat.S_ISDIR(info.st_mode):
            state[entry.name] = ("dir", stat.S_IMODE(info.st_mode))
        elif stat.S_ISLNK(info.st_mode):
            state[entry.name] = ("link", os.readlink(str(entry)))
        else:
            state[entry.name] = ("file", stat.S_IMODE(info.st_mode),
                                 info.st_size, sha256(entry.read_bytes()))
    return state


class RetainedPilotBundleReadbackTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="m06-readback-")
        self.base = Path(self.temp.name).resolve()
        self.pilot = cand.load_pilot()

    def tearDown(self):
        self.temp.cleanup()

    # ---------------------------------------------------------------- helpers
    def assertRefused(self, report, reason, expected=None):
        """Every refusal keeps the absence of evidence, never a content claim."""
        self.assertEqual(report["status"], "REFUSED")
        self.assertEqual(report["reason"], reason)
        self.assertIsNone(report["evidence"])
        self.assertIsNone(report["observed_receipt_sha256"])
        self.assertIsNone(report["observed_archive_sha256"])
        self.assertIsNone(report["declared_archive_sha256"])
        self.assertIsNone(report["inventory"])
        self.assertIsNone(report["snapshot"])
        self.assertFalse(report["receipt_parity"])
        self.assertFalse(report["archive_parity"])
        self.assertEqual(report["scope"], cand.SCOPE)
        self.assertEqual(report["interface"], "read_bundle")
        self.assertEqual(report["content_use"], cand.CONTENT_USE)
        self.assertEqual(report["pilot_source_sha256"], cand.PILOT_SOURCE_SHA256)
        if expected is not None:
            self.assertEqual(report["expected_receipt_sha256"], expected)

    def assertRefusedReadBundle(self, directory, expected, reason):
        with self.assertRaises(cand.Refused) as ctx:
            cand.read_bundle(directory, expected)
        self.assertEqual(str(ctx.exception), reason)

    # --------------------------------------------------------------- positive
    def test_positive_parity_report_of_expected_receipt(self):
        directory, expected, receipt_bytes = make_bundle(self.base)
        meta = json.loads(receipt_bytes)
        report = cand.parity_readback(directory, expected)
        self.assertEqual(report["status"], cand.VERIFIED)
        self.assertIsNone(report["reason"])
        self.assertEqual(report["scope"], "DEV_CANDIDATE_ONLY")
        self.assertEqual(report["interface"], "read_bundle")
        self.assertEqual(report["pilot_source"], "tools/m06_f24_retained_pilot.py")
        self.assertEqual(report["pilot_source_revision"], cand.PILOT_SOURCE_REVISION)
        self.assertEqual(report["pilot_source_sha256"], cand.PILOT_SOURCE_SHA256)
        self.assertEqual(report["content_use"], cand.CONTENT_USE)
        # Parity: independently held receipt vs bytes read, declared vs observed archive.
        self.assertEqual(report["expected_receipt_sha256"], expected)
        self.assertEqual(report["observed_receipt_sha256"], expected)
        self.assertTrue(report["receipt_parity"])
        self.assertEqual(report["declared_archive_sha256"], sha256(SYNTHETIC_ARCHIVE))
        self.assertEqual(report["observed_archive_sha256"], sha256(SYNTHETIC_ARCHIVE))
        self.assertTrue(report["archive_parity"])
        # Snapshot and inventory preserved verbatim, never reinterpreted.
        self.assertEqual(report["snapshot"], meta["snapshot"])
        self.assertEqual(report["inventory"], meta["inventory"])
        self.assertEqual(report["evidence"]["bundle_paths"], sorted(self.pilot.FILES))
        self.assertEqual(report["evidence"]["archive_bytes"], len(SYNTHETIC_ARCHIVE))
        self.assertEqual(report["evidence"]["receipt_sha256"], expected)
        # Report is fingerprints only; it round-trips without any payload content.
        self.assertEqual(json.loads(json.dumps(report, sort_keys=True)), report)

    def test_read_bundle_reuses_the_versioned_contract(self):
        directory, expected, _ = make_bundle(self.base)
        versioned = self.pilot.read_bundle(directory, expected)
        self.assertEqual(sorted(versioned), sorted(self.pilot.FILES))
        self.assertEqual(cand.read_bundle(directory, expected), versioned)
        with mock.patch.object(self.pilot, "read_bundle",
                                wraps=self.pilot.read_bundle) as spy:
            report = cand.parity_readback(directory, expected)
        spy.assert_called_once_with(directory, expected)
        self.assertEqual(report["status"], cand.VERIFIED)
        self.assertEqual(report["evidence"]["bundle_paths"], sorted(self.pilot.FILES))

    def test_component_pin_matches_versioned_source(self):
        raw = (cand.REPO_ROOT / cand.PILOT_RELATIVE_PATH).read_bytes()
        self.assertEqual(sha256(raw), cand.PILOT_SOURCE_SHA256)
        self.assertEqual(cand.PILOT_SOURCE_REVISION,
                         "631367edd514c0bc2f2c27147369a21398ef07b3")
        self.assertEqual(cand.load_pilot(), self.pilot)

    def test_fingerprints_recorded_independent_of_content(self):
        cases = [
            (b"\x00\x01\x02-not-openpgp-at-all\x00", [], "empty-inventory"),
            (bytes(range(256)), [{"path": "payload.bin", "sha256": "0" * 64}],
             {"runs": 3}),
            (b"#!/not/gpg --batch\n" * 3, [{"a": 1}, "plain-entry", 7], "mixed"),
        ]
        for archive, inventory, snapshot in cases:
            with self.subTest(length=len(archive)):
                directory, expected, _ = make_bundle(
                    self.base, archive=archive, inventory=inventory,
                    snapshot=snapshot)
                report = cand.parity_readback(directory, expected)
                self.assertEqual(report["status"], cand.VERIFIED)
                # Digest of whatever bytes exist: content never parsed or decrypted.
                self.assertEqual(report["observed_archive_sha256"], sha256(archive))
                self.assertEqual(report["evidence"]["archive_bytes"], len(archive))
                self.assertEqual(report["inventory"], inventory)
                self.assertEqual(report["snapshot"], snapshot)
                self.assertEqual(report["content_use"], cand.CONTENT_USE)

    def test_readonly_no_key_no_restore_no_network(self):
        directory, expected, _ = make_bundle(self.base)
        before = tree_state(directory)
        with contextlib.ExitStack() as stack:
            for target in ("create", "recover", "durable_module", "key_from_input"):
                stack.enter_context(mock.patch.object(
                    self.pilot, target, side_effect=AssertionError("forbidden")))
            for target in ("getpass.getpass", "subprocess.Popen", "subprocess.run",
                           "os.system", "socket.socket.connect"):
                stack.enter_context(mock.patch(
                    target, side_effect=AssertionError("forbidden")))
            report = cand.parity_readback(directory, expected)
        self.assertEqual(report["status"], cand.VERIFIED)
        self.assertEqual(tree_state(directory), before)

    def test_candidate_imports_no_key_restore_or_network_machinery(self):
        for name in ("getpass", "subprocess", "socket", "tempfile", "shutil", "os"):
            self.assertNotIn(name, cand.__dict__)
        for name in ("create", "recover", "key_from_input", "durable_module"):
            self.assertFalse(hasattr(cand, name))

    # ---------------------------------------------------------------- negative
    def test_refuse_different_receipt(self):
        directory, expected, _ = make_bundle(self.base)
        other = sha256(b"independently-held-but-different-receipt")
        self.assertNotEqual(other, expected)
        self.assertRefusedReadBundle(directory, other, "INDEPENDENT_RECEIPT_MISMATCH")
        self.assertRefused(cand.parity_readback(directory, other),
                           "INDEPENDENT_RECEIPT_MISMATCH", expected=other)
        # The matching receipt still proves the very same bundle.
        self.assertEqual(cand.parity_readback(directory, expected)["status"],
                         cand.VERIFIED)

    def test_refuse_receipt_sha256_format(self):
        directory, _, _ = make_bundle(self.base)
        for bad in ("", "xyz", "0" * 63, "0" * 65, "A" * 64, sha256(b"x").upper()):
            with self.subTest(receipt=bad):
                self.assertRefusedReadBundle(directory, bad, "RECEIPT_SHA256_REQUIRED")
                self.assertRefused(cand.parity_readback(directory, bad),
                                   "RECEIPT_SHA256_REQUIRED", expected=bad)

    def test_refuse_missing_bundle_file(self):
        for missing in ("receipt.json", "backup.gpg"):
            with self.subTest(missing=missing):
                directory, expected, _ = make_bundle(self.base)
                (directory / missing).unlink()
                self.assertRefusedReadBundle(directory, expected,
                                              "UNEXPECTED_ARCHIVE_CONTENTS")
                self.assertRefused(cand.parity_readback(directory, expected),
                                   "UNEXPECTED_ARCHIVE_CONTENTS", expected=expected)

    def test_refuse_empty_receipt_file(self):
        directory, _, receipt_bytes = make_bundle(self.base)
        os.truncate(str(directory / "receipt.json"), 0)
        empty_expected = sha256(b"")
        self.assertNotEqual(empty_expected, sha256(receipt_bytes))
        self.assertRefusedReadBundle(directory, empty_expected, "UNSAFE_ARCHIVE_FILE")
        self.assertRefused(cand.parity_readback(directory, empty_expected),
                           "UNSAFE_ARCHIVE_FILE", expected=empty_expected)

    def test_refuse_oversized_archive_file(self):
        directory, expected, _ = make_bundle(self.base)
        overwrite_private(directory / "backup.gpg", b"\x00" * (2 * 1024 * 1024 + 1))
        self.assertRefusedReadBundle(directory, expected, "UNSAFE_ARCHIVE_FILE")
        self.assertRefused(cand.parity_readback(directory, expected),
                           "UNSAFE_ARCHIVE_FILE", expected=expected)

    def test_refuse_truncated_receipt_even_with_matching_sha(self):
        directory, _, receipt_bytes = make_bundle(self.base)
        cut = receipt_bytes[: len(receipt_bytes) // 2]
        with self.assertRaises(ValueError):
            json.loads(cut)
        os.truncate(str(directory / "receipt.json"), len(cut))
        truncated_expected = sha256(cut)
        self.assertRefusedReadBundle(directory, truncated_expected, "INVALID_RECEIPT")
        self.assertRefused(cand.parity_readback(directory, truncated_expected),
                           "INVALID_RECEIPT", expected=truncated_expected)

    def test_refuse_archive_not_matching_declared_digest(self):
        # Receipt declaring another archive digest.
        directory, expected, _ = make_bundle(self.base,
                                              declared_archive_sha256="0" * 64)
        self.assertRefusedReadBundle(directory, expected, "ARCHIVE_DIGEST_MISMATCH")
        self.assertRefused(cand.parity_readback(directory, expected),
                           "ARCHIVE_DIGEST_MISMATCH", expected=expected)
        # Truncated archive versus the digest the receipt declares.
        directory, expected, _ = make_bundle(self.base)
        os.truncate(str(directory / "backup.gpg"),
                    max(1, len(SYNTHETIC_ARCHIVE) // 2))
        self.assertRefusedReadBundle(directory, expected, "ARCHIVE_DIGEST_MISMATCH")
        self.assertRefused(cand.parity_readback(directory, expected),
                           "ARCHIVE_DIGEST_MISMATCH", expected=expected)

    def test_refuse_invalid_receipt_shape(self):
        # Missing declared key set, then a non-object receipt.
        raw = json.dumps({"snapshot": "s", "archive_sha256": sha256(SYNTHETIC_ARCHIVE)}).encode()
        directory, expected, _ = make_bundle(self.base, receipt_bytes=raw)
        self.assertRefusedReadBundle(directory, expected, "ARCHIVE_DIGEST_MISMATCH")
        self.assertRefused(cand.parity_readback(directory, expected),
                           "ARCHIVE_DIGEST_MISMATCH", expected=expected)
        directory, expected, _ = make_bundle(self.base, receipt_bytes=b"[1, 2, 3]")
        self.assertRefusedReadBundle(directory, expected, "ARCHIVE_DIGEST_MISMATCH")
        self.assertRefused(cand.parity_readback(directory, expected),
                           "ARCHIVE_DIGEST_MISMATCH", expected=expected)

    def test_refuse_extra_path(self):
        for kind in ("file", "directory"):
            with self.subTest(extra=kind):
                directory, expected, _ = make_bundle(self.base)
                if kind == "file":
                    (directory / "notes.txt").write_bytes(b"extra path\n")
                else:
                    (directory / "extradir").mkdir(mode=0o700)
                self.assertRefusedReadBundle(directory, expected,
                                              "UNEXPECTED_ARCHIVE_CONTENTS")
                self.assertRefused(cand.parity_readback(directory, expected),
                                   "UNEXPECTED_ARCHIVE_CONTENTS", expected=expected)

    def test_refuse_non_private_or_unprefixed_directory(self):
        directory, expected, _ = make_bundle(self.base)
        os.chmod(str(directory), 0o755)
        self.assertRefusedReadBundle(directory, expected,
                                      "NOT_PRIVATE_SYNTHETIC_ARCHIVE_DIRECTORY")
        self.assertRefused(cand.parity_readback(directory, expected),
                           "NOT_PRIVATE_SYNTHETIC_ARCHIVE_DIRECTORY", expected=expected)
        unprefixed, unprefixed_expected, _ = make_bundle(
            self.base, prefix="retained-pilot-")
        self.assertRefused(cand.parity_readback(unprefixed, unprefixed_expected),
                           "NOT_PRIVATE_SYNTHETIC_ARCHIVE_DIRECTORY",
                           expected=unprefixed_expected)

    def test_refuse_noncanonical_directory_path(self):
        directory, expected, _ = make_bundle(self.base)
        link = self.base / "linked-bundle"
        os.symlink(str(directory), str(link))
        self.assertRefusedReadBundle(link, expected, "NONCANONICAL_DIRECTORY")
        self.assertRefused(cand.parity_readback(link, expected),
                           "NONCANONICAL_DIRECTORY", expected=expected)

    def test_symlinked_bundle_entry_is_blocked_without_evidence(self):
        directory, expected, _ = make_bundle(self.base)
        target = self.base / "elsewhere.json"
        write_private(target, b'{"unrelated": true}\n')
        (directory / "receipt.json").unlink()
        os.symlink(str(target), str(directory / "receipt.json"))
        report = cand.parity_readback(directory, expected)
        self.assertEqual(report["status"], "BLOCK")
        self.assertEqual(report["reason"], "OSError")
        self.assertIsNone(report["evidence"])
        self.assertEqual(report["expected_receipt_sha256"], expected)

    def test_pilot_source_drift_or_unavailability_is_refused(self):
        raw = (cand.REPO_ROOT / cand.PILOT_RELATIVE_PATH).read_bytes()
        drift = self.base / "m06_f24_retained_pilot.py"
        drift.write_bytes(raw + b"\n# local drift\n")
        for attempt in range(2):  # a refused load is never cached as trusted
            with self.subTest(attempt=attempt):
                with self.assertRaises(cand.Refused) as ctx:
                    cand.load_pilot(drift)
                self.assertEqual(str(ctx.exception), "PILOT_SOURCE_DRIFT")
        with self.assertRaises(cand.Refused) as ctx:
            cand.load_pilot(self.base / "absent_pilot.py")
        self.assertEqual(str(ctx.exception), "PILOT_SOURCE_UNAVAILABLE")
        link = self.base / "pilot_link.py"
        os.symlink(str(cand.REPO_ROOT / cand.PILOT_RELATIVE_PATH), str(link))
        with self.assertRaises(cand.Refused) as ctx:
            cand.load_pilot(link)
        self.assertEqual(str(ctx.exception), "PILOT_SOURCE_UNAVAILABLE")
        # The pinned default interface still loads.
        self.assertEqual(cand.load_pilot(), self.pilot)

    def test_absence_of_evidence_never_raises_on_bad_input(self):
        directory, expected, _ = make_bundle(self.base)
        plain_file = self.base / "plain-file"
        write_private(plain_file, b"not a directory\n")
        missing = self.base / "jarvis-f24-pilot-absent"
        cases = [
            (directory, "not-a-sha"),
            (missing, expected),
            (missing, "0" * 64),
            (plain_file, expected),
            (directory, None),
        ]
        for bad_directory, bad_receipt in cases:
            with self.subTest(directory=str(bad_directory), receipt=bad_receipt):
                report = cand.parity_readback(bad_directory, bad_receipt)
                self.assertIn(report["status"], ("REFUSED", "BLOCK"))
                self.assertIsNone(report["evidence"])
                self.assertIsNone(report["observed_receipt_sha256"])
                self.assertEqual(report["expected_receipt_sha256"], bad_receipt)
        blocked = cand.parity_readback(missing, "0" * 64)
        self.assertEqual(blocked["status"], "BLOCK")
        self.assertEqual(blocked["reason"], "FileNotFoundError")

    # --------------------------------------------------------------------- CLI
    def test_cli_isolated_verified_and_refused(self):
        directory, expected, _ = make_bundle(self.base)
        good = subprocess.run(
            [sys.executable, "-I", str(MODULE_PATH), "--directory", str(directory),
             "--receipt-sha256", expected],
            capture_output=True, text=True, timeout=60)
        self.assertEqual(good.returncode, 0, good.stderr)
        self.assertEqual(good.stderr, "")
        report = json.loads(good.stdout)
        self.assertEqual(report["status"], cand.VERIFIED)
        self.assertEqual(report["evidence"]["bundle_paths"],
                         sorted(self.pilot.FILES))
        bad = subprocess.run(
            [sys.executable, "-I", str(MODULE_PATH), "--directory", str(directory),
             "--receipt-sha256", "f" * 64],
            capture_output=True, text=True, timeout=60)
        self.assertEqual(bad.returncode, 2, bad.stderr)
        report = json.loads(bad.stdout)
        self.assertEqual(report["status"], "REFUSED")
        self.assertIsNone(report["evidence"])
        self.assertIn("READBACK_REFUSED: INDEPENDENT_RECEIPT_MISMATCH", bad.stderr)

    def test_cli_reports_verified_and_refused_in_process(self):
        directory, expected, _ = make_bundle(self.base)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cand.main(["--directory", str(directory),
                              "--receipt-sha256", expected])
        self.assertEqual(code, 0)
        self.assertEqual(err.getvalue(), "")
        self.assertEqual(json.loads(out.getvalue())["status"], cand.VERIFIED)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cand.main(["--directory", str(directory),
                              "--receipt-sha256", "e" * 64])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out.getvalue())["status"], "REFUSED")
        self.assertIn("READBACK_REFUSED: INDEPENDENT_RECEIPT_MISMATCH", err.getvalue())

    def test_cli_exposes_no_key_input(self):
        directory, expected, _ = make_bundle(self.base)
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                cand.main(["--directory", str(directory),
                           "--receipt-sha256", expected, "--key-stdin"])
        self.assertEqual(ctx.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
