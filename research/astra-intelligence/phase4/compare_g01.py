"""Secondary contrast. Memory for the same complete output with/without shared triples."""
from pathlib import Path
import gc
import json
import statistics
import sys
import time
import tracemalloc
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lab
import trial_g01 as trial


def compare(r08, factory):
    w, bids, caps, _ = factory()
    kwargs = dict(capacities=caps, reviewer=r08.R, reserve=r08.Z,
                  handoff=r08.Z, envelope=r08.E)
    conv = {k:tuple(trial.Bid(**vars(b)) for b in v) for k,v in bids.items()}
    fns = {"r08_excerpt":lambda:r08.assign_candidate(w, bids, **kwargs),
           "full_shared":lambda:trial.assign(w, conv, **kwargs)}
    source = fns["r08_excerpt"]()
    assert fns["full_shared"]() == source
    times = {key:[] for key in fns}
    costs = {key:[] for key in fns}
    for i in range(10):
        for key in list(fns)[::1 if i%2 else -1]:
            gc.collect()
            if i>=8:
                tracemalloc.start()
            start = time.perf_counter_ns()
            answer = fns[key]()
            delta = time.perf_counter_ns()-start
            if i>=8:
                costs[key].append(tracemalloc.get_traced_memory()[1])
                tracemalloc.stop()
            else:
                times[key].append(delta)
            assert answer==source
            del answer
    return dict(options=len(source["options"]), identical=True,
                peak_python={k:max(v) for k,v in costs.items()},
                median_ns={k:statistics.median(v) for k,v in times.items()})


if __name__=="__main__":
    with lab.assignment_copy(True):
        from astra2 import resources
        trial.assign, trial.Bid = resources.assign, resources.Bid
        sys.path[:0] = [str(lab.II/"tests"), str(lab.III/"tests")]
        suite = unittest.defaultTestLoader.loadTestsFromNames(["test_resources", "test_team"])
        out = unittest.TextTestRunner(verbosity=2).run(suite)
        if not (out.wasSuccessful() and out.testsRun):
            raise SystemExit(1)
        r08 = lab.r08_stress()
        print(json.dumps({key:compare(r08,factory) for key,factory in
                          (("pairs",r08.pair_fixture), ("maximum",r08.max_fixture))}, indent=2))
