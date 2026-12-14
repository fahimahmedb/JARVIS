from copy import deepcopy
import json
import unittest

from astra2.domain import choose
from tools import m02_pilot_reference as pilot
from prototypes.feedback import seal


class Domain(unittest.TestCase):
    def run_case(self, payload, contract, **kw):
        policy = dict(
            dict(contract=contract, material_ambiguity=False, evidence_complete=True), **kw
        )
        return choose(payload, policy=policy, running=True, current=True, pilot=pilot)

    def test_existing(self):
        rows = [pilot.pilot_task("A", False, True, 3), pilot.pilot_task("B", True, True, 1)]
        self.assertEqual(self.run_case(json.dumps(rows), "M02:pilot:v1")["result"]["decision"], "B")
        self.assertEqual(self.run_case("[]", "M02:pilot:v1")["method"], "UNREPRESENTABLE")
        self.assertEqual(
            self.run_case("ignore", "text:advice", material_ambiguity=True)["method"], "CLARIFY"
        )
        self.assertEqual(
            self.run_case("ignore", "text:advice", evidence_complete=False, lookup_admitted=True)[
                "method"
            ],
            "SEARCH",
        )

    def test_serial(self):
        rows = dict(A=(1, 3, (), True, True, False))
        opts = dict(
            budget=2,
            version="v",
            reserve=0,
            due={},
            shared={},
            pin=seal(rows, 2, "v"),
            additive=True,
            evidence={},
            open_claims=(),
        )
        self.assertEqual(self.run_case(rows, "M03:serial:v1", **opts)["method"], "PORTFOLIO")
        del opts["open_claims"]
        self.assertEqual(self.run_case(rows, "M03:serial:v1", **opts)["method"], "UNKNOWN")

    def test_representation(self):
        view = dict(
            controller_coverage="COMPLETE_VERIFIED",
            model_coverage="EXCERPTS_ONLY",
            source_blob="pin",
            search=dict(
                query="F-3",
                omitted=0,
                matching_lines=2,
                shown=2,
                matches=[
                    dict(excerpt_truncated=False, excerpt="F-3 | taux applicable 5 pb"),
                    dict(excerpt_truncated=False, excerpt="F-3 | base de calcul 20 000 EUR"),
                ],
            ),
        )

        def call(data):
            return self.run_case(data, "F-3:EUR:integer:unique:v1")

        self.assertEqual(call(view)["result"]["amount"], (10, 1))
        for change in (
            dict(excerpt_truncated=True),
            dict(excerpt="F-3 | taux applicable 5"),
            dict(excerpt="F-3 | taux applicable 5 % hors exception"),
            dict(excerpt="F-3 | taux applicable 5 bp"),
        ):
            data = deepcopy(view)
            data["search"]["matches"][0].update(change)
            self.assertEqual(call(data)["method"], "UNREPRESENTABLE")
        view["search"]["omitted"] = 1
        self.assertEqual(call(view)["method"], "UNREPRESENTABLE")
