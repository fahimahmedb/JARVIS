import sys
import pathlib
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m03_zero_ai_ops_doc_broker_cost_integration import (
    CostBudget, ToolBroker, BrokerDenial, CostCapBreach,
    ZeroAIOps, DocPipeline, integrate,
)


class TestCostBudget(unittest.TestCase):
    def test_remaining(self):
        b = CostBudget(max_usd=1.0)
        self.assertAlmostEqual(b.remaining(), 1.0)

    def test_charge_success(self):
        b = CostBudget(max_usd=1.0)
        self.assertTrue(b.charge(0.5))
        self.assertAlmostEqual(b.remaining(), 0.5)

    def test_charge_exceeds(self):
        b = CostBudget(max_usd=1.0)
        self.assertFalse(b.charge(1.5))

    def test_charge_zero_boundary(self):
        b = CostBudget(max_usd=0.0)
        self.assertTrue(b.charge(0.0))

    def test_negative_raises(self):
        b = CostBudget(max_usd=1.0)
        with self.assertRaises(ValueError):
            b.charge(-1.0)

    def test_exhausted(self):
        b = CostBudget(max_usd=0.1)
        b.charge(0.1)
        self.assertTrue(b.is_exhausted())


class TestToolBroker(unittest.TestCase):
    def test_grant(self):
        b = CostBudget(max_usd=1.0)
        broker = ToolBroker(b)
        rec = broker.request("x", 0.1, "caller")
        self.assertEqual(rec.status, "granted")

    def test_deny(self):
        b = CostBudget(max_usd=1.0)
        broker = ToolBroker(b)
        broker.deny_tool("x")
        with self.assertRaises(BrokerDenial):
            broker.request("x", 0.1)

    def test_cost_cap(self):
        b = CostBudget(max_usd=0.05)
        broker = ToolBroker(b)
        with self.assertRaises(CostCapBreach):
            broker.request("x", 0.1)

    def test_audit_recorded(self):
        b = CostBudget(max_usd=1.0)
        broker = ToolBroker(b)
        broker.request("a", 0.1)
        self.assertEqual(len(broker.audit), 1)


class TestZeroAIOps(unittest.TestCase):
    def test_run_ops_all_ok(self):
        b = CostBudget(max_usd=1.0)
        broker = ToolBroker(b)
        ops = ZeroAIOps(broker)
        res = ops.run_ops(["a", "b"])
        self.assertEqual(res, ["a:ok", "b:ok"])

    def test_halt_on_denial(self):
        b = CostBudget(max_usd=1.0)
        broker = ToolBroker(b)
        broker.deny_tool("b")
        ops = ZeroAIOps(broker)
        res = ops.run_ops(["a", "b", "c"])
        self.assertEqual(res, ["a:ok"])


class TestDocPipeline(unittest.TestCase):
    def test_generate_deterministic(self):
        b = CostBudget(max_usd=1.0)
        broker = ToolBroker(b)
        dp = DocPipeline(broker)
        self.assertEqual(dp.generate("X"), dp.generate("X"))

    def test_generate_empty_on_cap(self):
        b = CostBudget(max_usd=0.0)
        broker = ToolBroker(b)
        dp = DocPipeline(broker)
        self.assertEqual(dp.generate("X"), "")


class TestIntegrate(unittest.TestCase):
    def test_nominal(self):
        r = integrate(["a"], "doc1", 1.0)
        self.assertEqual(r["ops_results"], ["a:ok"])
        self.assertTrue(len(r["doc_output"]) > 0)

    def test_denied_stops(self):
        r = integrate(["a", "b"], "doc1", 1.0, denied={"a"})
        self.assertEqual(r["ops_results"], [])

    def test_no_secrets_in_logs(self):
        r = integrate(["a"], "doc1", 1.0)
        combined = " ".join(r["logs"])
        for token in ("password", "secret", "token", "key"):
            self.assertNotIn(token, combined.lower())

    def test_cost_cap_stops_doc(self):
        r = integrate(["a", "b", "c"], "doc1", 0.03)
        self.assertEqual(r["doc_output"], "")


if __name__ == "__main__":
    unittest.main()
