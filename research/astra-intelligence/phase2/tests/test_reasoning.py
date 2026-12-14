from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from threading import Lock
import unittest

from astra2.reasoning import Attempt, digest, fee, feedback_turn, route, select
from prototypes.feedback import seal
from replay import FEEDBACK_SHA


def projection():
    raw = (
        Path(__file__).resolve().parents[2] / "fixtures/m02-feedback-7678932841.py.txt"
    ).read_bytes()
    if digest(raw) != FEEDBACK_SHA:
        raise ValueError("M02 pin")
    scope = {}
    exec(compile(raw, "pinned_m02", "exec"), scope)
    return scope["project_feedback"]


class Feedback(unittest.TestCase):
    def setUp(self):
        self.rows = {
            "X": (1, 1, (), True, True, False),
            "Y": (1, 6, ("X",), True, True, False),
            "Z": (1, 5, (), True, True, False),
        }
        scope = seal(self.rows, 2, "v")
        self.original = Attempt("m", "r", "1", "E", scope, 0, digest(b"prompt"), digest(b'["Z"]'))
        self.kw = dict(
            expected=self.original,
            delivered=self.original,
            response=b'["Z"]',
            rows=self.rows,
            budget=2,
            version="v",
            reference=(scope, 7),
            feedback=projection(),
            consume=lambda a, t: True,
            allowed=True,
            room=True,
        )

    def call(self, **kw):
        return feedback_turn(**dict(self.kw, **kw))

    def test_receipt(self):
        for key, value in [
            ("mission", "2"),
            ("run", "2"),
            ("turn", 1),
            ("arm", "B"),
            ("attempt", "9"),
            ("prompt_sha256", digest(b"other")),
            ("turn", False),
        ]:
            self.assertEqual(
                self.call(delivered=replace(self.original, **{key: value}))["status"], "UNKNOWN"
            )
        self.assertEqual(self.call(response=b"[]")["status"], "UNKNOWN")
        self.assertEqual(self.call(version="v2")["status"], "UNKNOWN")
        self.assertEqual(self.call(reference=(self.original.scope, 5))["status"], "UNKNOWN")
        self.assertEqual(self.call(allowed=False)["status"], "STOP")

    def test_one_revision(self):
        self.assertEqual(
            self.call()["message"], {"status": "REVISE", "codes": ["VALUE_BELOW_REFERENCE"]}
        )
        b = replace(self.original, arm="B")
        self.assertEqual(self.call(expected=b, delivered=b)["message"], {"status": "REVISE"})
        for turn, response, verdict in [
            (1, b'["Z"]', "FAILED"),
            (1, b'["X","Y"]', "ACCEPT"),
            (0, b'["X","Y"]', "ACCEPT"),
            (1, b"{", "FAILED"),
        ]:
            a = replace(b, turn=turn, response_sha256=digest(response))
            result = self.call(expected=a, delivered=a, response=response)
            self.assertEqual(result["status"], verdict)
            self.assertIsNone(result["message"])
        self.assertEqual(self.call(room=False)["status"], "FAILED")

        def leak(*a):
            return dict(status="REVISE", codes=["PLAN:X,Y"])

        self.assertEqual(self.call(feedback=leak)["status"], "UNKNOWN")

    def test_double_delivery(self):
        # Double of an existing atomic state transition. No proof of native atomicity.
        lock, remaining = Lock(), {self.original}

        def claim(a, terminal):
            with lock:
                if a not in remaining:
                    return False
                remaining.remove(a)
                return True

        with ThreadPoolExecutor(4) as pool:
            outcomes = list(pool.map(lambda _: self.call(consume=claim), range(30)))
        self.assertEqual(sum(r["message"] is not None for r in outcomes), 1)


class Methods(unittest.TestCase):
    def test_routing(self):
        def choose(stage, **kw):
            opts = dict(
                running=True,
                current=True,
                seen=(),
                signature="goal1:facts1:plan1:E",
                benefit_floor=3,
                cost_ceiling=2,
            )
            return route(
                stage,
                dict(REVISE=(1, 1, 1), SEARCH=(3, 1, 1)),
                (2, 2, 2),
                (1, 1, 1),
                **dict(opts, **kw),
            )

        self.assertEqual(choose("repairable"), "REVISE")
        self.assertEqual(choose("repairable", seen=("goal1:facts1:plan1:E",)), "NO_PROGRESS")
        self.assertEqual(choose("repairable", benefit_floor=None), "ABSTAIN")
        self.assertEqual(choose("verified"), "KEEP")
        self.assertEqual(choose("verified", running=False), "STOP")
        self.assertEqual(choose("missing"), "BLOCK")
        self.assertEqual(choose("ambiguous_material"), "CLARIFY")

    def test_vote(self):
        a = select((("1000", False, 10),) * 3 + (("10", True, 1),))
        self.assertEqual((a["vote"], a["checked"], a["repeats"]), (["1000"], ["10"], 2))
        self.assertEqual(select((("a", True, 2), ("a", False, 2)))["checked"], [])
        self.assertEqual(select((("a", None, 5),))["checked"], [])

    def test_units(self):
        self.assertEqual([fee(20000, 5, u) for u in ("pb", "%")], [10, 1000])
        with self.assertRaises(ValueError):
            fee(20000, 5, "?")


class Escalation(unittest.TestCase):
    def test_strata(self):
        from astra2.reasoning import effort

        rows = tuple((str(i), "hard", 0, 1, 0.1, False) for i in range(100))

        def evaluate(data, **kw):
            return effort(
                data,
                **dict(
                    dict(
                        signature="hard",
                        target="new",
                        minimum_net=0.1,
                        alpha=0.05,
                        independent=True,
                        frozen=True,
                        remaining=(10, 3, 10),
                        reserve=(1, 1, 1),
                        cap=(3, 2, 3),
                    ),
                    **kw,
                ),
            )

        self.assertEqual(evaluate(rows)["status"], "CONSIDER")
        self.assertEqual(evaluate(rows[:3])["status"], "KEEP_BASELINE")
        self.assertEqual(evaluate(rows, signature="other")["status"], "UNKNOWN")
        self.assertEqual(evaluate(rows, remaining=(2, 3, 10))["status"], "BLOCK")
        self.assertEqual(evaluate(rows + (("risk", "hard", 0, 1, 0.1, True),))["status"], "VETO")
        self.assertEqual(evaluate(rows, frozen=False)["status"], "UNKNOWN")
        with self.assertRaises(ValueError):
            evaluate(rows, target="0")
