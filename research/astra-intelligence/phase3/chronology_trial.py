"""Known synthetic regimes, no third-party data or external systems."""
from pathlib import Path
import sys
import json
from time import perf_counter_ns
from statistics import median
from random import Random

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent/"phase2"),str(HERE.parent)]
from astra3.chronology import Period, challenge,seal_panel
from astra2.science import replication


def series(seed):
    rng=Random(seed)
    records=[]
    for i in range(112):
        clock=i*10
        for j in (0,1):
            sign=rng.choice((-1,1))
            effect=3 if i<80 else -3
            gross=effect*sign+rng.randint(-2,2)
            records.append(Period(f"{seed}-{i}",f"{seed}-{i}-{j}",clock,clock+1,clock,clock+2,
                                  clock+5,sign,gross,1,1))
    return tuple(records)


def main():
    panels={seed:series(seed) for seed in (731,732)}
    pins={k:seal_panel(v) for k,v in panels.items()}
    times=[]
    report=challenge(panels,pins,independent=True,locked=True)
    if report["status"]!="SYNTHETIC_ONLY":
        raise RuntimeError(report["status"])
    for _ in range(12):
        start=perf_counter_ns()
        out=challenge(panels,pins,independent=True,locked=True)
        times.append(perf_counter_ns()-start)
        if out!=report:
            raise RuntimeError("unstable")
    def record(seed):
        rows=report["panels"][str(seed)]["rules"]["same"]
        effect=(rows["stable"]["net"]>0,rows["break"]["net"]>0)
        return dict(claim="same direction generalizes",protocol="824d3cc",source="series-v1",
                    author="Astra",verifier="Astra",code="chronology",result=pins[seed],
                    outcome=str(effect))
    check=replication(record(731),record(732),novelty_review=False,useful=False,clean=False)
    return dict(pins=pins,report=report,replication=check,wall_ns=times,median_ns=median(times))


if __name__=="__main__":
    print(json.dumps(main(),indent=2))
