import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import owner_1227d_release_manifest_numeric_type as mod
from owner_1227d_release_manifest_numeric_type import (
    MAX_BYTES,
    MAX_MODE,
    validate_declared_numeric,
    validate_entries_numeric,
    validate_entry_numeric,
    validate_observed_numeric,
)


def entry(mode=0o644, size=12):
    return {"mode": mode, "bytes": size, "sha256": "0" * 64}


def observed(mode=0o644, size=12):
    return {"mode": mode, "bytes": size}


class DeclaredNumericTests(unittest.TestCase):
    def test_exact_and_zero_bytes_accepted(self):
        self.assertEqual(validate_declared_numeric(entry()), {"mode": 0o644, "bytes": 12})
        self.assertEqual(
            validate_declared_numeric(entry(mode=0, size=0)),
            {"mode": 0, "bytes": 0},
        )
        self.assertEqual(
            validate_declared_numeric(entry(mode=MAX_MODE, size=MAX_BYTES)),
            {"mode": MAX_MODE, "bytes": MAX_BYTES},
        )

    def test_bool_refused_as_integer(self):
        for bad in (True, False):
            with self.assertRaisesRegex(ValueError, "invalid declared mode"):
                validate_declared_numeric(entry(mode=bad))
            with self.assertRaisesRegex(ValueError, "invalid declared bytes"):
                validate_declared_numeric(entry(size=bad))

    def test_non_integer_and_missing_refused(self):
        for bad in ("644", 1.0, [1]):
            with self.assertRaisesRegex(ValueError, "invalid declared mode"):
                validate_declared_numeric(entry(mode=bad))
            with self.assertRaisesRegex(ValueError, "invalid declared bytes"):
                validate_declared_numeric(entry(size=bad))
        for key in ("mode", "bytes"):
            missing = entry()
            del missing[key]
            with self.assertRaisesRegex(ValueError, "missing declared numeric metadata"):
                validate_declared_numeric(missing)
        with self.assertRaisesRegex(ValueError, "missing declared numeric metadata"):
            validate_declared_numeric({"mode": 0o644, "bytes": None})

    def test_negative_and_out_of_bound_refused(self):
        for bad in (-1, MAX_MODE + 1):
            with self.assertRaisesRegex(ValueError, "invalid declared mode"):
                validate_declared_numeric(entry(mode=bad))
        for bad in (-1, MAX_BYTES + 1):
            with self.assertRaisesRegex(ValueError, "invalid declared bytes"):
                validate_declared_numeric(entry(size=bad))
        with self.assertRaisesRegex(ValueError, "declared entry must be a mapping"):
            validate_declared_numeric(None)


class ObservedNumericTests(unittest.TestCase):
    def test_mapping_and_stat_result(self):
        self.assertEqual(validate_observed_numeric(observed(0o600, 3)), {"mode": 0o600, "bytes": 3})
        with tempfile.TemporaryDirectory(prefix="jarvis-num-") as d:
            p = Path(d) / "empty.bin"
            p.write_bytes(b"")
            os.chmod(p, 0o600)
            st = p.lstat()
            self.assertEqual(
                validate_observed_numeric(st),
                {"mode": 0o600, "bytes": 0},
            )
            self.assertEqual(stat.S_IMODE(st.st_mode), 0o600)

    def test_absent_and_invalid_observed_refused(self):
        with self.assertRaisesRegex(ValueError, "missing observed metadata"):
            validate_observed_numeric(None)
        with self.assertRaisesRegex(ValueError, "missing observed numeric metadata"):
            validate_observed_numeric({"mode": 0o644})
        with self.assertRaisesRegex(ValueError, "invalid observed mode"):
            validate_observed_numeric(observed(mode=-1))
        with self.assertRaisesRegex(ValueError, "invalid observed bytes"):
            validate_observed_numeric(observed(size=True))

    def test_non_regular_stat_refused(self):
        with tempfile.TemporaryDirectory(prefix="jarvis-num-") as d:
            p = Path(d) / "dir"
            p.mkdir()
            with self.assertRaisesRegex(ValueError, "not a regular file"):
                validate_observed_numeric(p.lstat())


class EntryAndSetTests(unittest.TestCase):
    def test_exact_match_passes_with_scope_only_status(self):
        res = validate_entry_numeric(entry(0o644, 12), observed(0o644, 12))
        self.assertEqual(res["status"], "NUMERIC_METADATA_MATCH_SCOPE_ONLY")
        self.assertNotIn("QUALIFIED", res["status"])
        self.assertNotIn("qualify", res["status"].lower().replace("does not qualify", ""))
        self.assertEqual(res["declared"], res["observed"])

    def test_zero_bytes_distinct_from_absence(self):
        ok = validate_entry_numeric(entry(0o644, 0), observed(0o644, 0))
        self.assertEqual(ok["observed"]["bytes"], 0)
        with self.assertRaisesRegex(ValueError, "observed bytes mismatch"):
            validate_entry_numeric(entry(0o644, 0), observed(0o644, 1))
        empty_obs = {"mode": 0o644}
        with self.assertRaisesRegex(ValueError, "missing observed numeric metadata"):
            validate_entry_numeric(entry(0o644, 0), empty_obs)
        with self.assertRaisesRegex(ValueError, "missing declared numeric metadata"):
            validate_entry_numeric({"mode": 0o644, "bytes": 0} | {"bytes": None}, observed(0o644, 0))

    def test_mode_and_size_mismatch_refused(self):
        with self.assertRaisesRegex(ValueError, "observed mode mismatch"):
            validate_entry_numeric(entry(0o644, 12), observed(0o600, 12))
        with self.assertRaisesRegex(ValueError, "observed bytes mismatch"):
            validate_entry_numeric(entry(0o644, 12), observed(0o644, 11))
        with self.assertRaisesRegex(ValueError, "invalid observed bytes"):
            validate_entry_numeric(entry(0o644, 12), observed(0o644, True))
        with self.assertRaisesRegex(ValueError, "invalid declared mode"):
            validate_entry_numeric(entry(mode=True, size=12), observed(0o1, 12))

    def test_entries_cover_exact_file_set(self):
        entries = {"app/a": entry(0o644, 0), "app/b": entry(0o755, 7)}
        obs = {"app/a": observed(0o644, 0), "app/b": observed(0o755, 7)}
        res = validate_entries_numeric(entries, obs)
        self.assertEqual(res["status"], "NUMERIC_METADATA_MATCH_SCOPE_ONLY")
        self.assertEqual(set(res["entries"]), {"app/a", "app/b"})
        with self.assertRaisesRegex(ValueError, "observed file set mismatch"):
            validate_entries_numeric(entries, {"app/a": observed(0o644, 0)})
        with self.assertRaisesRegex(ValueError, "observed file set mismatch"):
            validate_entries_numeric(entries, obs | {"observe.py": observed(0o644, 10)})


if __name__ == "__main__":
    unittest.main()
