"""One disposable application of both patches. Model and dispatch are absent."""
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from unittest.mock import patch
import json
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import lab

CHANGES=("assignment","portfolio")


def worker(changes, full, certified=False):
    with lab.package_copy(changes):
        sys.path[:0]=[str(lab.II/"tests"),str(lab.III/"tests")]
        import turn_fixture as f
        from astra3.turn import review
        from prototypes.feedback import seal
        from subsets import exact

        if full:
            names=["test_strategy","test_resources","test_team","test_turn"]
            suite=unittest.defaultTestLoader.loadTestsFromNames(names)
            result=unittest.TextTestRunner(verbosity=2).run(suite)
            if not (result.wasSuccessful() and result.testsRun):
                raise SystemExit(1)
        rows={chr(65+i):(1,i+1,(),True,True,False) for i in range(14)}
        budget,version=9,"D01-dense-v1"
        scope=seal(rows,budget,version)
        begin=perf_counter_ns()
        if certified:
            from astra4.reference import certify
            with patch("astra3.value.portfolio",side_effect=AssertionError("circular check")):
                begin=perf_counter_ns()
                proof=certify(rows,budget,version,expected=scope,
                              running=True,current=True,fixed_additive=True)
                ref_ns=perf_counter_ns()-begin
            assert proof["status"]=="DEV_REFERENCE"
            ref=proof["reference"]
        else:
            scores=exact(rows,budget,{},(),(),())
            ref=(scope,max(scores.values()))
            ref_ns=perf_counter_ns()-begin
            assert scores[frozenset("FGHIJKLMN")]==ref[1]
        assert ref[1]==sum(range(6,15))
        cases=(("E",list("FGHIJKLMN"),True,0,"ACCEPT"),
               ("E",["A","B"],True,0,"REVISE"),
               ("B",["A","B"],True,0,"REVISE"),
               ("E",["A","B"],False,0,"FAILED"),
               ("E",list("FGHIJKLMN"),True,1,"UNKNOWN"))
        message=json.dumps(dict(rows=rows,budget=budget,version=version))
        timings,outputs=[],[]
        with tempfile.TemporaryDirectory() as work, patch.object(f,"SCOPE",scope):
            for i,(arm,answer,room,delta,expected) in enumerate(cases):
                path=Path(work)/str(i)
                extra=dict(messages=[dict(role="user",content=message)])
                obs=f.observation(json.dumps(answer),arm=arm,attempt=f"dev-{i}",extra=extra)
                f.create(path,obs,room=room)
                start=perf_counter_ns()
                reply=review(f.WIRE,obs,previous=None,allowed=True,dispatched=0,room=room,
                             rows=rows,budget=budget,version=version,reference=(scope,ref[1]+delta),
                             projection=f.FEEDBACK,transaction=lambda:f.LocalTransaction(path))
                timings.append(perf_counter_ns()-start)
                assert reply["status"]==expected and reply["execution_authorized"] is False
                outputs.append(reply)
                obs[-1].close()
        assert outputs[1]["message"]==dict(status="REVISE",codes=["VALUE_BELOW_REFERENCE"])
        assert outputs[2]["message"]==dict(status="REVISE")
        return dict(oracle_ns=ref_ns,replies=outputs,review_ns=timings)


def measure():
    results={"original":[],"patched":[],"certified":[]}
    for i in range(4):
        for mode in list(results)[::1 if i%2 else -1]:
            cmd=[sys.executable,"-I","-B",__file__,mode]
            results[mode].append(json.loads(subprocess.check_output(cmd)))
    replies=results["original"][0]["replies"]
    summary={}
    for mode,runs in results.items():
        assert all(r["replies"]==replies for r in runs)
        summary[mode]=dict(review_median_ns=list(map(median,zip(*(r["review_ns"] for r in runs)))),
                           reference_median_ns=median(r["oracle_ns"] for r in runs))
    return dict(synthetic=True,native=False,paired_batches=4,identical=True,
                replies=replies,summary=summary)


if __name__=="__main__":
    if len(sys.argv)==1:
        print(json.dumps(measure(),indent=2))
    elif sys.argv[1] in ("original","patched","certified","regression"):
        print(json.dumps(worker(CHANGES if sys.argv[1]!="original" else (),
                                sys.argv[1]=="regression",sys.argv[1]=="certified")))
    else:
        raise SystemExit("use consume.py [regression]")
