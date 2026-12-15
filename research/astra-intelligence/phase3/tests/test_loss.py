from itertools import permutations, product, combinations
import json
from pathlib import Path
import random
import subprocess
import tempfile
import unittest

from opportunity import build, patch, variant, STRATEGY
from pins import verify


def exhaustive(rows, budget, opt):
    """Independent permutation oracle. No subset recurrence or bit ranking."""
    done = {x for x, row in rows.items() if row[-1]}
    ready = sorted(x for x, row in rows.items() if row[3] and row[4] and not row[5])
    values = {}
    for size in range(len(ready)+1):
        for order in permutations(ready, size):
            chosen = done.union(order)
            if set(opt["required"]) - chosen or any(set(pair) <= chosen for pair in opt["exclusions"]):
                continue
            seen = set(done)
            elapsed = total = 0
            for x in order:
                duration, value, deps = rows[x][:3]
                elapsed += duration
                if (elapsed + opt["reserve"] > budget or not set(deps) <= seen
                        or opt["start"] + elapsed > opt["due"].get(x, 10**12)):
                    break
                seen.add(x)
                total += value
            else:
                total += sum(v for group, v in opt["benefits"] if set(group) <= chosen and not set(group) <= done)
                key = frozenset(chosen)
                values[key] = max(values.get(key, -10**20), total)
    if not values:
        return None
    best = max(values.values())
    def marginal(x, present):
        group = [v for selected, v in values.items() if (x in selected) == present]
        return None if not group else best - max(group)
    return dict(value=best, tied_subsets=sum(v == best for v in values.values()),
                force_cost={x:marginal(x, True) for x in rows if x not in done},
                omit_cost={x:marginal(x, False) for x in rows if x not in done})


def instances():
    rng = random.Random(130701)
    for k in range(1200):
        names = list("ABCDEF"[:3+k%4])
        rows = {}
        for i, x in enumerate(names):
            deps = tuple(p for p in names[:i] if rng.random() < 0.18)
            done = not deps and rng.random() < 0.18
            rows[x] = (rng.randint(1,3), rng.randint(-7, 8), deps,
                       done or rng.random() < 0.94, done or rng.random() < 0.94, done)
        pairs = [p for p in combinations(names,2) if not all(rows[x][-1] for x in p)]
        yield rows, rng.randint(2, 10), dict(
            reserve=k%3, due={x:rng.randrange(10) for x in names if rng.random()<0.3},
            benefits=tuple((tuple(rng.sample(names, 2)), rng.randint(-12,12)) for _ in range(k%4)),
            exclusions=tuple(rng.sample(pairs, min(len(pairs), k%2))),
            required=tuple(rng.sample(names, k%3)), start=(k//3)%4)


class Marginal(unittest.TestCase):
    def test_combinations_external_oracle(self):
        tally = dict(feasible=0, infeasible=0, ties=0, forced_impossible=0, omit_impossible=0)
        variants = [variant(a,b).strategy for a,b in product([False, True], repeat=2)]
        for rows, budget, opts in instances():
            ref = exhaustive(rows, budget, opts)
            base = variants[0].portfolio(rows, budget, "v", **opts)
            for v in variants[1:]:
                found = v.portfolio(rows, budget, "v", **opts)
                self.assertEqual(json.dumps(found), json.dumps(base))
            if ref is None:
                self.assertEqual(base["status"], "INFEASIBLE")
                tally["infeasible"] += 1
            else:
                self.assertEqual({k:base[k] for k in ref}, ref)
                tally["feasible"] += 1
                tally["ties"] += ref["tied_subsets"] > 1
                for field, key in [("force_cost","forced_impossible"), ("omit_cost","omit_impossible")]:
                    tally[key] += sum(x is None for x in ref[field].values())
        print("seed=130701", json.dumps(tally))

    def test_deceptive_negative_prerequisite_versus_joint_loss(self):
        rows = {"A":(1,-5,(),True,True,False), "B":(1,10,("A",),True,True,False),
                "C":(1,4,(),True,True,False)}
        engine = variant(True,True).strategy
        out = engine.portfolio(rows, 2, "v")
        self.assertEqual(out["omit_cost"]["A"], 1)
        out = engine.portfolio(rows, 2, "v", benefits=((("A","B"),-8),))
        self.assertEqual(out["force_cost"]["A"], 5)
        self.assertEqual(out["omit_cost"]["B"], 0)

    def test_deadline_after_interruption(self):
        rows = {"A":(1,8,(),True,True,False), "B":(2,1,(),True,True,False)}
        res = variant(True,True).strategy.residual(
            rows, budget=8, spent=4, held=0, reserve=1, uncertain=(), independent=True,
            version="v", due={"A":4}, start=4)
        self.assertEqual(res["advice"]["plan"], ("B",))
        self.assertIsNone(res["advice"]["force_cost"]["A"])

    def test_patch_removable_in_private_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp)/"research/astra-intelligence/phase2/astra2/strategy.py"
            dst.parent.mkdir(parents=True)
            original, current = build(True,True)
            dst.write_text(original)
            for mode in (["--check"], [], ["--reverse","--check"], ["--reverse"]):
                subprocess.run(["git","apply",*mode,"-"], cwd=tmp, input=patch().encode(), check=True)
                if not mode:
                    self.assertEqual(dst.read_text(), current)
                    compile(dst.read_bytes(), str(dst), "exec")
            verify(dst.read_bytes(), STRATEGY)

    def test_new_reader_holds_late_ready_edges_in_all_variants(self):
        from dataclasses import replace
        from cost_loss import case, board, m03
        graph, ddl = m03()
        for rank, share in product([False, True], repeat=2):
            mod = variant(rank, share).board
            frame = case(mod, "chain")
            stale = replace(frame, cards=tuple(replace(c, state="ready") for c in frame.cards))
            with board(stale, ddl) as (conn, _):
                out = mod.review(conn, graph, stale, expected=mod.fingerprint(stale),
                                 attest=lambda pin:pin, evidence={})
            self.assertEqual(out["status"], "RECONCILE")
            self.assertEqual(out["preserve"], ["dev-0"])
            self.assertEqual(len(out["recheck"]), 13)
