from dataclasses import replace
import unittest

from astra2.resources import Bid, Block, assign, eligible, pack, reusable


class Resources(unittest.TestCase):
    def test_verbatim(self):
        blocks = (
            Block("rule", "ne pas conclure", (), True, 0),
            Block("source", "NOT\u2028release is approved", ("version",), True, 0),
            Block("version", "v2", (), False, 0),
            Block("other", "v1", (), False, 1),
        )

        def count(body):
            return 10 * len(body)

        self.assertEqual(pack(blocks, 35, 5, count)["status"], "BLOCK")
        result = pack(blocks, 36, 5, count)
        self.assertEqual(result["omitted"], ["other"])
        self.assertEqual(result["blocks"][1][1], blocks[1].text)
        self.assertEqual(pack(blocks, 46, 5, count)["omitted"], [])
        with self.assertRaises(ValueError):
            pack(blocks, 46, 5, lambda _: True)

    def test_cache(self):
        a = dict.fromkeys(
            "project grant source query objective method tool model template output".split(), "v1"
        )

        def check(b, now=3):
            return reusable(a, b, admitted=True, now=now, expires=4)

        self.assertTrue(check(a))
        self.assertFalse(check(a, 4))
        for k in a:
            self.assertFalse(check(dict(a, **{k: "v2"})))

    def test_host(self):
        hosts = dict(arm=(True, 4, 10, 5, True, True), amd=(True, 4, 3, 7, True, False), mac=None)

        def select(n, infer):
            return eligible(hosts, now=3, ram=n, storage=4, inference=infer)

        self.assertEqual(select(2, True), ["arm"])
        self.assertEqual(select(2, False), ["amd", "arm"])
        self.assertEqual(select(11, False), [])
        hosts["arm"] = (True, 3, 10, 5, True, True)
        self.assertEqual(select(1, True), [])

    def test_division(self):
        a = Bid("solo", "m", 4, (4, 1, 4), True)
        b = replace(a, producer="specialist", cost=(1, 1, 1))
        kw = dict(
            work={"x": ("calc", ()), "y": ("source", ())},
            bids={"x": (a,), "y": (a, b)},
            envelope=(20, 4, 20),
            reserve=(1, 1, 1),
            handoff=(1, 0, 1),
            capacities={"solo": 2, "specialist": 1},
            reviewer=("qa", "check", (1, 1, 1)),
        )

        def decide(**changes):
            return assign(**dict(kw, **changes))

        self.assertEqual(decide()["options"][0][2], 1)
        self.assertEqual(decide(handoff=(4, 0, 4))["options"][0][2], 0)
        self.assertEqual(
            decide(work={"x": ("calc", ()), "y": ("source", ("x",))})["options"][0][2], 0
        )
        self.assertEqual(decide(reviewer=("qa", "m", (0, 0, 0)))["status"], "BLOCK")
        self.assertEqual(decide(envelope=(10, 3, 10))["status"], "BLOCK")
        with self.assertRaisesRegex(ValueError, "duplicate"):
            decide(work={"x": ("calc", ()), "y": ("calc", ())})
