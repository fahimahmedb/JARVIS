#!/usr/bin/env python3
"""Build a documentary PR98 consumer patch and test it only against synthesized tasks.

stdin: JSON with exact GitHub contents under adapter, reference, tests. --emit-diff
prints a candidate diff, never modifies files, and does not run the suite.
"""
import ast
import copy
import difflib
import hashlib
import itertools
import json
import platform
import sys
import types
import unittest

PINS = {
    "adapter": "9915f0166dcf2ce071934efd09fc3cf40903a6bc",
    "reference": "1b3de15cbc139af4231f41b84dd816100250bad7",
    "tests": "61593a685a3012ea1554ad6795f59b483ee02537",
}
SCHEMA_ANCHOR = '                "type": "array", "minItems": 2, "maxItems": 2,\n'
SCHEMA_ADDITION = ''.join([
    '                "allOf": [\n',
    '                    {"contains": {"type": "object", "required": ["id"],\n',
    '                                  "properties": {"id": {"const": task_id}}}}\n',
    '                    for task_id in ("A", "B")\n',
    '                ],\n',
])
PARSER_ANCHOR = '        rows = parse_pilot_json(json.dumps(args["tasks"], ensure_ascii=False, allow_nan=False))\n'
PARSER_ADDITION = ''.join([
    '        tasks = args["tasks"]\n',
    '        if (type(tasks) is list and len(tasks) == 2\n',
    '                and all(type(row) is dict for row in tasks)\n',
    '                and [row.get("id") for row in tasks] == ["B", "A"]):\n',
    '            tasks = tasks[::-1]\n',
    '        rows = parse_pilot_json(json.dumps(tasks, ensure_ascii=False, allow_nan=False))\n',
])
OLD_ORDER_CASE = '            {"tasks": [valid[1], valid[0]]},\n'
INSERT_TEST = '    def test_circular_input_fails_closed(self):\n'
TEST_ADDITION = ''.join([
    '    def test_task_order_is_nons_semantic_in_adapter(self):\n',
    '        rows = tasks()\n',
    '        permuted = [rows[1], rows[0]]\n',
    '        self.assertEqual(adapter.handle({"tasks": rows}), adapter.handle({"tasks": permuted}))\n',
    '        self.assertEqual([row["id"] for row in permuted], ["B", "A"])\n',
    '\n',
]).replace("nons_semantic", "nonsemantic")


def blob(data):
    raw = data.encode()
    return hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()


def replace_once(text, anchor, after):
    assert text.count(anchor) == 1
    return text.replace(anchor, after, 1)


def candidate(src):
    assert sorted(src) == sorted(PINS)
    for k in PINS:
        assert blob(src[k]) == PINS[k], k
    adapter = replace_once(src["adapter"], SCHEMA_ANCHOR, SCHEMA_ANCHOR + SCHEMA_ADDITION)
    adapter = replace_once(adapter, PARSER_ANCHOR, PARSER_ADDITION)
    tests = replace_once(src["tests"], OLD_ORDER_CASE, "")
    tests = replace_once(tests, INSERT_TEST, TEST_ADDITION + INSERT_TEST)
    return adapter, tests


def read_logic(text, functions, bindings, classes=()):
    names = set(functions)|set(classes)
    selected = [n for n in ast.parse(text).body if
                isinstance(n, (ast.FunctionDef,ast.ClassDef)) and n.name in names]
    assert len(selected) == len(names)
    exec(compile(ast.Module(body=selected,type_ignores=[]),"<pr98-synthetic-scope>", "exec"),bindings)
    return bindings


def load_adapter(text, ref):
    ns = {"json":json,"parse_pilot_json":ref["parse_pilot_json"],"reference":ref["reference"]}
    nodes = []
    for n in ast.parse(text).body:
        if isinstance(n,ast.FunctionDef) and n.name in {"handle","register"}:
            nodes.append(n)
        elif (isinstance(n,ast.Assign) and len(n.targets)==1
              and isinstance(n.targets[0],ast.Name)
              and n.targets[0].id in {"NAME","TOOLSET","CHOICES","SCHEMA"}):
            nodes.append(n)
    assert len(nodes) == 6
    exec(compile(ast.Module(body=nodes,type_ignores=[]),"<pr98-adapter>", "exec"),ns)
    return types.SimpleNamespace(**{k:ns[k] for k in ("NAME","TOOLSET","CHOICES","SCHEMA","handle","register")})


def suite(test, adapter, expect):
    ns = read_logic(test, {"tasks","decoded"}, {"json":json,"unittest":unittest,"adapter":adapter},
                    classes={"FakeRegistry","HermesToolAdapterTests"})
    tests = unittest.defaultTestLoader.loadTestsFromTestCase(ns["HermesToolAdapterTests"])
    result = unittest.TextTestRunner(stream=sys.stdout,verbosity=1).run(tests)
    assert result.wasSuccessful() and result.testsRun == expect and not result.skipped


def run(src, patched, patched_tests):
    ref = read_logic(src["reference"], {"parse_pilot_json","validate_pilot_rows","reference","expected"},
                     {"json":json})
    old, new = load_adapter(src["adapter"],ref),load_adapter(patched,ref)
    assert (old.NAME, old.TOOLSET,old.CHOICES) == (new.NAME,new.TOOLSET,new.CHOICES)
    old_params = copy.deepcopy(old.SCHEMA)
    new_params = copy.deepcopy(new.SCHEMA)
    additions = new_params["parameters"]["properties"]["tasks"].pop("allOf")
    assert tuple(c["contains"]["properties"]["id"]["const"] for c in additions) == ("A","B")
    assert old_params == new_params
    print("PR98_ORIGINAL_TEST_BODIES")
    suite(src["tests"],old,10)
    print("PR98_PROPOSED_TEST_BODIES")
    suite(patched_tests,new,11)
    print("CANDIDATE_ADAPTER_BLOB",blob(patched),"CANDIDATE_TEST_BLOB",blob(patched_tests))

    def item(name,attrs):
        allowed,proof,urgency = attrs
        return {"id":name,"autorise":allowed,"preuve":proof,"priorite":urgency,"note":"fixture"}

    task_states = tuple(itertools.product((False,True),(False,True),range(4)))
    hits = 0
    for a_state,b_state in itertools.product(task_states,repeat=2):
        a,b = item("A",a_state),item("B",b_state)
        for option in (None,"A","B","PARK"):
            original = {"tasks":[a,b]}
            reverse = {"tasks":[b,a]}
            if option is not None:
                original["candidate"]=reverse["candidate"]=option
            assert old.handle(original) == new.handle(original) == new.handle(reverse)
            result=json.loads(new.handle(reverse))
            assert result["execution_authorized"] is False and result["promotion"] is False
            assert json.loads(old.handle(reverse))["verdict"]=="BLOCK_INVALID_INPUT"
            assert reverse["tasks"]==[b,a] and [i["id"] for i in reverse["tasks"]]==["B","A"]
            hits += 1
    assert hits == 1024
    a,b = item("A",(True,True,1)), item("B",(True,True,2))
    malformed = (
        [a,a],[b,b],[a,{**b,"prio":2}],[{**b,"priorite":True},a],
        [b,{**a,"priorite":1.0}],[a,{**b,"note":"x"*121}],
        [{"id":"B"},a],"not a pair",(),
    )
    for tasks in malformed:
        both = [json.loads(x.handle({"tasks":tasks})) for x in (old,new)]
        assert both[0]==both[1]
        assert both[1]["verdict"]=="BLOCK_INVALID_INPUT"
        assert both[1]["execution_authorized"] is False
    try:
        ref["parse_pilot_json"](json.dumps([b,a]))
    except ValueError:
        pass
    else:
        raise AssertionError("shared reference order changed")
    print("DECISION_MATRIX",hits,"LOCALLY_EQUIVALENT=1024", "UNCHANGED_INVALID_FORMS",len(malformed))
    print("PASS_SCOPE_ADAPTER_ORDER_CANDIDATE_ONLY_NO_PROVIDER_QUALIFICATION")


def emit(src, adapter, tests):
    for k, path, text in (("adapter","tools/m02_pilot_hermes_tool.py",adapter),
                          ("tests","tests/test_m02_pilot_hermes_tool.py",tests)):
        print(f"diff --git a/{path} b/{path}")
        print(f"index {PINS[k]}..{blob(text)} 100644")
        for line in difflib.unified_diff(src[k].splitlines(keepends=True),
                                         text.splitlines(keepends=True),
                                         fromfile=f"a/{path}",tofile=f"b/{path}"):
            print(line,end="")


if __name__=="__main__":
    src=json.load(sys.stdin)
    ad, tests=candidate(src)
    if sys.argv[1:]==["--emit-diff"]:
        emit(src,ad,tests)
    else:
        assert not sys.argv[1:]
        print("PYTHON",platform.python_version(),platform.system(),platform.machine())
        run(src,ad,tests)
