#!/usr/bin/env python3
"""Materialize published Astra evidence in RAM and prove an offline advice projection.

stdin: a JSON object encoding the exact GitHub text files identified by PINS.
No files, network, model, original witness program, or native test runner are opened.
"""
import ast
import base64
import gzip
import hashlib
import io
import itertools
import json
import platform
import sys
from graphlib import TopologicalSorter

PINS = {
    "compressed": "34d8f814ce88ce076e5e2fa48b8c352a402ca8b7",
    "manifest": "c43dea1f1777fef0120a3b38fc5ade75791446f7",
    "strategy": "37b5a6e3e5b631ede7cb9b7160a07f8571165e9e",
    "science": "71a281f1179d338ce9fe873266b0b865b94824fa",
    "runner": "309e28d9fb5e69c884dac9a65b3da8cfd7ef7499",
}
HELPER_BLOB = "b87b73c18389157c0b8dd3d2f1ace903921c953e"
WITNESS_BLOB = "ea1c6cd871329d1522f96bbab65b0ecd126970a5"
CANDIDATE_BLOB = "548e774afe5c9ec9e677b83931237bb3fd31220a"
HELPERS = {"require", "natural", "label", "impact", "frontier"}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def blob(raw):
    return hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()


def encode(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode()


def selected(tree, fnames):
    fs = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in fnames]
    assert len(fs) == len(fnames) and {n.name for n in fs} == fnames
    return fs


def prepare(files):
    assert set(files) == set(PINS)
    raw = {k: v.encode() for k, v in files.items()}
    for k, contents in raw.items():
        assert blob(contents) == PINS[k], k
    sums = {}
    for line in files["manifest"].splitlines():
        digest, filename = line.split()
        assert len(digest) == 64 and filename not in sums
        sums[filename] = digest
    assert sha(raw["compressed"]) == sums["witness.py.gz.b64"]
    encoded = "".join(files["compressed"].split()).encode()
    assert len(encoded) < 8000
    with gzip.GzipFile(fileobj=io.BytesIO(base64.b64decode(encoded, validate=True))) as f:
        witnessed = f.read(128001)
        assert len(witnessed) <= 128000 and not f.read(1)
    assert sha(witnessed) == sums["witness.py"] and blob(witnessed) == WITNESS_BLOB
    print("MATERIALIZED_WITNESS",len(witnessed),blob(witnessed),sha(witnessed))
    literals = {}
    for n in ast.parse(witnessed).body:
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            name = n.targets[0].id
            if name in {"SCIENCE_SOURCE", "HELPERS_SOURCE"}:
                assert name not in literals
                v = ast.literal_eval(n.value)
                assert type(v) is str
                literals[name] = v
    assert set(literals)=={"SCIENCE_SOURCE","HELPERS_SOURCE"}
    original = literals["SCIENCE_SOURCE"]
    assert original.encode() == raw["science"]
    helpers = literals["HELPERS_SOURCE"]
    assert blob(helpers.encode()) == HELPER_BLOB
    helper_nodes = selected(ast.parse(helpers), HELPERS)
    from_full = selected(ast.parse(raw["strategy"]), HELPERS)
    assert {n.name:ast.dump(n) for n in helper_nodes} == {n.name:ast.dump(n) for n in from_full}
    # Reconstitute, but do not load or run, the published runner's exact one-line patch.
    anchor = "    variables = next(iter(models.values())).keys()\n"
    guard = "    require(all(type(m) is dict for m in models.values()))\n"
    assert original.count(anchor) == files["runner"].count(repr(anchor).replace("'","\"")) == 1
    assert repr(guard).replace("'","\"") in files["runner"]
    after = original.replace(anchor, guard+anchor, 1)
    assert blob(after.encode()) == CANDIDATE_BLOB and CANDIDATE_BLOB in files["runner"]
    print("STRAIGHT_RECONSTRUCTION",PINS["science"],HELPER_BLOB,CANDIDATE_BLOB)
    nodes = helper_nodes + selected(ast.parse(after), {"predict","discriminate"})
    ns = {"TopologicalSorter": TopologicalSorter}
    exec(compile(ast.Module(body=nodes,type_ignores=[]),"<pinned-pure-astra-fragments>","exec"),ns)
    return ns["discriminate"]


def fixture():
    models = {
        f"M{i}": {"GateA": ((), (False,)), "GateB": ((), (False,)),
                  "SignalA": (("GateA",), (False, i == 0)),
                  "SignalB": (("GateB",), (False, i < 2))}
        for i in range(4)
    }
    observed = {"SignalA": False, "SignalB": False}
    experiments = {
        "cheap": ({"GateA":True},"SignalA",1),
        "balanced": ({"GateB":True},"SignalB",2),
        "dominated": ({"GateB":True},"SignalB",3),
        "same_signal": ({},"SignalA",0),
    }
    return models, observed, experiments


def recommendation(discriminate, models, observed, plans, budget):
    core = discriminate(models, observed, plans, budget)
    if core["execution_authorized"] is not False:
        raise ValueError("unexpected execution claim")
    partitions = {key: {"false": sorted(group[False]), "true": sorted(group[True])}
                  for key, group in core["partitions"].items()}
    report = {
        "scope": "synthetic_decision_support_only",
        "source_blob": CANDIDATE_BLOB,
        "inputs_sha256": sha(encode([models, observed, plans, budget])),
        "status": core["status"],
        "compatible": sorted(core["compatible"]),
        "frontier": sorted(core["designs"]),
        "partitions": partitions,
        "execution_authorized": False,
    }
    return report, sha(encode(report)), sha(encode(core))


def run(discriminate):
    models, observation, plans = fixture()
    own = []
    for budget, expected in ((0,[]),(1,["cheap"]),(2,["balanced","cheap"]),
                             (3,["balanced","cheap"]),(4,["balanced","cheap"])):
        report, digest, _ = recommendation(discriminate, models, observation, plans, budget)
        assert report["frontier"] == expected
        assert report["status"] == "CONDITIONAL_ONLY"
        assert report["compatible"] == ["M0","M1","M2","M3"]
        assert report["execution_authorized"] is False
        own.append(digest)
        print("BUDGET",budget,"ADVICE",report["frontier"],"EXECUTION_AUTHORIZED",report["execution_authorized"])
    assert len(set(own)) == 5  # report binds input budget even if the advice did not change.
    base, digest, _ = recommendation(discriminate, models, observation, plans, 3)
    assert base["partitions"]["cheap"] == {"false":["M1","M2","M3"],"true":["M0"]}
    assert base["partitions"]["balanced"] == {"false":["M2","M3"],"true":["M0","M1"]}
    assert base["partitions"]["dominated"] == base["partitions"]["balanced"]
    assert "same_signal" not in base["partitions"]  # no discrimination, even at zero cost.
    tested = 0
    raw_digests, recommendations = set(), set()
    for keys in itertools.permutations(models):
        for order in itertools.permutations(plans):
            copy = {k: models[k] for k in keys}
            reordered = {k: plans[k] for k in order}
            report, converted, raw_digest = recommendation(discriminate, copy, observation, reordered, 3)
            assert report == base and converted == digest
            raw_digests.add(raw_digest)
            recommendations.add(converted)
            tested += 1
    assert tested == 576 and len(raw_digests) > 1 and len(recommendations) == 1
    print("INPUT_PERMUTATIONS",tested,"RAW_OUTPUT_HASHES",len(raw_digests),
          "CANONICAL_CONSUMER_HASHES",len(recommendations),digest)
    miss, miss_digest, _ = recommendation(discriminate, models, {"SignalA":True}, plans, 3)
    assert not miss["frontier"] and miss["status"] == "MODEL_MISS"
    assert miss["execution_authorized"] is False and miss_digest != digest
    reduced = {k:v for k,v in models.items() if k != "M3"}
    reduced_report,reduced_sha,_ = recommendation(discriminate, reduced, observation, plans, 3)
    assert reduced_report["compatible"] == ["M0","M1","M2"] and reduced_sha != digest
    altered = {**plans, "cheap": ({"GateA":True},"SignalA",3)}
    changed,new_sha,_ = recommendation(discriminate, models, observation, altered, 3)
    assert changed["frontier"] == ["balanced"] and new_sha != digest
    assert changed["execution_authorized"] is False
    print("MODEL_MISS_AND_MATERIAL_MUTATIONS", 3, "NO_AUTHORITY_CLAIM")
    print("PASS_SCOPE_R08_MATERIALIZED_AND_M02_ADVISORY_PROJECTION_ONLY")


if __name__ == "__main__":
    print("PYTHON",platform.python_version(),platform.system(),platform.machine())
    run(prepare(json.load(sys.stdin)))
