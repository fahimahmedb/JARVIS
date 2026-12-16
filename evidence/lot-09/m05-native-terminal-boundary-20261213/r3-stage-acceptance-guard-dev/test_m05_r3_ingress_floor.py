"""M05 R3 ingress-floor regression: exact source functions + synthetic fixtures only."""
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
BUILDER = BASE / "m05-native-consultation-build-tmpfs-r3.py"
STAGE_WRITER = BASE / "m05-stage-native-tmpfs.py"
BODY_EXPECTED = 56_942_892


def load_functions(path, function_names, constant_names, namespace):
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(path))
    selected = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in function_names:
            selected.append(node)
        elif isinstance(node, ast.Assign):
            names = {x.id for target in node.targets for x in ast.walk(target) if isinstance(x, ast.Name)}
            if names & constant_names:
                selected.append(node)
    module = ast.Module(body=selected, type_ignores=[])
    exec(compile(module, str(path), "exec"), namespace)
    return namespace


def load_writer():
    return load_functions(
        STAGE_WRITER,
        {"accounting_id", "unique_object", "counter", "final_ingress"},
        {"RESOURCE_MESSAGE_ID", "INGRESS_CAP", "STAGE_BODY_EXPECTED"},
        {"json": json, "re": re},
    )


def load_builder():
    return load_functions(
        BUILDER,
        {"accounting_id", "unique_object", "stage_pass_verified"},
        {"STAGE_MARKER_BYTES", "STAGE_BODY_EXPECTED", "STAGE_INGRESS_CAP", "STAGE_RECEIPT_FIELDS"},
        {"os": os, "stat": stat, "json": json, "hashlib": hashlib, "re": re},
    )


class StageWriterIngressFloorTests(unittest.TestCase):
    def test_final_accounting_rejects_underreport_and_accepts_exact_body_floor(self):
        guard = load_writer()
        unit = "jarvis-m05-stage-ab12.service"
        invocation = "1" * 32
        boot = "2" * 32

        def record(ingress):
            return json.dumps({
                "MESSAGE_ID": guard["RESOURCE_MESSAGE_ID"],
                "UNIT": unit,
                "INVOCATION_ID": invocation,
                "_BOOT_ID": boot,
                "_PID": "1",
                "_UID": "0",
                "__MONOTONIC_TIMESTAMP": "100",
                "IP_METRIC_INGRESS_BYTES": str(ingress),
            })

        verify = guard["final_ingress"]
        self.assertEqual(verify(record(BODY_EXPECTED), unit, invocation, boot, 100, 0), BODY_EXPECTED)
        with self.assertRaisesRegex(ValueError, "FINAL_INGRESS_BELOW_EXPECTED_BODY"):
            verify(record(BODY_EXPECTED - 1), unit, invocation, boot, 100, 0)


@unittest.skipUnless(os.geteuid() == 0, "root required to verify ownership boundaries")
class StageReceiptIngressFloorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="m05-ingress-floor-")
        self.addCleanup(self.temp.cleanup)
        self.parent = Path(self.temp.name)
        os.chmod(self.parent, 0o700)
        self.scratch = self.parent / "scratch"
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
            "ingress": BODY_EXPECTED,
            "body_expected": BODY_EXPECTED,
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
        self.verify = load_builder()["stage_pass_verified"]

    @staticmethod
    def _write(path, data, uid, gid, mode):
        path.write_bytes(data)
        os.chown(path, uid, gid)
        os.chmod(path, mode)

    def test_builder_rejects_underreported_root_receipt(self):
        changed = dict(self.receipt, ingress=BODY_EXPECTED - 1)
        self._write(
            self.parent / "stage.accepted.json",
            (json.dumps(changed, sort_keys=True) + "\n").encode(),
            0, 0, 0o600,
        )
        self.assertFalse(self.verify(self.scratch))

    def test_builder_accepts_exact_measured_body_floor(self):
        self.assertEqual(self.verify(self.scratch), "a" * 64)


if __name__ == "__main__":
    unittest.main()
