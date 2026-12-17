"""Independent DEV attribution check. Inputs are exact Git source blobs only.

Pass a clean checkout containing the pinned broker (main) and the one M04
fixture overlaid at the reported pin. The Git/SQLite test data are temporary;
no user corpus, route, host, or workspace state is examined.
"""
import hashlib
import json
from pathlib import Path
import sys
import types
from unittest.mock import patch

PINS={
    "jarvis/tools.py": "a70f72172a78d96e9d5f4e64d5d3599b2d87f2f7",
    "jarvis/pilot.py": "9f36c0d420620c9ff4ff3a883047d98063b44ff0",
    "jarvis/memory.py": "74fe8113f3512d58450d3342d33ed8cdaebd8d56",
    "tests/test_tools.py": "19917dd12a95fe97aa03826eef3004d979f0d784",
    "jarvis/__main__.py": "2e24af83ac209bdfbdd5d7f806b087bcc80f272b",
    "jarvis/__init__.py": "0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51",
    "jarvis/core.py": "c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601",
    "jarvis/daemon.py": "e96c5e6f9fbbaab1dc9305a830b77d3122fa0169",
    "jarvis/supervisor.py": "d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea",
    "jarvis/model.py": "7bb5dae15b35432b3efdf552f57cdeb5cb0722b4",
    "dev/m04/observed_tool_use_fixture.py": "5bcea08631cd2f4e9ad7a170fcc814abe6ff2a00"
}

def run(root):
    root=Path(root).resolve(strict=True)
    for name,pin in PINS.items():
        path=root/name
        if not path.resolve(strict=True).is_relative_to(root):
            raise ValueError("outside exact source root")
        raw=path.read_bytes()
        if hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()!=pin:
            raise ValueError(f"unverified {name}")
    sys.path.insert(0,str(root))
    # Avoid an unrelated installed package called 'tests'; don't modify source.
    tests=types.ModuleType("tests")
    tests.__path__=[str(root/"tests")]
    sys.modules["tests"]=tests
    from dev.m04.observed_tool_use_fixture import dispatch,describe
    from jarvis.tools import ToolBroker
    from tests.test_tools import ToolTests
    fixture=ToolTests()
    fixture.setUp()
    try:
        repo=fixture.root/"repos"/fixture.a
        db_before=fixture.w.db.read_bytes()
        left_rev=fixture.head()
        left_blob=fixture.git(repo,"rev-parse","HEAD:valid.py")
        def request(rev):
            return {"tool":"git.source","project":fixture.a,"args":{"name":"valid.py","commit":rev}}
        left=request(left_rev)
        original_invoke=ToolBroker.invoke
        calls=[]
        def invoked(broker,arguments):
            calls.append(arguments["args"]["commit"])
            return original_invoke(broker,arguments)
        with patch.object(ToolBroker,"invoke",invoked):
            left_receipt=dispatch(fixture.broker,left,permitted=lambda:True)
            fixture.git(repo,"commit","--allow-empty","-qm","same content, new synthetic revision")
            right_rev=fixture.head()
            right_blob=fixture.git(repo,"rev-parse","HEAD:valid.py")
            assert left_rev!=right_rev and left_blob==right_blob
            right=request(right_rev)
            assert describe(right,left_receipt)["usage_en_banc"]=="NON_ETABLI"
            right_receipt=dispatch(fixture.broker,right,permitted=lambda:True)
        rows=[describe(query,evidence) for query,evidence in
              ((left,left_receipt),(right,left_receipt),(right,right_receipt),(left,right_receipt))]
        statuses=[row["usage_en_banc"] for row in rows]
        assert statuses==["EXECUTION_OBSERVEE","NON_ETABLI","EXECUTION_OBSERVEE","NON_ETABLI"]
        assert all(row["usage_sur_demande_reelle"]=="NON_ETABLI" and
                   row["disponibilite_actuelle"]=="NON_VERIFIEE" for row in rows)
        assert calls==[left_rev,right_rev] and left_receipt.request_sha256!=right_receipt.request_sha256
        assert fixture.w.db.read_bytes()==db_before and not fixture.git(repo,"status","--porcelain")
        return {"same_git_blob":True,"separate_revisions":True,"true_calls":len(calls),"exact_own_only":True,
                "fixture_store_unchanged":True,"no_network":True,"production_usage":False,
                "exact_pins":len(PINS),"usage_in_exact_and_cross_cases":statuses,"python":sys.version.split()[0]}
    finally:
        fixture.tearDown()

if __name__=="__main__":
    if not __debug__ or len(sys.argv)!=2:
        raise SystemExit("usage: python3 -IBS m06_check_l06_broker_revision.py PINNED_SYNTHETIC_SOURCE_ROOT")
    print(json.dumps(run(sys.argv[1]),sort_keys=True))
