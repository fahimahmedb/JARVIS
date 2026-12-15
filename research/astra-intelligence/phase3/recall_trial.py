"""Exercise M06 receipt and restoration in an isolated synthetic GitMemory."""
from pathlib import Path
import tempfile
import sys
import json
from time import perf_counter_ns

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(x) for x in (HERE,HERE.parent/"phase2",HERE.parent)]
from pins import MAIN, source
from astra3.learning import recall, statement, require

UP="deploy/hermes/upstream-reference/"
GUARD=UP+"skills/research/grounded-citations/scripts/"
PINS={
    "jarvis/__init__.py":"0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51",
    "jarvis/core.py":"c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601",
    "jarvis/memory.py":"74fe8113f3512d58450d3342d33ed8cdaebd8d56",
    "jarvis/model.py":"7bb5dae15b35432b3efdf552f57cdeb5cb0722b4",
    "tools/m06_l10_receipt_dev.py":"c6dad37397d7aa2853b3b05822baff6bb5d619f8",
    "tools/m06_l10_receipt_dev_test.py":"f3546c85b30745335437e66680527a358c74a89d",
    "tools/m06_l10_transferred_receipt_dev.py":"e494599e204e6dbd5f1a30ae8210a467f2412a6a",
    "tools/recovered_skill_guards.py":"33bf7ffaeac5e7147f5584022d64919c3bed4c21",
    UP+"MANIFEST.json":"f74b68036915ae1d359068860e4eebada03d9fe6",
    GUARD+"sources.py":"e824ef56bb7b4092e82c80af9cac0c957abd2caf",
    GUARD+"_hermes_home.py":"072f4680c4fdf8059ca68c7930f303023ee92411",
}


def run(tmp):
    for name,pin in PINS.items():
        dest=tmp/name
        dest.parent.mkdir(exist_ok=True,parents=True)
        dest.write_bytes(source(MAIN,name,pin))
    (tmp/"tools"/"__init__.py").touch()
    sys.path[:0]=[str(tmp),str(tmp/GUARD)]
    from jarvis.core import Refusal
    from jarvis.memory import document_page, DocumentGrant
    from tools.m06_l10_receipt_dev_test import fixture, commit, PATH
    from tools.m06_l10_transferred_receipt_dev import inspect_transferred_receipt
    raw=source("14c830479fad0673a50f85ab78be900cbe35b326",
               "research/astra-intelligence/phase3/evidence/learning.json",
               "0efe6cab4fc516fa9bf79a9e04d2cdf257d3797c")
    locked=json.loads(raw)["rule"]
    locked["when"]=tuple(locked["when"])
    statement_text=statement(locked)
    text=statement_text+"\n"
    repo,store,initial=fixture(tmp,"training",text)
    def inspect(grant):
        doc=store.read_document(grant,PATH)
        pages=[document_page(doc,i) for i in range(max(1,len(doc.segments)))]
        key=(grant.project,grant.commit,PATH,doc.blob)
        def current(g,path):
            return g==grant and path==PATH and store.head()==grant.commit
        receipt=inspect_transferred_receipt(grant,PATH,statement_text,pages,current)
        require(receipt["claim_status"]=="UNKNOWN" and receipt["authority_granted"] is False)
        return key,receipt,pages
    def read(pair):
        key,receipt,_=pair
        return recall(locked,expected=key,receipt=receipt,
                      current=lambda k:k[1]==store.head())["status"]
    def move(new_text):
        commit_id,blob_id=commit(repo,new_text)
        return DocumentGrant("training",commit_id,((PATH,blob_id),))
    start=perf_counter_ns()
    first=inspect(initial)
    statuses=[read(first)]
    cost=perf_counter_ns()-start
    # Quote remains an exact substring. The same line has withdrawn it.
    withdrawn=inspect(move("WITHDRAWN "+text))
    statuses.extend((read(first),read(withdrawn)))
    fresh=move(text)
    restored=inspect(fresh)
    require(fresh.commit!=initial.commit and fresh.sources==initial.sources)
    statuses.extend((read(first),read(restored)))
    revoked=recall(locked,expected=restored[0],receipt=restored[1],current=lambda _:False)
    statuses.append(revoked["status"])
    require(statuses==["RECALLED_ONLY","UNCONFIRMED","UNCONFIRMED",
                       "UNCONFIRMED","RECALLED_ONLY","UNCONFIRMED"])
    try:
        inspect_transferred_receipt(fresh,PATH,statement_text,first[2],lambda g,p:True)
    except Refusal as e:
        rejected=str(e)
    else:
        raise AssertionError("restored bytes cannot authorize old pages")
    return dict(local=True,synthetic=True,model=False,source_count=len(PINS),candidate=locked["pin"],
                states=statuses,restored_blob=fresh.sources[0][1],same_content_new_grant=True,
                stale_pages=rejected,first_read_wall_ns=cost,learned_by_recall=False,promotion=False)


if __name__=="__main__":
    if not (sys.flags.isolated and sys.dont_write_bytecode and __debug__):
        raise SystemExit("use -I -B")
    with tempfile.TemporaryDirectory() as work:
        print(json.dumps(run(Path(work)),indent=2))
