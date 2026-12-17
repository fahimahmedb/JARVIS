"""M04: opening a narrower set of facts on the same receipt opens fewer references."""
from dataclasses import replace
from pathlib import Path
import runpy
import tempfile

from dev.m04.authorized_decision_facts import for_decision
from dev.m04.authorized_decision_facts_fixture import fixture, ROOT, need
from dev.m04.bound_tool_advice import TOOLS
from jarvis.authorized_advice_readback import BOUND,advice_for_current
from jarvis.core import Store,canonical


def main():
    example=runpy.run_path(str(ROOT/"dev/m05/lease-readback/test_authorized_advice_view.py"))["Example"]
    with tempfile.TemporaryDirectory(prefix="m04-only-the-needed-facts-") as p:
        demo,wire=fixture(Path(p),"nominal",example)
        before=demo.snapshot()
        with Store(demo.db,demo.stock) as view,Store(demo.db,demo.stock) as fence:
            with fence.tx():
                received=demo.controller.read_result(view,wire)
                admitted=advice_for_current(demo.controller,view,fence,signed_read=wire,current_readback=received,
                                    checkpoint_dir=demo.path,may_release=lambda:True)
                need(admitted.status==BOUND)
                summary={}
                selected={}
                for label,request in (("named",("git.source",)),("all",tuple(TOOLS))):
                    opened=[]
                    def resolve(source,line):
                        opened.append((source,line))
                        return admitted.resolve(source,line)
                    reply=for_decision(replace(admitted,resolve=resolve),received,requested_tools=request,
                                       may_release=lambda:True)
                    summary[label]=dict(tools=[r["tool"] for r in reply["tools"]],
                                        reference_resolutions=len(opened),unique=len(set(opened)))
                    selected[label]=next(r for r in reply["tools"] if r["tool"]=="git.source")
        need(before==demo.snapshot())
        need(summary["named"]=={"tools":["git.source"],"reference_resolutions":3,"unique":3})
        need(summary["all"]=={"tools":list(TOOLS),"reference_resolutions":15,"unique":15})
        need(selected["named"]==selected["all"])
    print(canonical(dict(schema="JARVIS-M04-FACT-SLICE-DEV/1",scope_examples=summary,
                         named_fact_exactly_unchanged=True,one_signed_receipt=True,source_reopened=False,
                         no_model_call=True,query_scope_chosen_by_test_server=True,file_open_cost_not_measured=True)))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
