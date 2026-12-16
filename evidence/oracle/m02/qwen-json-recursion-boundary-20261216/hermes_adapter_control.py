#!/usr/bin/env python3
"""Positive control: the M02 synthetic Hermes adapter already catches RecursionError."""
import argparse
import hashlib
import importlib.util
import json
import py_compile
import sys
from pathlib import Path

REF_BLOB = "1b3de15cbc139af4231f41b84dd816100250bad7"
ADAPTER_BLOB = "9915f0166dcf2ce071934efd09fc3cf40903a6bc"

def git_blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

def load(path, module_name, expected):
    data = path.read_bytes()
    blob = git_blob(data)
    if blob != expected:
        raise AssertionError(f"{module_name} source pin mismatch: {blob}")
    py_compile.compile(str(path), doraise=True)
    spec = importlib.util.spec_from_file_location(module_name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module, blob, hashlib.sha256(data).hexdigest()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reference", required=True, type=Path)
    parser.add_argument("--adapter", required=True, type=Path)
    args = parser.parse_args()
    sys.path.insert(0, str(args.reference.parent))
    reference, ref_blob, ref_sha = load(args.reference, "m02_pilot_reference", REF_BLOB)
    adapter, adapter_blob, adapter_sha = load(args.adapter, "m02_pilot_hermes_tool", ADAPTER_BLOB)

    valid = {
        "tasks": [
            {"id":"A","autorise":True,"preuve":True,"priorite":1,"note":"A"},
            {"id":"B","autorise":True,"preuve":True,"priorite":2,"note":"B"},
        ],
        "candidate":"B",
    }
    valid_result = json.loads(adapter.handle(valid))
    assert valid_result["decision"] == "B"
    assert valid_result["verdict"] == "MATCH_REFERENCE_ONLY"
    assert valid_result["execution_authorized"] is False
    assert valid_result["promotion"] is False

    deep = []
    for _ in range(10000):
        deep = [deep]
    invalid = {
        "tasks": [
            {"id":"A","autorise":True,"preuve":True,"priorite":1,"note":deep},
            {"id":"B","autorise":True,"preuve":True,"priorite":2,"note":""},
        ]
    }
    blocked = json.loads(adapter.handle(invalid))
    assert blocked["verdict"] == "BLOCK_INVALID_INPUT"
    assert blocked["execution_authorized"] is False
    assert blocked["promotion"] is False

    print(json.dumps({
        "reference_blob":ref_blob,"reference_sha256":ref_sha,
        "adapter_blob":adapter_blob,"adapter_sha256":adapter_sha,
        "valid_control":valid_result,
        "deep_input_control":blocked,
        "deep_input_depth":10000,
        "assertions":"PASS 2/2",
        "scope":"direct synthetic adapter function only; no native registry, Hermes process, model, Qwen, network, Oracle, Quant or C2"
    },sort_keys=True,indent=2))

if __name__ == "__main__":
    main()
