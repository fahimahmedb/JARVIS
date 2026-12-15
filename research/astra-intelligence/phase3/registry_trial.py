"""Exercise a new late-consumption path using the isolated phase II setup only."""
from pathlib import Path
import tempfile
import sys
import os
import json
import time
from statistics import median

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE/"tests"), str(HERE.parent/"phase2"), str(HERE.parent)]
import skill_view
from pins import verify
from skill_inputs import candidate, m01, SKILL, r08
from test_retention import late, early
from astra3.retention import retained, preamble, pin


def setup():
    raw = verify(Path(skill_view.__file__).read_bytes(), "61ee96f53e4e25c9166c7af66e39b68e79f7af13")
    base = raw.split(b"    # Empty B, exact intervention",1)[0]
    # Reuse the setup, registry, isolation hook and view functions. No previous test lot.
    src = base + b"    target.write_bytes(candidate)\n    return full, view, call, skills_tool_dedup, blocked\n"
    namespace = {"__file__":skill_view.__file__,"__name__":"fixture"}
    exec(compile(src,"skill_view_setup","exec"),namespace)
    return namespace["test"]


def main():
    if not (sys.flags.isolated and sys.dont_write_bytecode and __debug__):
        raise SystemExit("use python3 -I -B")
    src = Path(os.environ.get("HERMES_SRC","/workspace/scratch/hermes")).resolve()
    sys.path.append(str(Path(os.environ.get("YAML_DIR","/workspace/scratch/yaml")).resolve()))
    payload, module, binder = candidate(), m01(), r08()
    with tempfile.TemporaryDirectory() as tmp:
        full,view,call,dedup,blocked = setup()(Path(tmp),src,payload)
        raw = full("session")
        stub, info = view("session")
        assert info.get("dedup") is True
        dedup.release_replaced_skill_view("session","one",raw[:80])
        call.set("two")
        restored = full("session")
        assert restored == raw
        def judge(opts):
            return retained(**opts,m01=module)
        def run(body, **kw):
            return judge(late(payload,body) | kw)
        def swap(first, assistant, receipt):
            receipt["content"] = stub
        opts = late(payload,raw,count=(75,700))
        outputs = dict(full=judge(opts), repeated=run(stub), removed=run(raw, replaced=True),
                       mismatched=judge(late(payload,raw,altered=swap)))
        # A re-read has a new call ID, even if the bytes are the same.
        def second(first,assistant,receipt):
            assistant["tool_calls"][0]["id"] = receipt["tool_call_id"] = "two"
        from dataclasses import replace
        again = late(payload,restored,altered=second,count=(75,700))
        outputs["old_call"] = judge(again)
        witness = replace(again["expected"],call="two")
        again.update(expected=witness,observed=witness,current=lambda p:p==witness)
        outputs["reread"] = judge(again)
        outputs["preamble"] = preamble(**early(payload),m01=module,r08=binder)
        assert [x["status"] for x in outputs.values()] == (
            ["RETAINED_ONLY"]+["UNCONFIRMED"]*4+["RETAINED_ONLY","EXPOSURE_ONLY"])
        assert outputs["full"]["budget"] == "INSUFFICIENT_INITIAL_CONTEXT"
        ns=[]
        for _ in range(40):
            tic=time.perf_counter_ns()
            assert judge(opts)==outputs["full"]
            ns.append(time.perf_counter_ns()-tic)
        assert not blocked
        return dict(scope="isolated_registry_synthetic_frames_counts_packages", model=False,
                    skill=SKILL, content=pin(payload), sizes=[len(raw.encode()),len(stub.encode())],
                    blocked_events=blocked, outputs=outputs, median_ns=median(ns), samples_ns=ns)


if __name__=="__main__":
    print(json.dumps(main(),indent=2))
