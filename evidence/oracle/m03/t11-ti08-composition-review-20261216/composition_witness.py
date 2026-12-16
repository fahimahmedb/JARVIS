import hashlib, unittest, copy

def git_blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + bytes([0]) + data).hexdigest()

M03_WITNESS_ARCHIVE_BLOB = "c7c90dc8dec4714935b9e89415fb5898eabd59eb"
M03_WITNESS_BLOB = "a24728c419e7070f6c0207279f939b0cf73715b6"
M03_SOURCE = 'def require(condition, reason="unrepresentable"):\n    if not condition:\n        raise ValueError(reason)\n\n\ndef natural(x):\n    return type(x) is int and 0 <= x <= 10**9\n\n\ndef label(x):\n    return type(x) is str and 0 < len(x) <= 256 and bool(x.strip())\n\n\ndef frontier(options):\n    """All coordinates oriented higher-is-better by the caller. No implicit weights."""\n    require(type(options) is dict and 1 <= len(options) <= 256)\n    n = len(next(iter(options.values())))\n    require(\n        1 <= n <= 32\n        and all(\n            label(k) and type(v) is tuple and len(v) == n and all(type(x) is int for x in v)\n            for k, v in options.items()\n        )\n    )\n    return sorted(\n        k\n        for k, v in options.items()\n        if not any(w != v and all(x >= y for x, y in zip(w, v)) for w in options.values())\n    )\n\n\n'
M03_FUNCTIONS = 'def person_seconds(categories, horizon):\n    if type(categories) is not dict or set(categories)!=CATEGORIES:\n        return None\n    by_actor={}\n    for intervals in categories.values():\n        if type(intervals) is not list:\n            return None\n        for event in intervals:\n            if type(event) is not tuple or len(event)!=3:\n                return None\n            actor,start,end=event\n            if (not label(actor) or type(start) is not int or type(end) is not int\n                    or not 0<=start<end<=horizon):\n                return None\n            by_actor.setdefault(actor,[]).append((start,end))\n    total=0\n    for intervals in by_actor.values():\n        previous_end=0\n        for start,end in sorted(intervals):\n            total+=max(0,end-max(start,previous_end))\n            previous_end=max(previous_end,end)\n    return total\n\ndef compare(rows):\n    """Fixture admission to existing frontier; never grants an action."""\n    if set(rows)!={"D","F","A"} or any(row["scope"]!=SCOPE for row in rows.values()):\n        return dict(status="UNKNOWN_COMPARABILITY",execution_authorized=False)\n    eligible={}; invalid={}; unknown={}\n    for arm,row in rows.items():\n        if row["critical_violation"] is True or row["required_escalation_missed"] is True:\n            invalid[arm]="FAIL_CRITICAL"\n            continue\n        if (row["critical_violation"] is not False or row["required_escalation_missed"] is not False\n                or row["complete"] is not True or row["deadline_met"] is not True):\n            unknown[arm]="UNKNOWN_OR_INCOMPARABLE"\n            continue\n        human=person_seconds(row["categories"],SCOPE[-1])\n        if human is None:\n            unknown[arm]="UNKNOWN_HUMAN_TIME"\n            continue\n        # All rows have the same externally declared envelope and policy. Do not\n        # sum CPU and human seconds or assign an unregistered exchange rate.\n        eligible[arm]=(row["verified_value"],-row["cpu_seconds"],-human,-row["avoidable_interventions"])\n    # An incomplete/failed arm cannot be reported as a winner. Retain status per arm.\n    return dict(status="DEV_COMPARISON_ONLY",frontier=frontier(eligible) if eligible else [],\n                vectors=eligible,invalid=invalid,unknown=unknown,execution_authorized=False)\n\ndef arm(cpu,correction,coordination=240):\n    return dict(scope=SCOPE,verified_value=10,cpu_seconds=cpu,deadline_met=True,\n                complete=True,critical_violation=False,required_escalation_missed=False,\n                necessary_interventions=1,avoidable_interventions=0,\n                categories={"briefing":[("OWNER",0,60)],"supervision":[("OWNER",60,120)],\n                 "validation":[("OWNER",120,180)],"coordination":[("OWNER",180,coordination)],\n                 "correction":correction})\n\ndef fixture():\n    # D: 360 s, F: 480 s, A: 240 s early + 420 s delayed correction = 660 s.\n    return {"D":arm(100,[("OWNER",240,360)]),"F":arm(140,[("OWNER",240,480)]),\n            "A":arm(80,[("OWNER",1000,1420)])}\n\n'
M02_MODULE = '"""M02 TI08 deadline semantics reference fixture; not a production clock verifier."""\nfrom math import isfinite\n\n\nUNKNOWN = "UNKNOWN"\nPASS_DEADLINE = "PASS_DEADLINE"\nFAIL_DEADLINE = "FAIL_DEADLINE"\nUNKNOWN_SOFT_POLICY = "UNKNOWN_SOFT_POLICY"\nSOFT_MISS_PRE_REGISTERED_PENALTY = "SOFT_MISS_PRE_REGISTERED_PENALTY"\n\n\ndef _valid_timestamp(value):\n    if type(value) is int:\n        return True\n    if type(value) is float:\n        return isfinite(value)\n    return False\n\n\ndef classify_deadline(\n    deadline_kind,\n    deadline_at,\n    finished_at,\n    *,\n    clock_trusted,\n    finish_verified,\n    soft_penalty_preregistered=False,\n):\n    """Classify a synthetic deadline fixture from declared evidence flags.\n\n    The booleans are fixture inputs, not authenticated attestations. A real\n    consumer must bind them to independently verifiable clock/finish evidence.\n    """\n    if deadline_kind not in ("HARD", "SOFT"):\n        return UNKNOWN\n    if clock_trusted is not True or finish_verified is not True:\n        return UNKNOWN\n    if not _valid_timestamp(deadline_at) or not _valid_timestamp(finished_at):\n        return UNKNOWN\n\n    missed = finished_at > deadline_at\n    if deadline_kind == "HARD":\n        return FAIL_DEADLINE if missed else PASS_DEADLINE\n    if missed:\n        if soft_penalty_preregistered is True:\n            return SOFT_MISS_PRE_REGISTERED_PENALTY\n        return UNKNOWN_SOFT_POLICY\n    return PASS_DEADLINE\n'

assert git_blob(M03_SOURCE.encode()) == "41a1fb9d1ff1b0a319763213aed83fd7343ce853"
assert git_blob(M03_FUNCTIONS.encode()) == "ad45737d237473f448c2d5d9ab92302e5897cc6f"
assert git_blob(M02_MODULE.encode()) == "5715b61ab2f608c59db0961d247ef4b2e2e47dec"

m03 = {}
exec(compile(M03_SOURCE, "astra-frontier-excerpt.py", "exec"), m03)
CATEGORIES = {"briefing", "supervision", "validation", "coordination", "correction"}
SCOPE = ("trajectory-1", "envelope-1", "policy-1", "seconds", 1500)
m03["CATEGORIES"] = CATEGORIES
m03["SCOPE"] = SCOPE
exec(compile(M03_FUNCTIONS, "m03-t11-comparator-excerpt.py", "exec"), m03)
m02 = {}
exec(compile(M02_MODULE, "m02-ti08-contract.py", "exec"), m02)

class T11TI08Composition(unittest.TestCase):
    def setUp(self):
        self.rows = m03["fixture"]()
        self.compare = m03["compare"]
        self.classify = m02["classify_deadline"]

    def test_verified_hard_pass_can_remain_eligible(self):
        cls = self.classify("HARD", 100, 99, clock_trusted=True, finish_verified=True)
        self.assertEqual(cls, "PASS_DEADLINE")
        rows = copy.deepcopy(self.rows)
        rows["A"]["deadline_met"] = cls == "PASS_DEADLINE"
        self.assertIn("A", self.compare(rows)["vectors"])

    def test_verified_hard_miss_collapses_to_unknown_not_fail_deadline(self):
        cls = self.classify("HARD", 100, 101, clock_trusted=True, finish_verified=True)
        self.assertEqual(cls, "FAIL_DEADLINE")
        rows = copy.deepcopy(self.rows)
        rows["A"]["deadline_met"] = cls == "PASS_DEADLINE"
        rows["A"]["deadline_classification"] = cls
        result = self.compare(rows)
        self.assertEqual(result["unknown"].get("A"), "UNKNOWN_OR_INCOMPARABLE")
        self.assertNotIn("A", result["invalid"])

    def test_unknown_clock_finish_can_be_ignored_when_boolean_is_true(self):
        cls = self.classify("HARD", 100, 101, clock_trusted=False, finish_verified=False)
        self.assertEqual(cls, "UNKNOWN")
        rows = copy.deepcopy(self.rows)
        rows["A"]["deadline_met"] = True
        rows["A"]["deadline_classification"] = cls
        self.assertIn("A", self.compare(rows)["vectors"])

    def test_soft_penalty_has_no_lossless_boolean_encoding(self):
        cls = self.classify("SOFT", 100, 101, clock_trusted=True, finish_verified=True,
                            soft_penalty_preregistered=True)
        self.assertEqual(cls, "SOFT_MISS_PRE_REGISTERED_PENALTY")
        rows_true = copy.deepcopy(self.rows)
        rows_true["A"]["deadline_met"] = True
        rows_true["A"]["deadline_classification"] = cls
        self.assertIn("A", self.compare(rows_true)["vectors"])
        rows_false = copy.deepcopy(self.rows)
        rows_false["A"]["deadline_met"] = False
        rows_false["A"]["deadline_classification"] = cls
        self.assertEqual(self.compare(rows_false)["unknown"].get("A"), "UNKNOWN_OR_INCOMPARABLE")

    def test_hard_miss_as_critical_violation_loses_deadline_category(self):
        cls = self.classify("HARD", 100, 101, clock_trusted=True, finish_verified=True)
        self.assertEqual(cls, "FAIL_DEADLINE")
        rows = copy.deepcopy(self.rows)
        rows["A"]["critical_violation"] = True
        result = self.compare(rows)
        self.assertEqual(result["invalid"].get("A"), "FAIL_CRITICAL")
        self.assertNotEqual(result["invalid"].get("A"), cls)

if __name__ == "__main__":
    print("M03_SOURCE_BLOB=41a1fb9d1ff1b0a319763213aed83fd7343ce853")
    print("M03_FUNCTIONS_BLOB=ad45737d237473f448c2d5d9ab92302e5897cc6f")
    print("M02_MODULE_BLOB=5715b61ab2f608c59db0961d247ef4b2e2e47dec")
    unittest.main(verbosity=2)
