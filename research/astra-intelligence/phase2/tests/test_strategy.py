import itertools
import random
import unittest

from astra2.strategy import alternatives, frontier, impact, portfolio, premortem, wait_value


def row(d, v, deps=(), a=True, f=True, done=False):
    return d, v, deps, a, f, done


def permutations_oracle(rows, budget, due, shared, exclusive, mandatory):
    """Independent permutation reference. No state merging."""
    fixed = {x for x, r in rows.items() if all(r[3:])}
    pool = [x for x, r in rows.items() if r[3] and r[4] and not r[5]]
    values = {}
    for length in range(len(pool) + 1):
        for order in itertools.permutations(pool, length):
            present = fixed.copy()
            time = value = 0
            for name in order:
                duration, score, deps = rows[name][:3]
                time += duration
                if time > min(budget, due.get(name, budget)) or not present.issuperset(deps):
                    break
                present.add(name)
                value += score
            else:
                if not present.issuperset(mandatory) or any(
                    set(pair) <= present for pair in exclusive
                ):
                    continue
                value += sum(
                    v for group, v in shared if set(group) <= present and not set(group) <= fixed
                )
                values[frozenset(order)] = value
    return values


def scenarios(n):
    rng = random.Random(21409)
    for _ in range(n):
        names = "ABCDEF"[: rng.randint(3, 6)]
        rows = {}
        for x in names:
            rows[x] = row(
                rng.randint(1, 3),
                rng.randint(-3, 10),
                tuple(y for y in rows if rng.random() < 0.24),
                rng.random() > 0.1,
                rng.random() > 0.1,
                x == "A" and rng.random() < 0.25,
            )
        due = {x: rng.randint(1, 8) for x in names if rng.random() < 0.3}
        yield (
            rows,
            rng.randrange(11),
            due,
            ((("A", "B"), rng.randint(-8, 8)),),
            (("B", "C"),) if rng.random() < 0.4 else (),
            ("C",) if rng.random() < 0.3 else (),
        )


def compare(n):
    for rows, budget, due, shared, exclusive, mandatory in scenarios(n):
        ans = portfolio(
            rows, budget, "v1", due=due, benefits=shared, exclusions=exclusive, required=mandatory
        )
        values = permutations_oracle(rows, budget, due, shared, exclusive, mandatory)
        if not values:
            if ans["status"] != "INFEASIBLE":
                raise AssertionError(ans)
            continue
        best = max(values.values())
        if (
            ans["value"] != best
            or values[frozenset(ans["plan"])] != best
            or ans["tied_subsets"] != list(values.values()).count(best)
        ):
            raise AssertionError((ans, values))
        for x in ans["force_cost"]:
            for include, field in enumerate(("omit_cost", "force_cost")):
                losses = [best - v for s, v in values.items() if (x in s) == include]
                if ans[field][x] != min(losses, default=None):
                    raise AssertionError((ans, x, field))


class Strategy(unittest.TestCase):
    def test_deadlines_require_nonlexical_order(self):
        rows = dict(A=row(2, 4), B=row(1, 2))
        self.assertEqual(portfolio(rows, 3, "v", due={"B": 1})["plan"], ("B", "A"))
        self.assertEqual(portfolio(rows, 3, "v", reserve=1)["value"], 4)
        self.assertEqual(
            portfolio(rows, 3, "v", start=1, due={"B": 1}, required=("B",))["status"], "INFEASIBLE"
        )

    def test_common_benefit_changes_choice(self):
        rows = dict(A=row(1, 8), B=row(1, 7), C=row(1, 6))
        self.assertEqual(portfolio(rows, 2, "v")["value"], 15)
        result = portfolio(rows, 2, "v", benefits=((("A", "B"), -7),))
        self.assertEqual((result["plan"], result["force_cost"]["B"]), (("A", "C"), 1))

    def test_marginal_unlock_and_replan(self):
        rows = dict(A=row(1, -1), B=row(1, 11, ("A",)), C=row(1, 6))
        before = portfolio(rows, 2, "v")
        self.assertEqual(before["omit_cost"]["A"], 4)
        rows["A"] = row(1, -1, done=True)
        self.assertEqual(portfolio(rows, 2, "v2")["plan"], ("B", "C"))
        rows["A"] = row(1, -1, done=True, f=False)
        self.assertEqual(portfolio(rows, 2, "v2")["plan"], ("C",))

    def test_oracle(self):
        compare(240)

    def test_scope_and_invalid(self):
        with self.assertRaises(ValueError):
            portfolio({"A": row(1, 1, ("A",))}, 2, "v")
        with self.assertRaises(ValueError):
            portfolio({"A": row(True, 1)}, 2, "v")
        with self.assertRaises(ValueError):
            portfolio({"A": row(1, 1)}, 2, "v", reserve=3)
        with self.assertRaises(ValueError):
            portfolio({f"J{i}": row(1, 1) for i in range(15)}, 2, "v")

    def test_material_preference(self):
        a = alternatives(dict(A=(6, 6), B=(10, 5), C=(5, 4)))
        self.assertTrue(a["preference_material"])
        self.assertEqual(a["frontier"], ["A", "B"])
        self.assertEqual(a["minimax_regret"], ["B"])
        self.assertEqual(frontier(dict(A=(1,), B=(1,))), ["A", "B"])

    def test_wait_expiry(self):
        kw = dict(confirmed=True, current=True, running=True, slack=2, delay=1)
        now = ((6, 6),)
        later = ((10, 0), (0, 10))
        self.assertEqual(wait_value(now, later, (0, 1), 2, **kw)["delta"], 2)
        self.assertEqual(wait_value(now, later, ("?", 1), 2, **kw)["delta"], -8)
        self.assertEqual(wait_value(now, ((10, 0),), (0, 1), 2, **kw)["delta"], -8)
        self.assertEqual(
            wait_value(now, later, (0, 1), 2, **dict(kw, delay=3))["status"], "BLOCK_WAIT"
        )
        self.assertEqual(
            wait_value(now, later, (0, 1), 2, **dict(kw, running=False))["status"], "STOP"
        )

    def test_impact(self):
        g = {"goal": (), "proof": (), "plan": ("goal", "proof"), "review": ("plan",)}
        self.assertEqual(impact(g, ("goal",))["preserve"], ["proof"])
        risk = {"delay": ("plan", "queue", "late", "reduce", 3, False)}
        self.assertEqual(premortem(g, risk, {}, 2)["delay"]["status"], "UNKNOWN")
        self.assertEqual(premortem(g, risk, {"queue": True}, 2)["delay"]["status"], "REVIEW")
        self.assertEqual(premortem(g, risk, {"queue": True}, 4)["delay"]["status"], "LATE")
        with self.assertRaises(ValueError):
            impact(dict(g, goal=("review",)), ("goal",))


class Consequences(unittest.TestCase):
    def test_lower_bound(self):
        from astra2.strategy import critical_path

        g = dict(A=(), B=("A",), C=("A",), D=("C", "B"), X=())
        d = dict(A=2, B=4, C=2, D=3, X=None)
        r = critical_path(g, d, ("D", "X"), 8)
        self.assertEqual(r["D"]["critical"], ["A", "B", "D"])
        self.assertEqual(r["D"]["floats"]["C"], 2)
        self.assertEqual(r["D"]["margin"], -1)
        self.assertIsNone(r["X"]["earliest"])
        d["C"] = 4
        self.assertEqual(len(critical_path(g, d, ("D",), 9)["D"]["critical"]), 4)

    def test_recourse(self):
        from astra2.strategy import recourse

        u = dict(lock=(7, 7), pilot=(9, 2), shift=(1, 10))
        c = dict(
            lock=dict(lock=0, pilot=None, shift=None),
            pilot=dict(lock=None, pilot=0, shift=1),
            shift=dict(lock=None, pilot=None, shift=0),
        )

        def evaluate(s):
            return recourse(u, c, s, confirmed=True, current=True, running=True)["by_commitment"]

        self.assertEqual(evaluate((0, 1))["pilot"]["guarantee"], 9)
        self.assertEqual(evaluate((0, "?"))["pilot"]["guarantee"], 2)
        self.assertTrue(evaluate((0, 1))["lock"]["irreversible"])


class Advisory(unittest.TestCase):
    def test_receipt_binding(self):
        from astra2.strategy import strategic_review, seal

        rows = dict(A=row(1, 8), B=row(1, 7), C=row(1, 6))
        pin = seal(rows, 2, "v")
        change = (("A", "B"), -7)
        kw = dict(
            reserve=0,
            due={},
            shared={"reuse": change},
            confirmed_scope=pin,
            running=True,
            current=True,
            additive=True,
            evidence={"reuse": (pin, *change, "receipt")},
        )

        def run(**changes):
            return strategic_review(rows, 2, "v", **dict(kw, **changes))

        self.assertEqual(run()["conditional_difference"], 6)
        self.assertEqual(run(evidence={})["advice"]["plan"], ("A", "B"))
        self.assertEqual(run(evidence={}, additive=False)["status"], "UNKNOWN")
        self.assertEqual(run(running=False)["status"], "STOP")
        self.assertEqual(run(committed=("A",))["status"], "RECONCILE")
        self.assertEqual(run(reserve=1)["status"], "UNKNOWN")
        self.assertEqual(run(due={"A": 0})["status"], "UNKNOWN")
        self.assertEqual(run(confirmed_scope="stale")["status"], "UNKNOWN")
        self.assertEqual(run(shared={"reuse": (("A", "B"), -8)})["status"], "BASELINE_ONLY")
        self.assertEqual(
            run(
                shared={"x": change, "y": change},
                evidence=dict.fromkeys(("x", "y"), (pin, *change, "r")),
            )["status"],
            "UNKNOWN",
        )


class Subsets(unittest.TestCase):
    def test_independent(self):
        from subsets import exact

        for args in scenarios(200):
            self.assertEqual(exact(*args), permutations_oracle(*args))
