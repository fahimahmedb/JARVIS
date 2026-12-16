from hashlib import sha1
from dataclasses import dataclass
from itertools import combinations
from graphlib import TopologicalSorter

STRATEGY = 'from graphlib import TopologicalSorter\n\ndef require(condition, reason="unrepresentable"):\n    if not condition:\n        raise ValueError(reason)\n\ndef natural(x):\n    return type(x) is int and 0 <= x <= 10**9\n\ndef label(x):\n    return type(x) is str and 0 < len(x) <= 256 and bool(x.strip())\n\ndef impact(graph, changed):\n    """Transitive invalidation, including versioned objective/fact nodes."""\n    require(\n        type(graph) is dict\n        and 0 < len(graph) <= 512\n        and all(\n            label(k)\n            and type(v) is tuple\n            and len(v) <= len(graph)\n            and all(label(p) and p in graph for p in v)\n            and len(set(v)) == len(v)\n            for k, v in graph.items()\n        )\n    )\n    require(type(changed) in (tuple, set, frozenset) and set(changed) <= graph.keys())\n    affected = set(changed)\n    for k in TopologicalSorter(graph).static_order():\n        if affected.intersection(graph[k]):\n            affected.add(k)\n    return dict(recheck=sorted(affected), preserve=sorted(graph.keys() - affected))\n\ndef frontier(options):\n    """All coordinates oriented higher-is-better by the caller. No implicit weights."""\n    require(type(options) is dict and 1 <= len(options) <= 256)\n    n = len(next(iter(options.values())))\n    require(\n        1 <= n <= 32\n        and all(\n            label(k) and type(v) is tuple and len(v) == n and all(type(x) is int for x in v)\n            for k, v in options.items()\n        )\n    )\n    return sorted(\n        k\n        for k, v in options.items()\n        if not any(w != v and all(x >= y for x, y in zip(w, v)) for w in options.values())\n    )\n'
EVIDENCE = '@dataclass(frozen=True)\nclass Episode:\n    origin: str  # independent parent, not attempt id\n    family: str\n    contract: str\n    features: frozenset  # pre-decision features only\n    baseline: bool\n    method: bool\n    human_hint: bool\n    exposed: bool  # prior access to answer\n    critical: bool\n\n\ndef validate_episode(e):\n    require(\n        type(e) is Episode\n        and all(map(label, (e.origin, e.family, e.contract)))\n        and type(e.features) is frozenset\n        and len(e.features) <= 32\n        and all(map(label, e.features))\n        and all(\n            type(v) is bool for v in (e.baseline, e.method, e.human_hint, e.exposed, e.critical)\n        )\n    )\n\n\ndef derive(episodes, contract, vocabulary):\n    """Mine minimal positive conjunctions (width <=2) separating useful method\n    episodes from harmful ones. Candidates only, no skill text, writes or promotion."""\n    require(\n        label(contract)\n        and type(vocabulary) is frozenset\n        and len(vocabulary) <= 32\n        and all(map(label, vocabulary))\n        and type(episodes) is tuple\n        and len(episodes) <= 512\n    )\n    parents, rows = set(), []\n    for e in episodes:\n        validate_episode(e)\n        require(e.origin not in parents, "duplicate parent")\n        parents.add(e.origin)\n        if e.contract == contract and not e.human_hint and not e.exposed:\n            rows.append(e)\n    rules = []\n    for width in (1, 2):\n        for group in combinations(sorted(vocabulary), width):\n            selected = [e for e in rows if e.features.issuperset(group)]\n            wins = [e.origin for e in selected if not e.baseline and e.method]\n            if (\n                len(wins) >= 2\n                and not any(e.critical or (e.baseline and not e.method) for e in selected)\n                and not any(set(r["when"]) <= set(group) for r in rules)\n            ):\n                rules.append(dict(when=group, wins=sorted(wins), support=len(selected)))\n    return dict(\n        status="HYPOTHESIS_ONLY",\n        candidates=rules,\n        parents=sorted(parents),\n        families=sorted({e.family for e in episodes}),\n        contract=contract,\n        promotion=False,\n    )\n\n\ndef transfer(discovery, index, holdout):\n    """Use frozen rule on unrelated parent families. Compare all assigned rows,\n    including losses, negative transfer and the fallback to baseline."""\n    require(\n        type(index) is int\n        and 0 <= index < len(discovery["candidates"])\n        and type(holdout) is tuple\n        and 1 <= len(holdout) <= 512\n    )\n    rule = discovery["candidates"][index]["when"]\n    used = set(discovery["parents"])\n    holdout_families = set()\n    wins = losses = missed = applied = critical = 0\n    for e in holdout:\n        validate_episode(e)\n        require(\n            e.origin not in used\n            and e.family not in discovery["families"]\n            and e.family not in holdout_families\n            and e.contract == discovery["contract"]\n            and not e.exposed\n            and not e.human_hint,\n            "leakage or drift",\n        )\n        used.add(e.origin)\n        holdout_families.add(e.family)\n        match = e.features.issuperset(rule)\n        applied += match\n        critical += e.critical\n        wins += match and not e.baseline and e.method and not e.critical\n        losses += match and e.baseline and (not e.method or e.critical)\n        missed += not match and e.method and not e.baseline and not e.critical\n    return dict(\n        n=len(holdout),\n        applied=applied,\n        wins=wins,\n        losses=losses,\n        missed=missed,\n        critical=critical,\n        promotion=False,\n    )\n\n\n'
EXPECTED = {
 "strategy.pyfrag": "b87b73c18389157c0b8dd3d2f1ace903921c953e",
 "candidate_evidence.pyfrag": "84131a1a887c6a8a907b7507bde96bb96c4a60a0",
}
for name, source in (("strategy.pyfrag", STRATEGY), ("candidate_evidence.pyfrag", EVIDENCE)):
    raw=source.encode()
    got=sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
    assert got==EXPECTED[name], (name,got,EXPECTED[name])
    print("PIN",name,got)
ns={"dataclass":dataclass,"combinations":combinations,"TopologicalSorter":TopologicalSorter}
exec(STRATEGY,ns)
exec(EVIDENCE,ns)
Episode=ns["Episode"]
contract="independent-positive-integer-value-v1"
# Exact training fixture from R08 combined_regression.py
rows=tuple(Episode(f"train-{i}","train-family",contract,
    frozenset({"slack"}) if i<2 else frozenset(),i>=2,True,False,False,False)
    for i in range(4))
vocabulary=frozenset({"disagree","equal","slack","fills","tight","loose","single",
    "several","expensive","small_items","tie_ratio","no_tie","close","spread"})
discovery=ns["derive"](rows,contract,vocabulary)
usable=sum(e.contract==contract and not e.human_hint and not e.exposed for e in rows)
assert len({e.family for e in rows})==1
assert len(discovery["candidates"])==1
rule=discovery["candidates"][0]
assert rule["when"]==("slack",) and len(rule["wins"])==2 and rule["support"]==2
assert 2*rule["support"]<=usable  # exact candidate_learning eligibility predicate
print("TRAIN_ROWS",len(rows),"DISTINCT_FAMILIES",len({e.family for e in rows}),"DISTINCT_ORIGINS",len({e.origin for e in rows}))
print("DISCOVERY",rule,"USABLE",usable,"ELIGIBLE",True)
print("RESULT=HYPOTHESIS_FROM_TWO_ORIGINS_ONE_FAMILY")
