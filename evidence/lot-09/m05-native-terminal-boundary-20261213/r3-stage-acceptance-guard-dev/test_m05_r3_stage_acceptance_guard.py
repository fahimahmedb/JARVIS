"""M05 R3 staging acceptance regression; local fixtures only, no systemd or network."""
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import unittest

BUILDER = Path(__file__).resolve().parents[1] / "m05-native-consultation-build-tmpfs-r3.py"
FUNCTIONS = {"accounting_id", "unique_object", "stage_pass_verified", "acceptance_path", "acceptance_payload", "phase_accepted", "publish_acceptance"}
CONSTANTS = {"STAGE_MARKER_BYTES", "STAGE_BODY_EXPECTED", "STAGE_INGRESS_CAP", "STAGE_RECEIPT_FIELDS"}


def load_guard():
    source = BUILDER.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(BUILDER))
    selected = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in FUNCTIONS:
            selected.append(node)
        elif isinstance(node, ast.Assign):
            names = {x.id for target in node.targets for x in ast.walk(target) if isinstance(x, ast.Name)}
            if names & CONSTANTS:
                selected.append(node)
    namespace = {"os": os, "stat": stat, "json": json, "hashlib": hashlib, "re": re}
    module = ast.Module(body=selected, type_ignores=[])
    exec(compile(module, str(BUILDER), "exec"), namespace)
    if 'stage_source_hash=stage_pass_verified(scratch)' not in source or 'if not stage_source_hash:raise RuntimeError("BLOCK_UNVERIFIED_STAGE_ACCEPTANCE")' not in source:
        raise AssertionError("outer wrapper does not enforce the sealed stage receipt")
    if 'assert (scratch/"STAGE_PASS").is_file()' in source:
        raise AssertionError("vulnerable outer Path.is_file gate remains")
    return namespace


def extract_runner_code(source):
    tree = ast.parse(source, filename=str(BUILDER))
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "write_text" and node.args):
            try:
                candidate = ast.literal_eval(node.args[0])
            except (ValueError, TypeError):
                continue
            if (isinstance(candidate, str)
                    and candidate.startswith("import os,sys,pathlib,subprocess,time,json,hashlib,stat\nroot=pathlib.Path")):
                return candidate
    raise AssertionError("embedded M05 runner source not found")


@unittest.skipUnless(os.geteuid() == 0, "root required to verify ownership boundaries")
class StageAcceptanceGuardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="m05-stage-acceptance-")
        self.addCleanup(self.temp.cleanup)
        self.parent = Path(self.temp.name)
        os.chmod(self.parent, 0o700)
        self.scratch = self.parent / "m05-build-20261214-test"
        self.scratch.mkdir(mode=0o700)
        os.chown(self.scratch, 994, 987)
        self.source_hash = ("a" * 64 + "\n").encode()
        self.stage_log = (
            b"PASS_STAGE_ARCHIVES 56942892 LOCAL_SOURCE 123\n"
            b"PASS_M05_STAGE_CHILD_ONLY\n"
        )
        self.receipt = {
            "unit": "jarvis-m05-stage-ab12.service",
            "invocation": "1" * 32,
            "boot": "2" * 32,
            "sourceHash": "a" * 64,
            "ingress": 57000000,
            "body_expected": 56942892,
            "stage_log_sha256": hashlib.sha256(self.stage_log).hexdigest(),
        }
        self._write(self.scratch / "sourceHash.txt", self.source_hash, 994, 987, 0o600)
        self._write(
            self.scratch / "STAGE_PASS",
            b"PASS_M05_ARM_NATIVE_TOOLCHAIN_PATCHED_SOURCE\n",
            0, 987, 0o440,
        )
        self._write(self.parent / "stage.log", self.stage_log, 0, 0, 0o600)
        self._write(
            self.parent / "stage.accepted.json",
            (json.dumps(self.receipt, sort_keys=True) + "\n").encode(),
            0, 0, 0o600,
        )
        self.functions = load_guard()
        self.verify = self.functions["stage_pass_verified"]

    @staticmethod
    def _write(path, data, uid, gid, mode):
        path.write_bytes(data)
        os.chown(path, uid, gid)
        os.chmod(path, mode)


    def test_child_runner_compiles_and_checks_sealed_marker_and_source_hash(self):
        source = BUILDER.read_text(encoding="utf-8")
        runner = extract_runner_code(source)
        compile(runner, "<m05-stage-runner>", "exec")
        self.assertIn('os.open(root/"STAGE_PASS",os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)', runner)
        self.assertIn('(stage_stat.st_uid,stage_stat.st_gid)==(0,987)', runner)
        self.assertNotIn('assert (root/"STAGE_PASS").read_text()', runner)
        self.assertIn('M05_EXPECTED_SOURCE_HASH', runner)
        self.assertIn('probe!=expected_source_hash', runner)
        self.assertIn('os.open(root/"sourceHash.txt",os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)', runner)
        self.assertIn('(source_stat.st_uid,source_stat.st_gid)==(994,987)', runner)
        self.assertNotIn('saved.read_text()', runner)
        self.assertIn('"M05_EXPECTED_SOURCE_HASH":stage_source_hash', source)
        self.assertIn('publish_acceptance(scratch,phase,rc,reasons,stage_source_hash)', source)
        self.assertIn('expected_source_hash.encode("ascii")', source)

    def test_valid_root_sealed_receipt_and_log_pass(self):
        self.assertEqual(self.verify(self.scratch), "a" * 64)

    def test_user_owned_marker_is_rejected_even_with_expected_bytes(self):
        marker = self.scratch / "STAGE_PASS"
        marker.unlink()
        self._write(marker, b"PASS_M05_ARM_NATIVE_TOOLCHAIN_PATCHED_SOURCE\n", 994, 987, 0o440)
        self.assertTrue(marker.is_file())  # the old outer gate accepted this
        self.assertFalse(self.verify(self.scratch))

    def test_symlink_marker_is_rejected_even_when_target_is_regular(self):
        marker = self.scratch / "STAGE_PASS"
        marker.unlink()
        self._write(self.scratch / "token-copy", b"PASS_M05_ARM_NATIVE_TOOLCHAIN_PATCHED_SOURCE\n", 994, 987, 0o600)
        marker.symlink_to("token-copy")
        self.assertTrue(marker.is_file())  # the old outer gate followed this
        self.assertFalse(self.verify(self.scratch))

    def test_source_hash_must_match_root_receipt(self):
        changed = dict(self.receipt, sourceHash="b" * 64)
        self._write(
            self.parent / "stage.accepted.json",
            (json.dumps(changed, sort_keys=True) + "\n").encode(),
            0, 0, 0o600,
        )
        self.assertFalse(self.verify(self.scratch))

    def test_source_hash_file_tampering_is_rejected(self):
        self._write(self.scratch / "sourceHash.txt", ("b" * 64 + "\n").encode(), 994, 987, 0o600)
        self.assertFalse(self.verify(self.scratch))

    def test_source_hash_symlink_is_rejected(self):
        source_hash = self.scratch / "sourceHash.txt"
        source_hash.unlink()
        self._write(self.scratch / "source-hash-copy", ("a" * 64 + "\n").encode(), 994, 987, 0o600)
        source_hash.symlink_to("source-hash-copy")
        self.assertFalse(self.verify(self.scratch))

    def test_stage_log_must_match_root_receipt_digest(self):
        self._write(self.parent / "stage.log", b"tampered\n", 0, 0, 0o600)
        self.assertFalse(self.verify(self.scratch))

    def test_phase_acceptance_is_bound_to_the_root_sealed_source_hash(self):
        publish = self.functions["publish_acceptance"]
        accepted = publish(self.scratch, "deps", 0, (), "a" * 64)
        self.assertTrue(accepted)
        self.assertTrue(self.functions["phase_accepted"](self.scratch, "deps"))
        self._write(self.scratch / "sourceHash.txt", ("b" * 64 + "\n").encode(), 994, 987, 0o600)
        self.assertFalse(self.functions["phase_accepted"](self.scratch, "deps"))

    def test_wrong_expected_source_hash_cannot_publish_phase_acceptance(self):
        accepted = self.functions["publish_acceptance"](self.scratch, "deps", 0, (), "b" * 64)
        self.assertFalse(accepted)
        self.assertFalse(self.functions["acceptance_path"](self.scratch, "deps").exists())

    def test_missing_root_receipt_is_rejected(self):
        (self.parent / "stage.accepted.json").unlink()
        self.assertFalse(self.verify(self.scratch))

    def test_duplicate_receipt_fields_are_rejected(self):
        self._write(
            self.parent / "stage.accepted.json",
            b'{"unit":"jarvis-m05-stage-ab12.service","unit":"jarvis-m05-stage-ab12.service"}',
            0, 0, 0o600,
        )
        self.assertFalse(self.verify(self.scratch))


if __name__ == "__main__":
    unittest.main()
