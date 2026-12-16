#!/usr/bin/env python3
"""TI02 evidence-only quality-disposition and numeric-domain review."""
import hashlib
import importlib.util
import itertools
import math
import platform
import sys
import types
from pathlib import Path

SOURCE_BLOB = "5747a1a26a902e3fed55b94579002261f622943b"
WRAPPER_BLOB = "542f49afd14e51073aa1ef48cb93674d714ad855"
SOURCE_SHA256 = "e09f14e01e63cd687562aa407d64761c75113bd07b79012e1d8cf080df4d29b1"
WRAPPER_SHA256 = "5098b214ec55cdb3c12911a3c5f649ac5cc73008112e3af9e74b2d92febd5ad9"

def pin(path, expected_blob, expected_sha256):
    data = path.read_bytes()
    blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
    digest = hashlib.sha256(data).hexdigest()
    assert (blob, digest) == (expected_blob, expected_sha256)
    print("PIN", path.name, blob, digest)
    return data

def main(root):
    source_path = root / "evidence/oracle/m02/ti02-full-cost-ledger-contract-20261216/challenge.py"
    wrapper_path = root / "evidence/oracle/m02/ti02-full-source-composed-preflight-20261216/integrated_candidate.py"
    source_bytes = pin(source_path, SOURCE_BLOB, SOURCE_SHA256)
    pin(wrapper_path, WRAPPER_BLOB, WRAPPER_SHA256)
    spec = importlib.util.spec_from_file_location("ti02_wrapper", wrapper_path)
    wrapper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(wrapper)
    assert Path(wrapper.source.__file__).resolve() == source_path.resolve()
    print("ENV", sys.version.split()[0], platform.system(), platform.machine())
    original = wrapper.source
    complete = "PASS_LEDGER_COMPLETE_NO_NET_VALUE_CLAIM"
    def pair(b="PASS", c="PASS"):
        return {"baseline": original.make_run("baseline", b),
                "candidate": original.make_run("candidate", c)}
    # All quality labels may coexist with a complete ledger; no quality promotion.
    count = 0
    for b, c in itertools.product(("PASS", "FAIL", "UNKNOWN"), repeat=2):
        actual = wrapper.check_pair_with_composed_preflight(pair(b, c))
        assert actual == complete, (b, c, actual)
        print("QUALITY", b, c, actual)
        count += 1
    print("QUALITY_LABEL_COMBINATIONS", count)
    # Test the numeric domain of the two existing money predicates; no real cost.
    cases = []
    for side, field, sign in itertools.product(
            ("baseline", "candidate"), ("component", "total"), (-1, 1)):
        p = pair()
        if field == "component":
            p[side]["components"]["generation"]["external_cost_eur"] = sign * 10**400
        else:
            p[side]["total"]["external_cost_eur"] = sign * 10**400
        try:
            actual = wrapper.check_pair_with_composed_preflight(p)
        except OverflowError:
            actual = "OverflowError"
        assert actual == "OverflowError", (side, field, sign, actual)
        cases.append((side, field, sign, p))
        print("ORIGINAL_NUMERIC", side, field, sign, actual)
    # Scratch-only reference correction: preserve the prior predicate and catch
    # only a numeric conversion overflow, without introducing a new threshold.
    src = source_bytes.decode("utf-8")
    assert src.count("math.isfinite(") == 2
    corrected = src.replace("math.isfinite(", "_finite_or_unknown(")
    corrected = corrected.replace("def check_run(r):",
        "def _finite_or_unknown(value):\n"
        "    try:\n"
        "        return math.isfinite(value)\n"
        "    except OverflowError:\n"
        "        return False\n\n"
        "def check_run(r):", 1)
    local = types.ModuleType("ti02_scratch_correction")
    exec(compile(corrected, "<scratch-only-ti02>", "exec"), local.__dict__)
    wrapper.source = local
    for side, field, sign, p in cases:
        expected = "UNKNOWN_COMPONENT_COST" if field == "component" else "UNKNOWN_TOTAL_MEASURE"
        actual = wrapper.check_pair_with_composed_preflight(p)
        assert actual == expected, (side, field, sign, actual)
        print("SCRATCH_NUMERIC", side, field, sign, actual)
    # Discriminating controls: ordinary zero, nonzero consistent cost,
    # nonfinite measure, and a failed quality label remain distinct.
    controls = []
    controls.append(("nominal", pair(), complete))
    controls.append(("failed_quality_ledger_only", pair("PASS", "FAIL"), complete))
    p = pair()
    p["candidate"]["components"]["generation"]["external_cost_eur"] = 0.01
    p["candidate"]["total"]["external_cost_eur"] = 0.01
    controls.append(("ordinary_nonzero", p, "BLOCK_NONZERO_EXTERNAL_COST"))
    p = pair()
    p["candidate"]["total"]["external_cost_eur"] = float("nan")
    controls.append(("nonfinite_total", p, "UNKNOWN_TOTAL_MEASURE"))
    for name, p, expected in controls:
        actual = wrapper.check_pair_with_composed_preflight(p)
        assert actual == expected, (name, actual)
        print("SCRATCH_CONTROL", name, actual)
    print("SUMMARY quality=9/9 original_numeric=8/8 scratch_numeric=8/8 scratch_controls=4/4")
    print("C2=STOP_NON_EXECUTED; MODEL_RUNTIME=NOT_EXERCISED; REAL_COST=UNKNOWN; ADOPTION=PARK")

if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
