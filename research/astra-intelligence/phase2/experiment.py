"""Known synthetic DEV comparisons. No qualification or model. Emits JSON to stdout."""
from pathlib import Path
import sys
import platform
import time
import tracemalloc
import json
from statistics import median
from random import Random
from itertools import permutations, product
from collections import Counter

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE/'tests'),str(HERE.parent)]
import test_strategy as ts
from test_reasoning import projection
from test_evaluation import example
from astra2 import strategy as s, reasoning as a, evaluation as i, evidence as e
from astra2 import science as f, resources as h
from prototypes.feedback import seal
from tests.test_dev import sample_rows
from tests.information_oracle import generated


def bench(fn):
    for _ in range(3):
        fn()
    samples=[]
    n=1
    while True:
        t=time.perf_counter_ns()
        for _ in range(n):
            fn()
        if time.perf_counter_ns()-t>=2_000_000 or n>=512:
            break
        n*=2
    for _ in range(7):
        t,c=time.perf_counter_ns(),time.process_time_ns()
        for _ in range(n):
            fn()
        samples.append(((time.perf_counter_ns()-t)/n/1000,(time.process_time_ns()-c)/n/1000))
    tracemalloc.start()
    fn()
    peak=tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    wall,cpu=zip(*samples)
    return dict(n_per_pass=n,wall_us=round(median(wall),3),cpu_us=round(median(cpu),3),
                min_us=round(min(wall),3),max_us=round(max(wall),3),python_peak_bytes=peak)


def comparisons(n):
    # Strong exact permutation reference, same constraints and inputs. Additional
    # ablation: optimize once ignoring joint rewards, then score the chosen set.
    total = Counter()
    for rows,budget,due,shared,exclusive,mandatory in ts.scenarios(n):
        actual = s.portfolio(rows,budget,'dev',due=due,benefits=shared,exclusions=exclusive,required=mandatory)
        oracle = ts.permutations_oracle(rows,budget,due,shared,exclusive,mandatory)
        total['cases']+=1
        if not oracle:
            total['infeasible']+=1
            s.require(actual['status']=='INFEASIBLE')
            continue
        total['feasible']+=1
        strong = max(oracle.values())
        if actual['value']!=strong or oracle[frozenset(actual['plan'])]!=strong:
            total['disagreements']+=1
        # Independently check witness order, including all absolute deadlines.
        done={x for x,v in rows.items() if all(v[3:])}
        duration=0
        for x in actual['plan']:
            duration+=rows[x][0]
            s.require(set(rows[x][2])<=done and duration<=due.get(x,budget))
            done.add(x)
        s.require(duration==actual['elapsed']<=budget)
        ablated=s.portfolio(rows,budget,'dev',due=due,exclusions=exclusive,required=mandatory)
        loss=strong-oracle[frozenset(ablated['plan'])]
        total['ties']+=actual['tied_subsets']>1
        total['joint_changes_value']+=loss>0
        total['sum_avoided_loss']+=loss
        total['disagreements']+=0
        total['overestimated_by_ablation']+=ablated['value']>strong
    s.require(total['disagreements']==0)
    return dict(total)


def reduction_test(n):
    """Stress cost of *invented* joint benefits: actual utility here is additive."""
    harms=loss=eligible=0
    for rows,budget,due,shared,exclusive,mandatory in ts.scenarios(n):
        opts=dict(due=due,exclusions=exclusive,required=mandatory)
        real=ts.permutations_oracle(rows,budget,due,(),exclusive,mandatory)
        if not real:
            continue
        eligible+=1
        candidate=s.portfolio(rows,budget,'dev',benefits=shared,**opts)
        gap=max(real.values())-real[frozenset(candidate['plan'])]
        loss+=gap
        harms+=gap>0
    return dict(eligible=eligible,regressions=harms,sum_loss=loss)


def experiment_votes():
    # Exhaustive 3 draws, truth is 1. Compare vote, verified best and first
    # verified under identical candidate sets, including correlated errors.
    result={}
    for mode in ('perfect','wrong_unit','incomplete','none'):
        stats=Counter()
        for values in product(('1','100'),repeat=3):
            def check(y):
                return {'perfect':y=='1','wrong_unit':y=='100',
                        'incomplete':None if y=='1' else False,'none':None}[mode]
            selected=a.select(tuple((x,check(x),1) for x in values))
            stats['sets']+=1
            stats['first_correct']+=values[0]=='1'
            stats['vote_correct']+=selected['vote']==['1']
            stats['first_checked_correct']+=next((x for x in values if check(x)),None)=='1'
            stats['best_checked_correct']+=selected['checked']==['1']
            stats['checked_wrong']+=selected['checked']==['100']
            stats['abstain']+=not selected['checked']
            stats['missed_available']+=('1' in values and not selected['checked'])
        result[mode]=dict(stats)
    return result


def synergy(n):
    """Exact VOI baseline for one free future observation, equal options, zero delay.
    Contrast expiry on identical tasks. No probabilistic interpretation."""
    stats=Counter()
    flags=dict(confirmed=True,current=True,running=True)
    for pay,signals,_,_ in generated(94823,n):
        signal=signals[0][0]
        direct=s.advise(pay,((signal,0),),0,0,objective='maximin',**flags)
        now=s.wait_value(pay,pay,signal,0,delay=0,slack=0,**flags)
        after=s.wait_value(pay,pay[1:],signal,1,delay=1,slack=1,**flags)
        stats['tables']+=1
        stats['mismatch']+=direct['improvement']!=now['delta']
        stats['positive_without_delay']+=now['delta']>0
        stats['positive_after_expiry_and_cost']+=after['delta']>0
        stats['reversal_to_loss']+=now['delta']>0 and after['delta']<0
    s.require(stats['mismatch']==0)
    return dict(stats)


def profiles():
    rows={x:ts.row(1,j) for j,x in enumerate('ABCDEF')}
    env=dict(confirmed=True,current=True,running=True)
    g={'a':(),'b':('a',),'c':('b',)}
    pay=((8,0),(0,9),(3,3))
    u=dict(zip('ABC',pay))
    changes={k:{q: int(k!=q) for q in u} for k in u}
    ev=e.Episode
    data=tuple(ev(str(j),'f','v',frozenset(['late']),False,True,False,False,False) for j in range(20))
    hypotheses=e.derive(data,'v',frozenset(['late']))
    elem=ev('new','g','v',frozenset(['late']),True,False,False,False,False)
    model={'x':((),(True,)), 'y':(('x',),(False,True))}
    rival=dict(model,y=((),(True,)))
    b=h.Bid('solo','m',5,(2,1,2),True)
    c=h.Bid('other','n',5,(1,1,1),True)
    plan, runs=example()
    baseline=sample_rows()
    history=tuple((str(j),'closed',0,1,.1,False) for j in range(100))
    ref=(seal(rows,4,'v'),14)
    attempt=a.Attempt('m','r','a','E',ref[0],0,a.digest(b'p'),a.digest(b'[]'))
    feedback=projection()
    return {
     'portfolio6':lambda:s.portfolio(rows,4,'v'),
     'permutations6':lambda:ts.permutations_oracle(rows,4,{},(),(),()),
     'impact3':lambda:s.impact(g,('b',)),
     'critical3':lambda:s.critical_path(g,dict.fromkeys(g,1),('c',),4),
     'premortem':lambda:s.premortem(g,{'x':('b','q','late','cut',3,True)},dict(q=True),1),
     'recourse':lambda:s.recourse(u,changes,(0,1),**env),
     'alternatives':lambda:s.alternatives(u),
     'wait':lambda:s.wait_value(pay,pay,(0,1),1,delay=1,slack=2,**env),
     'effort100':lambda:a.effort(history,target='n',signature='closed',minimum_net=.1,alpha=.05,
                        independent=True,frozen=True,remaining=(10,3,10),reserve=(1,1,1),cap=(3,2,3)),
     'select':lambda:a.select((('a',True,2),('b',False,3))),
     'route':lambda:a.route('exact',{'SOLVE':(0,0,1)},(5,1,5),(1,1,1),running=True,current=True,
                            seen=(),signature='fixed'),
     'fee':lambda:a.fee(20000,5,'pb'),
     'feedback':lambda:a.feedback_turn(attempt,attempt,b'[]',rows,4,'v',ref,feedback,
                                        lambda *x:True,allowed=True,room=True),
     'claims':lambda:e.reconcile('x',(e.Claim('x','v','s','h',True,9,'p'),),{'s':'h'},1,1),
     'visibility':lambda:e.visibility(dict(matches=[dict(excerpt='yes',excerpt_truncated=False)],
                                           omitted=0),('yes',)),
     'exposure':lambda:e.exposure('s',(('a','v',(),()),('b','v',('s',),('s',)),('c','v',(),()))),
     'derive20':lambda:e.derive(data,'v',frozenset(['late'])),
     'transfer':lambda:e.transfer(hypotheses,0,(elem,)),
     'discriminate':lambda:f.discriminate(dict(a=model,b=rival),dict(y=True),
                                    dict(test=({'x':False},'y',1)),1),
     'mutation':lambda:f.mutate(dict(x=True),dict(a=dict(x=False))),
     'temporal':lambda:f.temporal((f.Observation('f',1,1,1,2,3,2,1,1),),
                                  (f.Observation('g',4,4,4,5,6,3,1,2),),0),
     'assignment':lambda:h.assign({'a':('1',()),'b':('2',())},dict(a=(b,c),b=(b,c)),
                          envelope=(10,4,10),reserve=(1,1,1),handoff=(1,0,1),
                          capacities={'solo':2,'other':1},reviewer=('qa','q',(1,1,1))),
     'packing_proxy':lambda:h.pack(tuple(h.Block(str(j),'a',(),not j,j) for j in range(5)),
                                  30,5,lambda body:6*len(body)),
     'hosts':lambda:h.eligible(dict(arm=(True,4,10,5,True,True)),now=1,ram=3,storage=2,inference=True),
     'factorial32':lambda:i.factorial(plan,runs),
     'paired6_draws100':lambda:i.paired(baseline,'E',[f'd{j}' for j in range(6)],draws=100),
     'apportion':lambda:i.apportion(dict(a=2,b=3),dict(copy=(7,('a','b')))),
     'calibration':lambda:i.calibration(((.7,True,True),(.4,False,False)),(.5,.8)),
    }


def run():
    p=profiles()
    s.require(p['feedback']()['status']=='REVISE')
    plan,rows=example()
    return dict(platform=platform.machine(),python=platform.python_version(),model=False,
                portfolio=comparisons(4000), artificial_interactions=reduction_test(4000),
                delay=synergy(4000), selection=experiment_votes(),
                fictional_interaction=i.factorial(plan,rows),
                costs={k:bench(fn) for k,fn in p.items()})


if __name__=='__main__':
    print(json.dumps(run(),indent=2,ensure_ascii=False))
