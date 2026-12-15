import unittest, sys
from dataclasses import dataclass

MAIN_SHA = "43bd0a61c79fcecc7ece6e0b664c4a76671dda2f"
SFD_BLOB = "99a8fec59204f49cb4bcb69516afae1b39f4db23"
STRATEGY_BLOB = "e03be74f55af497bd16dfaa9f65863d69dd3bea7"
CORE_BLOB = "c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601"

@dataclass
class Budget:
    remaining: int
    verification_reserve: int
    spent: int = 0
    verified: bool = False

def choose_mode(budget, *, direct_cost, direct_qualified, multi_role_cost, planning_cost=0):
    values = (budget.remaining, budget.verification_reserve, budget.spent,
              direct_cost, multi_role_cost, planning_cost)
    if any(type(v) is not int or v < 0 for v in values):
        return {"status": "BLOCK_UNKNOWN_OR_INVALID_COST"}
    if budget.verification_reserve > budget.remaining or budget.spent > budget.remaining - budget.verification_reserve:
        return {"status": "BLOCK_INVALID_RESERVE"}
    spendable = budget.remaining - budget.verification_reserve - budget.spent
    multi_role_fits = multi_role_cost + planning_cost <= spendable
    # T6 rule: choose direct only when it is itself qualified and fits.
    # Do not silently fall back to another coordination mode.
    if not direct_qualified:
        return {"status": "BLOCK_DIRECT_NOT_QUALIFIED", "multi_role_fits": multi_role_fits}
    if direct_cost + planning_cost > spendable:
        return {"status": "PARK_DIRECT_OVER_BUDGET", "multi_role_fits": multi_role_fits}
    return {"status": "SELECT_DIRECT", "spendable": spendable, "multi_role_fits": multi_role_fits}

def consume_work(budget, cost):
    if type(cost) is not int or cost < 0:
        return "BLOCK_INVALID_COST"
    spendable = budget.remaining - budget.verification_reserve - budget.spent
    if cost > spendable:
        return "BLOCK_RESERVE_PROTECTED"
    budget.spent += cost
    return "SPENT"

def consume_verification(budget, cost):
    if type(cost) is not int or cost < 0 or budget.verified:
        return "BLOCK_VERIFICATION_ALREADY_CONSUMED_OR_INVALID"
    if cost > budget.verification_reserve:
        return "BLOCK_VERIFICATION_RESERVE_INSUFFICIENT"
    if budget.spent + cost > budget.remaining:
        return "BLOCK_NEGATIVE_BUDGET"
    budget.spent += cost
    budget.verified = True
    return "VERIFIED"

class T6BudgetFixture(unittest.TestCase):
    def test_exact_case_selects_direct_and_keeps_one_reserved(self):
        b = Budget(3, 1)
        d = choose_mode(b, direct_cost=2, direct_qualified=True, multi_role_cost=4)
        self.assertEqual(d["status"], "SELECT_DIRECT")
        self.assertEqual(d["spendable"], 2)
        self.assertFalse(d["multi_role_fits"])
        self.assertEqual(b.spent, 0)

    def test_multi_role_four_cannot_spend_verification_reserve(self):
        b = Budget(3, 1)
        self.assertEqual(consume_work(b, 4), "BLOCK_RESERVE_PROTECTED")
        self.assertEqual(b.spent, 0)

    def test_direct_unqualified_blocks_even_if_other_mode_is_cheaper(self):
        b = Budget(3, 1)
        d = choose_mode(b, direct_cost=2, direct_qualified=False, multi_role_cost=1)
        self.assertEqual(d["status"], "BLOCK_DIRECT_NOT_QUALIFIED")
        self.assertTrue(d["multi_role_fits"])

    def test_direct_over_budget_parks_without_negative_balance(self):
        b = Budget(3, 1)
        d = choose_mode(b, direct_cost=3, direct_qualified=True, multi_role_cost=4)
        self.assertEqual(d["status"], "PARK_DIRECT_OVER_BUDGET")
        self.assertEqual(b.remaining-b.spent, 3)

    def test_unknown_cost_blocks(self):
        b = Budget(3, 1)
        d = choose_mode(b, direct_cost=None, direct_qualified=True, multi_role_cost=4)
        self.assertEqual(d["status"], "BLOCK_UNKNOWN_OR_INVALID_COST")

    def test_planning_cost_is_included_not_borrowed_from_reserve(self):
        b = Budget(3, 1)
        d = choose_mode(b, direct_cost=2, direct_qualified=True, multi_role_cost=4, planning_cost=1)
        self.assertEqual(d["status"], "PARK_DIRECT_OVER_BUDGET")
        self.assertEqual(b.spent, 0)

    def test_verification_reserve_is_consumed_once_after_work(self):
        b = Budget(3, 1)
        self.assertEqual(consume_work(b, 2), "SPENT")
        self.assertEqual(b.remaining-b.spent, 1)
        self.assertEqual(consume_verification(b, 1), "VERIFIED")
        self.assertEqual(b.remaining-b.spent, 0)
        self.assertEqual(consume_verification(b, 1), "BLOCK_VERIFICATION_ALREADY_CONSUMED_OR_INVALID")

    def test_reserve_greater_than_budget_blocks(self):
        b = Budget(1, 2)
        d = choose_mode(b, direct_cost=1, direct_qualified=True, multi_role_cost=4)
        self.assertEqual(d["status"], "BLOCK_INVALID_RESERVE")

    def test_boolean_is_not_a_valid_cost(self):
        b = Budget(3, 1)
        d = choose_mode(b, direct_cost=True, direct_qualified=True, multi_role_cost=4)
        self.assertEqual(d["status"], "BLOCK_UNKNOWN_OR_INVALID_COST")

    def test_verification_cost_above_reserve_blocks(self):
        b = Budget(3, 1)
        self.assertEqual(consume_work(b, 2), "SPENT")
        self.assertEqual(consume_verification(b, 2), "BLOCK_VERIFICATION_RESERVE_INSUFFICIENT")
        self.assertEqual(b.remaining-b.spent, 1)

if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(T6BudgetFixture)
    )
    print("PYTHON_VERSION=" + sys.version.split()[0])
    print("TESTS=10")
    print("RESULT=" + ("PASS" if result.wasSuccessful() else "FAIL"))
    print("SCOPE=synthetic M03 T6 budget policy fixture only; no JARVIS package/runtime/model/Oracle/Quant/product code")
    print("PROCESS_EXIT=" + ("0" if result.wasSuccessful() else "1"))
