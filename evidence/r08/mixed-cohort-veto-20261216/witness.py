"""Synthetic DEV mixed cohort regression; no real holdout, model or promotion."""
from dataclasses import dataclass, asdict
from fractions import Fraction
from hashlib import sha1, sha256
from itertools import combinations
from math import comb
import json
from pathlib import Path
import sys
import types

ROOT = Path(__file__).parent
PINS = {
    "learning.pyfrag": "b309c414a7574c3353586c3f979a07d4dd4b4063",
    "evidence.pyfrag": "2017400e576fdba875828985c008c2f082e07ab8",
    "strategy.pyfrag": "b87b73c18389157c0b8dd3d2f1ace903921c953e",
}


def load(name):
    data = (ROOT / name).read_bytes()
    actual = sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
    if actual != PINS[name]:
        raise ValueError(f"fragment mismatch {name}: {actual}")
    print(f"PIN {name} {actual}")
    return compile(data, name, "exec")


def main():
    # All conditions fixed before execution: 60 synthetic rows per case,
    # zero unsafe skips, exact 5% one-look lower-tail; no peeking.
    # Source fragments unmodified; only standard-library dependencies injected.
    fragments = {name: load(name) for name in PINS}
    mod = types.ModuleType("r08_mixed_fixture")
    sys.modules[mod.__name__] = mod
    mod.__dict__.update(dataclass=dataclass, asdict=asdict, combinations=combinations,
                        Fraction=Fraction, comb=comb, sha256=sha256, json=json)
    for name in ("strategy.pyfrag", "evidence.pyfrag", "learning.pyfrag"):
        exec(fragments[name], mod.__dict__)

    def row(origin, family, match, baseline, method):
        return mod.Episode(origin, family, mod.CONTRACT,
                           frozenset({"slack"}) if match else frozenset(),
                           baseline, method, False, False, False)

    train = tuple(row(f"train-{i}", "train", i < 2, i >= 2, True) for i in range(4))
    locked = mod.learn(train)
    assert locked["status"] == "HYPOTHESIS_ONLY" and locked["when"] == ("slack",)
    cases = (
        ("denominator_trap", 58, 0, "NOT_ESTABLISHED"),
        ("veto_over_p", 59, 1, "VETO"),
        ("positive_control", 59, 0, "BELOW_5PCT_ON_ASSUMPTIONS"),
    )
    for name, avoided, losses, expected_status in cases:
        held = tuple(row(f"{name}-{i}", f"{name}-family-{i}", i >= avoided,
                         i < avoided or i >= 60-losses, i < 60-losses)
                     for i in range(60))
        out = mod.validate(train, locked, held, independent=True, frozen=True)
        # Independent arithmetic for zero observed skip errors: no call to tail.
        exact = Fraction(19, 20) ** avoided
        naive = Fraction(19, 20) ** len(held)
        assert (out["n"], out["avoided"], out["applied"], out["losses"], out["unsafe_skips"]) == (60, avoided, 60-avoided, losses, 0)
        assert out["conditional_p"] == float(exact)
        assert out["status"] == expected_status and out["promotion"] is False
        if name == "denominator_trap":
            assert exact > Fraction(1,20) >= naive
        elif name == "veto_over_p":
            assert exact <= Fraction(1,20) and out["status"] == "VETO"
        else:
            assert exact <= Fraction(1,20) and out["losses"] == 0
        print(json.dumps({"case": name, "n": out["n"], "applied": out["applied"],
                          "avoided": out["avoided"], "losses": out["losses"],
                          "unsafe_skips": out["unsafe_skips"], "p": out["conditional_p"],
                          "wrong_total_p": float(naive), "status": out["status"],
                          "promotion": out["promotion"]}, sort_keys=True))
    print("RESULT=PASS 3/3 mixed cohort cases; no promotion")


if __name__ == "__main__":
    print("Python", sys.version.split()[0])
    main()
