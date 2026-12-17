"""An admission-risk counterexample to Atlas's first narrow information policy."""
import json
from pathlib import Path
import sys

from dev.m02.m02_document_judgment import Offer, atlas_cases, choose
from dev.m04.evidence_synthesis_fixture import observation
from jarvis.core import Refusal, canonical, digest

EXPECTED={"fixed": (2,4,True), "astra": (1,3,False), "astra_guarded": (1,4,True)}


def inputs(case):
    base,offers,pool=atlas_cases("fresh_usage")
    if case=="contrary":
        pool["E06"]=canonical(observation("export","trial_failed","FAIL",
                                         "SYNTH-ATLAS-ROUTED-FAIL")).encode()+b"\n"
    elif case=="byte_duplicate":
        # Only a true byte duplicate carries the original source identity.
        pool["E06"]=base[2]["E03"]
    elif case!="alias_no_lineage":
        raise RuntimeError(case)
    return base,(Offer("E06","TEST","export",digest(pool["E06"])),offers[1]),pool


def test(source):
    table={}
    for name in ("contrary","byte_duplicate","alias_no_lineage"):
        base,offers,pool=inputs(name)
        rows=table[name]={}
        for mode in ("fixed","astra","astra_guarded"):
            outcome,t=choose(base,offers=offers,reader=pool.__getitem__,source=source,target="export",
                             budget=2,reserve=0,mode=mode,current=lambda:True)
            rows[mode]=dict(optional_reads=t["optional_reads"],critical_holds=t["observed_holds"],
                            target_remains_held=t["target_remains_held"],read_order=[a["offer"] for a in t["observations"]],
                            exact_duplicates_skipped=t["exact_duplicates_skipped"],supplied_manifest_sha256=outcome[1])
            expected=EXPECTED[mode] if name=="contrary" else (
                ((1 if mode in ("astra","astra_guarded") else 2),3,False) if name=="byte_duplicate" else
                ((1 if mode=="astra" else 2),3,False))
            assert (t["optional_reads"],t["observed_holds"],t["target_remains_held"])==expected
            assert not t["decision_authority"]
    # A formerly cleared receipt may not be returned unchanged when the current
    # input offers a potential contrary observation and the budget cannot read it.
    base,offers,pool=inputs("contrary")
    cleared,_=choose(base,offers=offers[1:],reader=pool.__getitem__,source=source,target="export",
                     budget=1,reserve=0,mode="astra_guarded",current=lambda:True)
    prohibited_reads=[]
    try:
        choose(cleared,offers=offers[:1],reader=lambda id:prohibited_reads.append(id),source=source,
               target="export",budget=0,reserve=0,mode="astra_guarded",current=lambda:True)
    except Refusal as fault:
        assert str(fault)=="ATLAS_UNRESOLVED_CONTRADICTION_RISK"
    else:
        raise AssertionError("an unresolved risk must block a clear recommendation")
    assert prohibited_reads==[]
    return dict(cases=table,insufficient_budget_prevents_clear_recommendation=True,
                reference_oracle="independent M04 contradictory TEST fixture semantics",
                nova_v1_only=True,native_model_executed=False)


if __name__=="__main__":
    print(json.dumps(test(Path(sys.argv[1]).read_bytes()),sort_keys=True))
