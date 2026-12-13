#!/usr/bin/env python3
"""L10 DEV: native Hermes review gates and skill precedence, no model or writes
to real profile. Extract exact selected code; adapters supply fixture config,
scope and spawn/queue observers. This is not a full runtime policy test.
"""
import argparse
import ast
import contextlib
import copy
import hashlib
import logging
import os
from pathlib import Path
import sys
import tempfile
import types
from typing import Any, Optional

PINS = {
    "agent/background_review.py": "d8c2259b811f89832ceb5996642038cdfa3d0492",
    "run_agent.py": "4a417b77caebaf63cb4801f7a55511697c5a85e1",
    "utils/env.py": "5a595dc4f467c67532b225d336df34bfd91ab7af",
    "agent/skill_utils.py": "8b8ef9fe2513bf5a45c59bfcf71c5b0e1f02d71f",
}
SKILL_PIN = "1418ea85f9c5747eae641af53969c5e849e0b109"
logger = logging.getLogger("m06.native.controls")


def blob(raw):
    return hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()


def read_source(root, path):
    raw = (root / path).read_bytes()
    if blob(raw) != PINS[path]:
        raise ValueError("PIN_MISMATCH " + path)
    print("NATIVE_PIN", path, blob(raw), flush=True)
    return ast.parse(raw, path)


def selected(tree, names, env):
    nodes, found = [], set()
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            keys = {node.name}
        elif isinstance(node, ast.Assign):
            keys = {t.id for t in node.targets if isinstance(t, ast.Name)}
            if len(node.targets) == 1 and isinstance(node.targets[0], ast.Tuple):
                keys = {t.id for t in node.targets[0].elts if isinstance(t, ast.Name)}
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            keys = {node.target.id}
        else:
            continue
        if names & keys:
            assert keys <= names
            found |= keys
            nodes.append(node)
    assert found == names, names - found
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "pinned-extract", "exec"), env)


def module(name, **members):
    mod = types.ModuleType(name)
    mod.__dict__.update(members)
    mod.__path__ = []
    sys.modules[name] = mod
    return mod


def review_tests(source):
    env = dict(globals())
    selected(read_source(source, "utils/env.py"), {"TRUTHY_STRINGS", "is_truthy_value"}, env)
    selected(read_source(source, "agent/background_review.py"),
             {"_task_block", "load_background_review_settings"}, env)
    # Exact method, compiled standalone. No real AIAgent, no provider/model.
    tree = read_source(source, "run_agent.py")
    nodes = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "_spawn_background_review"]
    assert len(nodes) == 1 and not nodes[0].decorator_list
    events = []
    fixture = {"config": {}, "safe": False, "finite": False, "host": True}
    def config():
        if fixture["config"] is None:
            raise OSError("synthetic config read failure")
        return fixture["config"]
    for p in ("agent", "gateway", "tools", "hermes_cli"):
        module(p)
    module("agent.safe_worker_policy", safe_worker_enabled=lambda: fixture["safe"])
    module("gateway.session_finite", finite_turn_required=lambda: fixture["finite"])
    module("hermes_cli.config", load_config_readonly=config)
    module("utils", is_truthy_value=env["is_truthy_value"])
    module("tools.context", host_feature_enabled=lambda name: fixture["host"])
    module("agent.background_review", load_background_review_settings=env["load_background_review_settings"])
    module("agent.turn_finalizer", _clone_background_review_messages=copy.deepcopy)
    module("agent.voice_turn_route", review_reasoning_scope=lambda _: contextlib.nullcontext())
    env["_review_should_defer"] = lambda *_: False
    exec(compile(ast.Module(body=nodes,type_ignores=[]),"native-spawn-extract","exec"),env)
    class Observer:
        _delegate_depth = 0
        def _spawn_background_review_now(self, **kw):
            events.append(kw)
    off = {"auxiliary": {"background_review": {"enabled": False}}}
    # These are dispatch decisions with an observer, never real model invocations.
    cases = (
        ("default_enabled", {}, False, False, True, 0, False, None, 1),
        ("wrong_top_level", {"background_review": {"enabled": False}}, False, False, True, 0, False, None, 1),
        ("automatic_disabled", off, False, False, True, 0, False, None, 0),
        ("malformed_config", None, False, False, True, 0, False, None, 1),
        ("safe_worker", {}, True, False, True, 0, False, None, 0),
        ("finite_turn", {}, False, True, True, 0, False, None, 0),
        ("explicit_refine_bypass", off, False, False, True, 0, True, None, 1),
        ("focus_bypass", off, False, False, True, 0, False, "synthetic focus", 1),
        ("delegated_automatic", {}, False, False, True, 1, False, None, 0),
        ("host_feature_denied", {}, False, False, False, 0, True, None, 0),
    )
    for name,cfg,safe,finite,host,depth,explicit,focus,expected in cases:
        fixture.update(config=cfg,safe=safe,finite=finite,host=host)
        agent=Observer()
        agent._delegate_depth=depth
        events.clear()
        env["_spawn_background_review"](agent,[{"role":"user","content":"fixture"}],
                                         review_skills=True, explicit=explicit, focus=focus)
        assert len(events)==expected,(name,events)
        print("REVIEW_GATE",name,"OBSERVED_SPAWN_REQUESTS",len(events),"PASS",flush=True)
    print("PASS_NATIVE_REVIEW_GATE_DEV=10/10",flush=True)


def selection_tests(source, skill):
    raw=skill.read_bytes()
    assert blob(raw)==SKILL_PIN
    env=dict(globals())
    selected(read_source(source,"agent/skill_utils.py"),
        {"TIER_PROJECT","TIER_LOCAL","TIER_CREATE_DIR","TIER_EXTERNAL","_SHADOW_CHECKED",
         "provably_same_skill","skill_candidate_rank","pick_skill_candidate","resolve_skill_catalog"},env)
    project,local=env["TIER_PROJECT"],env["TIER_LOCAL"]
    pick=env["pick_skill_candidate"]
    rank=env["skill_candidate_rank"]
    catalog=env["resolve_skill_catalog"]
    def entry(root,relative,data,tier):
        p=root/relative
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(data)
        return (tier,str(root),rank(p,root),p)
    def selected_pin(candidates):
        i,_=pick(candidates)
        if i is None:
            return False
        p=candidates[i][3]
        return not p.is_symlink() and blob(p.read_bytes())==SKILL_PIN
    with tempfile.TemporaryDirectory(prefix="m06-skill-select-") as tmp:
        root=Path(tmp)
        local_root=root/"local"
        project_root=root/"project"
        good=entry(local_root,"receipt/SKILL.md",raw,local)
        assert selected_pin([good])
        print("SKILL_VERSION nominal PASS",flush=True)
        shadow=entry(project_root,"receipt/SKILL.md",raw+b"\nFixture shadow.\n",project)
        winner,_=pick([good,shadow])
        assert winner==1 and not selected_pin([good,shadow])
        rows=catalog([dict(name="receipt",tier=t,root=r,path=p) for t,r,_,p in [good,shadow]])
        assert [x["status"] for x in rows]==["shadowed","unique"]
        print("SKILL_VERSION higher_precedence_shadow REFUSED_BY_PIN PASS",flush=True)
        other=entry(local_root,"alternate/SKILL.md",raw+b"\nFixture alternative.\n",local)
        assert pick([good,other])[0] is None and not selected_pin([good,other])
        print("SKILL_VERSION same_tier_different AMBIGUOUS PASS",flush=True)
        identical=entry(local_root,"deep/receipt/SKILL.md",raw,local)
        assert pick([good,identical])[0]==0 and selected_pin([good,identical])
        print("SKILL_VERSION same_root_identical NATIVE_RANK PASS",flush=True)
        # Actual byte mutation after selection, then rollback retained exact bytes.
        good[3].write_bytes(raw+b"\nFixture changed.\n")
        assert not selected_pin([good])
        print("SKILL_VERSION post_selection_change REFUSED_BY_PIN PASS",flush=True)
        good[3].write_bytes(raw)
        assert selected_pin([good])
        print("SKILL_VERSION rollback_exact_bytes PASS",flush=True)
        same_elsewhere=entry(root/"second-local","receipt/SKILL.md",raw,local)
        assert pick([good,same_elsewhere])[0] is None
        print("SKILL_VERSION different_roots_same_tier AMBIGUOUS PASS",flush=True)
    print("PASS_NATIVE_SKILL_SELECTION_DEV=7/7",flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--skill",type=Path,required=True)
    args=parser.parse_args()
    logging.basicConfig(level=logging.WARNING)
    review_tests(args.source)
    selection_tests(args.source,args.skill)
    print("MODEL_CALLS=0 ACTIVE_CONFIG_CHANGED=FALSE SKILL_ACTIVATED=FALSE",flush=True)


if __name__=="__main__":
    main()
