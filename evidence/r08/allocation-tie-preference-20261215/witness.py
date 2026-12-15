#!/usr/bin/env python3
"""Reproduce the Astra III terminal-action tie counterexample from pinned Git blobs."""
from hashlib import sha1
from pathlib import Path
import subprocess
import sys
import types

ROOT = Path(__file__).resolve().parents[3]
ASTRA_REF = "44661d5efa3892cd41492a4eeab87c9da9242ea4"
SOURCES = {
    "prototypes.information": (
        "research/astra-intelligence/prototypes/information.py",
        "1427f314f6e9a252d89c5e34ab61c243d893ce49",
    ),
    "prototypes.feedback": (
        "research/astra-intelligence/prototypes/feedback.py",
        "82e64aafaf7aa9032e69e126cecb8c3743c8e442",
    ),
    "astra2.strategy": (
        "research/astra-intelligence/phase2/astra2/strategy.py",
        "37b5a6e3e5b631ede7cb9b7160a07f8571165e9e",
    ),
    "astra2.reasoning": (
        "research/astra-intelligence/phase2/astra2/reasoning.py",
        "01077c32daca298831cd6ad26a8d795e6fe630c6",
    ),
    "astra3.allocation": (
        "research/astra-intelligence/phase3/astra3/allocation.py",
        "5795b50a376c60c7147ca0478fb3d7b0c7f659f7",
    ),
}


def git_blob_sha(raw):
    return sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()


def exact_source(name):
    path, expected = SOURCES[name]
    raw = subprocess.check_output(
        ["git", "--no-lazy-fetch", "show", f"{ASTRA_REF}:{path}"],
        cwd=ROOT,
    )
    actual = git_blob_sha(raw)
    if actual != expected:
        raise AssertionError((name, expected, actual))
    print(f"PIN_OK {name} {actual}")
    return raw, path


def package(name):
    mod = types.ModuleType(name)
    mod.__path__ = []
    sys.modules[name] = mod
    return mod


def load(name):
    raw, path = exact_source(name)
    mod = types.ModuleType(name)
    mod.__package__ = name.rpartition(".")[0]
    mod.__file__ = path
    sys.modules[name] = mod
    exec(compile(raw.decode("utf-8"), path, "exec"), mod.__dict__)
    return mod, raw


package("prototypes")
package("astra2")
package("astra3")
information, _ = load("prototypes.information")
feedback, _ = load("prototypes.feedback")
strategy, _ = load("astra2.strategy")
reasoning, _ = load("astra2.reasoning")
allocation, allocation_raw = load("astra3.allocation")


def independent_oracle(mapping):
    """Independent finite-scenario maximin/minimax-regret reference."""
    names = tuple(mapping)
    vectors = tuple(mapping[name] for name in names)
    frontier = []
    for i, name in enumerate(names):
        dominated = any(
            other != vectors[i]
            and all(a >= b for a, b in zip(other, vectors[i]))
            for other in vectors
        )
        if not dominated:
            frontier.append(name)
    floors = {name: min(mapping[name]) for name in frontier}
    best_floor = max(floors.values())
    maximin = sorted(name for name in frontier if floors[name] == best_floor)
    ideal = tuple(max(vector[j] for vector in vectors) for j in range(len(vectors[0])))
    regrets = {
        name: max(ideal[j] - mapping[name][j] for j in range(len(ideal)))
        for name in frontier
    }
    best_regret = min(regrets.values())
    minimax_regret = sorted(name for name in frontier if regrets[name] == best_regret)
    common = sorted(set(maximin) & set(minimax_regret))
    return dict(frontier=sorted(frontier), maximin=maximin,
                minimax_regret=minimax_regret, regrets=regrets, common=common)


WORLDS = ("w1", "w2", "w3")
ZERO = (0, 0, 0, 0, 0)
LEFT = (10, 2, 20, 20, 2)
RISKIER = (1, 10, 7)
BALANCED = (1, 8, 10)


def run(mod, mapping, running=True):
    options = {
        name: mod.Option(dict(zip(WORLDS, vector)), ZERO)
        for name, vector in mapping.items()
    }
    return mod.allocate(
        WORLDS, options, {}, left=LEFT, reserve=ZERO, seen=frozenset(),
        depth=2, objective="maximin", confirmed=True, current=True,
        running=running,
    )


original_mapping = {"A": RISKIER, "B": BALANCED}
renamed_mapping = {"Z": RISKIER, "A": BALANCED}
oracle = independent_oracle(original_mapping)
original = run(allocation, original_mapping)
renamed = run(allocation, renamed_mapping)

assert oracle["maximin"] == ["A", "B"]
assert oracle["minimax_regret"] == ["B"]
assert oracle["common"] == ["B"]
assert oracle["regrets"] == {"A": 3, "B": 2}
assert original["status"] == "DEV_ADVICE"
assert original["choice"] == "A"
assert original["execution_authorized"] is False
assert original_mapping[original["choice"]] == RISKIER
assert renamed["status"] == "DEV_ADVICE"
assert renamed["choice"] == "A"
assert renamed["execution_authorized"] is False
assert renamed_mapping[renamed["choice"]] == BALANCED
assert original_mapping[original["choice"]] != renamed_mapping[renamed["choice"]]
print("ORIGINAL", original)
print("INDEPENDENT_ORACLE", oracle)
print("RENAMED_LABELS", renamed)
print("PASS_SCOPE_ALLOCATION_TIE_LABEL_DEPENDENCE")

# Challenge a minimal candidate correction in memory only. Do not write product code.
old = (
    b'        undominated = alternatives(dict(zip(leaders, matrix(leaders,ws))))["maximin"]\n'
    b'        choice = (base["guarantee"], "finish", undominated[0])'
)
new = (
    b'        ranking = alternatives(dict(zip(leaders, matrix(leaders,ws))))\n'
    b'        choice = ((base["guarantee"], "finish", ranking["maximin"][0])\n'
    b'                  if len(ranking["maximin"]) == 1 else\n'
    b'                  (base["guarantee"], "preference",\n'
    b'                   {"maximin": ranking["maximin"], "minimax_regret": ranking["minimax_regret"]}))'
)
if allocation_raw.count(old) != 1:
    raise AssertionError("candidate patch anchor is not unique")
candidate_raw = allocation_raw.replace(old, new, 1)
candidate = types.ModuleType("astra3.allocation_candidate")
candidate.__package__ = "astra3"
sys.modules[candidate.__name__] = candidate
exec(compile(candidate_raw.decode("utf-8"), "allocation_candidate.py", "exec"),
     candidate.__dict__)

fixed_original = run(candidate, original_mapping)
fixed_renamed = run(candidate, renamed_mapping)
ambiguous = run(candidate, {"A": (1, 5, 4), "B": (1, 4, 5)})

# Nested branch: a useful probe reveals two incomparable maximin terminal
# actions in one child and a unique action in the other child.
W4 = ("w1", "w2", "w3", "w4")
nested_probe_data = {"w1": 0, "w2": 0, "w3": 1, "w4": 1}
original_nested_options = {
    "A": allocation.Option(dict(zip(W4, (5, 10, 0, 0))), ZERO),
    "B": allocation.Option(dict(zip(W4, (10, 5, 0, 0))), ZERO),
    "C": allocation.Option(dict(zip(W4, (0, 0, 6, 6))), ZERO),
}
original_nested_probe = {
    "P": allocation.Probe(nested_probe_data, ZERO, 1, "sig-P")
}
original_nested = allocation.allocate(
    W4, original_nested_options, original_nested_probe, left=LEFT, reserve=ZERO,
    seen=frozenset(), depth=2, objective="maximin", confirmed=True,
    current=True, running=True,
)
candidate_nested_options = {
    "A": candidate.Option(dict(zip(W4, (5, 10, 0, 0))), ZERO),
    "B": candidate.Option(dict(zip(W4, (10, 5, 0, 0))), ZERO),
    "C": candidate.Option(dict(zip(W4, (0, 0, 6, 6))), ZERO),
}
candidate_nested_probe = {
    "P": candidate.Probe(nested_probe_data, ZERO, 1, "sig-P")
}
candidate_nested = candidate.allocate(
    W4, candidate_nested_options, candidate_nested_probe, left=LEFT, reserve=ZERO,
    seen=frozenset(), depth=2, objective="maximin", confirmed=True,
    current=True, running=True,
)
assert original_nested["action"] == "probe"
assert original_nested["branches"][0][1] == (5, "finish", "A")
assert candidate_nested["action"] == "probe"
assert candidate_nested["branches"][0][1][1] == "preference"
assert candidate_nested["branches"][0][1][2]["maximin"] == ["A", "B"]
assert candidate_nested["branches"][1][1] == (6, "finish", "C")
assert candidate_nested["execution_authorized"] is False
stopped = run(candidate, {}, running=False)

assert fixed_original["action"] == "preference"
assert fixed_original["choice"] == {"maximin": ["A", "B"], "minimax_regret": ["B"]}
assert fixed_renamed["action"] == "preference"
assert fixed_renamed["choice"] == {"maximin": ["A", "Z"], "minimax_regret": ["A"]}
unique = run(candidate, {"A": (1, 3, 2), "B": (2, 2, 2)})
assert unique["action"] == "finish" and unique["choice"] == "B"
assert ambiguous["action"] == "preference"
assert set(ambiguous["choice"]) == {"maximin", "minimax_regret"}
assert stopped["status"] == "STOP"
assert fixed_original["execution_authorized"] is False
assert fixed_renamed["execution_authorized"] is False
assert unique["execution_authorized"] is False
assert ambiguous["execution_authorized"] is False
print("CANDIDATE_ORIGINAL", fixed_original)
print("CANDIDATE_RENAMED", fixed_renamed)
print("CANDIDATE_UNIQUE", unique)
print("CANDIDATE_AMBIGUOUS", ambiguous)
print("ORIGINAL_NESTED", original_nested)
print("CANDIDATE_NESTED", candidate_nested)
print("STOP_GUARD", stopped)
print("PASS_MAXIMIN_TIE_SURFACED")
print("PASS_NESTED_BRANCH_PREFERENCE_SURFACED")
print("PASS_UNIQUE_MAXIMIN_SELECTED")
print("PASS_AMBIGUITY_SURFACED")
print("PASS_STOP_GUARD_PRESERVED")
print("NO_PRODUCT_PATCH_NO_DISPATCH_NO_EXTERNAL_EFFECT")
print("PROCESS_EXIT=0")
