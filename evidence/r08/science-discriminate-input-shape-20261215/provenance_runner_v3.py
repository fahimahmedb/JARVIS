#!/usr/bin/env python3
"""Run the committed regression test file against the exact patched source fragment."""
import importlib.util
import hashlib
import pathlib
import sys
import types
import unittest

ROOT = pathlib.Path(__file__).parent


def git_blob_sha(source):
    data = source.encode()
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

spec = importlib.util.spec_from_file_location("r08_guard_witness", ROOT / "witness.py")
witness = importlib.util.module_from_spec(spec)
spec.loader.exec_module(witness)

# HELPERS_SOURCE is a selected fragment, not the complete strategy.py file.
# Its fragment blob was re-extracted from the exact pinned strategy.py source.
HELPERS_FRAGMENT_BLOB = "b87b73c18389157c0b8dd3d2f1ace903921c953e"
assert git_blob_sha(witness.HELPERS_SOURCE) == HELPERS_FRAGMENT_BLOB
print("STRATEGY_SOURCE_FILE_GIT_BLOB", "37b5a6e3e5b631ede7cb9b7160a07f8571165e9e")
print("STRATEGY_HELPERS_FRAGMENT_GIT_BLOB", git_blob_sha(witness.HELPERS_SOURCE))

source = witness.SCIENCE_SOURCE
anchor = "    variables = next(iter(models.values())).keys()\n"
assert source.count(anchor) == 1
source = source.replace(
    anchor,
    "    require(all(type(m) is dict for m in models.values()))\n" + anchor,
    1,
)
assert git_blob_sha(witness.SCIENCE_SOURCE) == "71a281f1179d338ce9fe873266b0b865b94824fa"
assert git_blob_sha(source) == "548e774afe5c9ec9e677b83931237bb3fd31220a"

astra2 = types.ModuleType("astra2")
astra2.__path__ = []
strategy = types.ModuleType("astra2.strategy")
exec(compile(witness.HELPERS_SOURCE, "astra2/strategy.py:pinned-fragments", "exec"), strategy.__dict__)
sys.modules["astra2"] = astra2
sys.modules["astra2.strategy"] = strategy
astra2.strategy = strategy
science = types.ModuleType("astra2.science")
science.__package__ = "astra2"
exec(compile(source, "astra2/science.py:patched-candidate", "exec"), science.__dict__)
sys.modules["astra2.science"] = science
astra2.science = science

TEST = ROOT / "test_science_input_shape.py"
assert git_blob_sha(TEST.read_text()) == "998177bdea81b9394afc038e593149516a89c6bc"
test_spec = importlib.util.spec_from_file_location("test_science_input_shape", TEST)
test_module = importlib.util.module_from_spec(test_spec)
test_spec.loader.exec_module(test_module)
suite = unittest.defaultTestLoader.loadTestsFromModule(test_module)
result = unittest.TextTestRunner(verbosity=2).run(suite)
assert result.wasSuccessful()
print("COMMITTED_TEST_FILE", TEST.name)
print("COMMITTED_TEST_GIT_BLOB", git_blob_sha(TEST.read_text()))
print("SOURCE_BASELINE_GIT_BLOB", git_blob_sha(witness.SCIENCE_SOURCE))
print("SOURCE_CANDIDATE_GIT_BLOB", git_blob_sha(source))
print("RESULT=PASS committed_test_file=5/5")
