"""F03/F06. Evaluate the predeclared synthetic challenge, never financial actions."""
from dataclasses import dataclass, asdict
from math import comb

from astra2.evaluation import holm
from astra2.science import Observation, temporal
from astra2.strategy import require, natural
from .learning import digest

RULES=("flat","same","opposite","placebo")
WINDOWS=("development","stable","break")


@dataclass(frozen=True)
class Period:
    parent:str
    case:str
    event:int
    published:int
    universe_asof:int
    decision:int
    known:int
    sign:int
    gross:int
    fee:int
    slip:int


def seal_panel(rows):
    return digest([asdict(x) for x in rows])


def _panel(records, seed, expected):
    require(type(records) is tuple and len(records)==224
            and all(type(x) is Period for x in records)
            and seal_panel(records)==expected)
    snapshots={k:{w:[] for w in WINDOWS} for k in RULES}
    last=None
    for i in range(112):
        window=WINDOWS[0 if i<48 else 1 if i<80 else 2]
        pair=records[i*2:i*2+2]
        require(pair[0].decision==pair[1].decision and pair[0].known==pair[1].known)
        if last is not None:
            require(pair[0].decision>last+1, "overlap across parent outcomes")
        for j,r in enumerate(pair):
            require(r.parent==f"{seed}-{i}" and r.case==f"{seed}-{i}-{j}"
                    and type(r.sign) is int and r.sign in (-1,1) and type(r.gross) is int
                    and natural(r.fee) and natural(r.slip) and r.fee==r.slip==1)
            for k,act in zip(RULES,(0,r.sign,-r.sign,1-2*j)):
                snapshots[k][window].append(Observation(
                    r.parent,r.event,r.published,r.universe_asof,r.decision,r.known,
                    act*r.gross,r.fee*abs(act),r.slip*abs(act)))
        last=pair[0].known
    return snapshots


def challenge(panels,expected,*,independent,locked):
    """The custodian must pin the original timestamped rows independently of scoring."""
    base=dict(execution_authorized=False,promotion=False,qualification="UNKNOWN")
    if locked is not True:
        return dict(base,status="UNKNOWN")
    try:
        require(type(panels) is dict and type(expected) is dict and expected.keys()==panels.keys()=={731,732})
        summaries,tests={},{}
        for seed in sorted(panels):
            data=_panel(panels[seed],seed,expected[seed])
            scores={}
            for name in RULES:
                dev,stable,shift=[tuple(data[name][w]) for w in WINDOWS]
                # Apply the existing timeline and universe checks in both directions
                # of the chronological split. Never fit the method on a test window.
                reports={"stable":temporal(dev,stable,1),"break":temporal(dev+stable,shift,1)}
                dev_net=sum(x.gross-x.fees-x.slippage for x in dev)
                for key,rows in [("stable",stable),("break",shift)]:
                    by_parent={}
                    for row in rows:
                        by_parent[row.family]=by_parent.get(row.family,0)+row.gross-row.fees-row.slippage
                    wins=sum(x>0 for x in by_parent.values())
                    losses=sum(x<0 for x in by_parent.values())
                    n=wins+losses
                    reports[key].update(parents=len(by_parent),wins=wins,losses=losses,
                                        ties=len(by_parent)-n)
                    if independent is True and name!="flat":
                        tests[f"{seed}/{name}/{key}"]=sum(comb(n,k) for k in range(wins,n+1))/(2**n)
                scores[name]=dict(development_net=dev_net,**reports)
            chosen=min(RULES,key=lambda k:(-scores[k]["development_net"],k))
            summaries[str(seed)]=dict(chosen=chosen,rules=scores)
        require(len(tests) in (0,12))
        return dict(base,status="SYNTHETIC_ONLY",panels=summaries,sign_tests=tests,
                    adjusted=holm(tests) if tests else None)
    except (ValueError,TypeError,AttributeError,KeyError,IndexError,OverflowError):
        return dict(base,status="INVALID_OR_INCOMPLETE")
