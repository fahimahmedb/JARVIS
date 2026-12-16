#!/usr/bin/env python3
"""V4: materialize the pinned witness archive, verify bytes, then run the committed test."""
import base64
import gzip
import hashlib
import importlib.util
import pathlib
import sys
import tempfile
import types
import unittest

ROOT = pathlib.Path(__file__).resolve().parent

ARCHIVE_GIT_BLOB = "34d8f814ce88ce076e5e2fa48b8c352a402ca8b7"
ARCHIVE_SHA256 = "049c07837803d0a1419c5fc234ee77344799d9f0748610dbc440e83f03fe738b"
WITNESS_SHA256 = "fe8ace013a9e05aefad4bc93a61f6b5de639e176d95e8be5274a64239fe82746"
WITNESS_GIT_BLOB = "ea1c6cd871329d1522f96bbab65b0ecd126970a5"
HELPERS_FRAGMENT_GIT_BLOB = "b87b73c18389157c0b8dd3d2f1ace903921c953e"
SCIENCE_BASELINE_GIT_BLOB = "71a281f1179d338ce9fe873266b0b865b94824fa"
SCIENCE_CANDIDATE_GIT_BLOB = "548e774afe5c9ec9e677b83931237bb3fd31220a"
TEST_SOURCE_GIT_BLOB = "4c02a6fdab963d40f4192c361396cff6ae5bfdaa"
CANDIDATE_PATCH_GIT_BLOB = "220604f277f6cac1cae688257813daa7ed70a891"
COMMITTED_TEST_GIT_BLOB = "998177bdea81b9394afc038e593149516a89c6bc"

def sha256(data):
    return hashlib.sha256(data).hexdigest()

def git_blob_sha(data):
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha1(
        b"blob " + str(len(data)).encode("ascii") + bytes([0]) + data
    ).hexdigest()

def main():
    archive_path = ROOT / "witness.py.gz.b64"
    archive_text = archive_path.read_bytes()
    assert git_blob_sha(archive_text) == ARCHIVE_GIT_BLOB
    assert sha256(archive_text) == ARCHIVE_SHA256

    compressed = base64.b64decode(archive_text, validate=True)
    witness_bytes = gzip.decompress(compressed)
    assert sha256(witness_bytes) == WITNESS_SHA256
    assert git_blob_sha(witness_bytes) == WITNESS_GIT_BLOB
    assert not (ROOT / "witness.py").exists(), "runner must not rely on a pre-materialized witness.py"

    with tempfile.TemporaryDirectory(prefix="r08-v4-witness-") as temp_dir:
        witness_path = pathlib.Path(temp_dir) / "witness.py"
        witness_path.write_bytes(witness_bytes)

        spec = importlib.util.spec_from_file_location("r08_guard_witness", witness_path)
        assert spec is not None and spec.loader is not None
        witness = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = witness
        spec.loader.exec_module(witness)

        assert git_blob_sha(witness.SCIENCE_SOURCE) == SCIENCE_BASELINE_GIT_BLOB
        assert git_blob_sha(witness.HELPERS_SOURCE) == HELPERS_FRAGMENT_GIT_BLOB
        embedded_test_source_blob = git_blob_sha(witness.TEST_SOURCE)

        expected_pins = {
            "research/astra-intelligence/phase2/astra2/science.py@44661d5efa3892cd41492a4eeab87c9da9242ea4":
                SCIENCE_BASELINE_GIT_BLOB,
            "research/astra-intelligence/phase2/tests/test_science.py@44661d5efa3892cd41492a4eeab87c9da9242ea4":
                TEST_SOURCE_GIT_BLOB,
            "research/astra-intelligence/phase2/astra2/strategy.py@44661d5efa3892cd41492a4eeab87c9da9242ea4":
                "37b5a6e3e5b631ede7cb9b7160a07f8571165e9e",
        }
        assert witness.SOURCE_PINS == expected_pins

        anchor = "    variables = next(iter(models.values())).keys()\n"
        assert witness.SCIENCE_SOURCE.count(anchor) == 1
        candidate = witness.SCIENCE_SOURCE.replace(
            anchor,
            "    require(all(type(m) is dict for m in models.values()))\n" + anchor,
            1,
        )
        assert git_blob_sha(candidate) == SCIENCE_CANDIDATE_GIT_BLOB

        # Verify the original source test and the exact candidate patch as
        # separate immutable inputs; neither is modified or executed here.
        source_test_bytes = (ROOT / "source-test-science.py").read_bytes()
        assert git_blob_sha(source_test_bytes) == TEST_SOURCE_GIT_BLOB
        patch_bytes = (ROOT / "candidate.patch").read_bytes()
        assert git_blob_sha(patch_bytes) == CANDIDATE_PATCH_GIT_BLOB

        # load_astra installs the pinned helper fragment and candidate source
        # under astra2.strategy / astra2.science; no repository source is changed.
        witness.load_astra(candidate)

        test_path = ROOT / "test_science_input_shape.py"
        test_bytes = test_path.read_bytes()
        assert git_blob_sha(test_bytes) == COMMITTED_TEST_GIT_BLOB

        test_spec = importlib.util.spec_from_file_location(
            "test_science_input_shape", test_path
        )
        assert test_spec is not None and test_spec.loader is not None
        test_module = importlib.util.module_from_spec(test_spec)
        sys.modules[test_spec.name] = test_module
        test_spec.loader.exec_module(test_module)

        print("PYTHON", sys.version.split()[0])
        print("ARCHIVE_GIT_BLOB", git_blob_sha(archive_text))
        print("ARCHIVE_SHA256", sha256(archive_text))
        print("WITNESS_MATERIALIZATION=PASS")
        print("WITNESS_GIT_BLOB", git_blob_sha(witness_bytes))
        print("WITNESS_SHA256", sha256(witness_bytes))
        print("HELPERS_SOURCE_GIT_BLOB", git_blob_sha(witness.HELPERS_SOURCE))
        print("SCIENCE_SOURCE_BASELINE_GIT_BLOB", git_blob_sha(witness.SCIENCE_SOURCE))
        print("SCIENCE_SOURCE_CANDIDATE_GIT_BLOB", git_blob_sha(candidate))
        print("EMBEDDED_TEST_SOURCE_FRAGMENT_GIT_BLOB", embedded_test_source_blob)
        print("SOURCE_TEST_FILE_GIT_BLOB", git_blob_sha(source_test_bytes))
        print("CANDIDATE_PATCH_GIT_BLOB", git_blob_sha(patch_bytes))
        print("COMMITTED_TEST_FILE_GIT_BLOB", git_blob_sha(test_bytes))
        print("EMBEDDED_TEST_SOURCE_EXECUTED=False")

        suite = unittest.defaultTestLoader.loadTestsFromModule(test_module)
        result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
        print("SUMMARY tests={} failures={} errors={}".format(
            result.testsRun, len(result.failures), len(result.errors)
        ))
        if not result.wasSuccessful():
            print("PROCESS_EXIT=1")
            raise SystemExit(1)

    assert not (ROOT / "witness.py").exists()
    print("TEMP_WITNESS_CLEANED=True")
    print("RESULT=PASS committed_test_file=5/5")
    print("PROCESS_EXIT=0")

if __name__ == "__main__":
    main()
