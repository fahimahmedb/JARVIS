"""Independent finite enumeration. No pruning, memoization or Bellman recurrence.
Enumerate complete conditional policies. For each policy enumerate possible
worlds and observations and take the worst realized utility, net of path cost."""
from itertools import product
from random import Random

def all_policies(pay,signals,budget,reserve,depth):
    choices=range(len(pay))
    avail=budget-reserve
    best=max(map(min,pay))
    if depth==0:
        return best
    for i,(signal,cost) in enumerate(signals):
        if cost>avail:
            continue
        tails=[(-1,a,a) for a in choices]
        if depth==2:
            tails += [(j,a,b) for j in range(len(signals)) if j!=i and cost+signals[j][1]<=avail
                      for a in choices for b in choices]
        # One continuation for each observed first bit.
        for pair in product(tails,repeat=2):
            realized=[]
            for w,s in enumerate(signal):
                for b in ((0,1) if s=='?' else (s,)):
                    j,left,right=pair[b]
                    if j==-1:
                        realized.append(pay[left][w]-cost)
                    else:
                        label=signals[j][0][w]
                        for y in ((0,1) if label=='?' else (label,)):
                            realized.append(pay[(left,right)[y]][w]-cost-signals[j][1])
            best=max(best,min(realized))
    return best

def generated(seed=271828, size=240):
    rng=Random(seed)
    for _ in range(size):
        n=rng.randint(2,5)
        actions=rng.randint(2,3)
        table=tuple(tuple(rng.randint(-6,12) for _ in range(n)) for _ in range(actions))
        tests=tuple((tuple(rng.choice((0,0,1,1,'?')) for _ in range(n)),rng.randint(0,3))
                    for _ in range(rng.randint(1,3)))
        amount=rng.randint(0,6)
        yield table,tests,amount,rng.randint(0,amount)
