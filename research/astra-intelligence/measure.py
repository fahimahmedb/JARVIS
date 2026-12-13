"""Reproduce the DEV calculations on synthetic inputs. Prints JSON to stdout."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import gc, json, platform, statistics, time, tracemalloc
from dataclasses import asdict
from itertools import product
from prototypes.information import advise,screen
from prototypes.receipt import quote_context
from prototypes.feedback import seal
from prototypes.paired import summarize,lower_cost_bound
from tests.test_dev import OK, DATA, sample_rows
from tests.information_oracle import all_policies, generated

def require(test):
    if not test:
        raise RuntimeError('contradiction between DEV algorithms')

def bench(fn,args,count=4):
    # Pre-built inputs; excludes IO, interpreter startup and import. No model.
    for a in args[:3]: fn(*a)
    samples=[]
    for _ in range(count):
        clock=time.perf_counter_ns()
        cpu=time.process_time_ns()
        for a in args: fn(*a)
        samples.append(((time.process_time_ns()-cpu)/len(args),
                        (time.perf_counter_ns()-clock)/len(args)))
    gc.collect()
    tracemalloc.start()
    for a in args: fn(*a)
    peak=tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    return {'inputs':len(args),'runs':count,'cpu_median_ns_per_input':round(statistics.median(x[0] for x in samples)),
            'wall_median_ns_per_input':round(statistics.median(x[1] for x in samples)),
            'wall_range_ns_per_input':[round(f(x[1] for x in samples)) for f in (min,max)],
            'tracemalloc_peak_batch_bytes':peak}

def cases():
    cases=list(generated())
    scores=[]
    stats={'n':len(cases),'one_over_zero':0,'two_over_one':0,'myopic_miss':0,'screen_skips':0,
           'screen_wrong_value':0,'delta_sum_01':0,'delta_sum_12':0,'screen_expands_without_gain':0}
    for i,args in enumerate(cases):
        actual=[advise(*args,**OK,depth=d) for d in range(3)]
        v=[r['guarantee'] for r in actual]
        require(v==[all_policies(*args,d) for d in range(3)])
        bound=screen(*args,**OK)
        stats['one_over_zero']+=int(v[1]>v[0])
        stats['two_over_one']+=int(v[2]>v[1])
        stats['delta_sum_01']+=v[1]-v[0]
        stats['delta_sum_12']+=v[2]-v[1]
        stats['myopic_miss']+=int(v[2]>v[1]==v[0])
        stats['screen_skips']+=int(bound['depth_evaluated']==1)
        stats['screen_expands_without_gain']+=int(bound['depth_evaluated']==2 and v[2]==v[1])
        stats['screen_wrong_value']+=int(bound['guarantee']!=v[2])
        scores.append({'index':i,'input':args,'guarantees':v,'nodes':[r['nodes'] for r in actual],
                       'depth_screen':bound['depth_evaluated'],'screen_value':bound['guarantee']})
    require(stats['screen_wrong_value']==0)
    return cases,scores,stats

def sensitivity():
    # Exhaustive designed family: XOR interactions. Perturb one of eight bit cells
    # or none. Test fees 0..4 and 0..4. No fit or sample-frequency claim.
    pay,signals,_,_=DATA['synergy']
    counters={}
    for pos in range(-1,8):
        for i,j in product(range(5),repeat=2):
            mask=tuple((tuple('?' if 4*k+w==pos else z for w,z in enumerate(sig)),(i,j)[k])
                       for k,(sig,_) in enumerate(signals))
            args=(pay,mask,8,0)
            a=advise(*args,**OK,depth=1)
            b=screen(*args,**OK)
            c=all_policies(*args,2)
            require(b['guarantee']==c)
            bucket=counters.setdefault('complete' if pos<0 else 'one_uncertain_cell',
                                       {'n':0,'strict_increment':0,'depth_skipped':0})
            bucket['n']+=1
            bucket['strict_increment']+=int(c>a['guarantee'])
            bucket['depth_skipped']+=int(b['depth_evaluated']==1)
    return counters

def run():
    tables,rows,stats=cases()
    sim=sample_rows()
    times=json.loads((Path(__file__).resolve().parent/'evidence'/'replay.json').read_text())['archive_only']
    clock=round(times['wall_s']*10**9)
    bounds=[]
    for req in times['requests']:
        extra=round(req['wall_s']*10**9)
        bounds.append({'hypothetical_extra_s':req['wall_s'],
                       'break_even_ceiling_with_perfect_candidate':clock/(clock+extra),
                       'if_8_of_10_baseline':lower_cost_bound(8,10,10*clock,10*(clock+extra))})
    bench_values={}
    for d in (0,1,2):
        bench_values[str(d)]=bench(lambda *a:advise(*a,depth=d,**OK),tables)
    bench_values['screen']=bench(lambda *a:screen(*a,**OK),tables)
    extreme=(tuple(tuple(int(i==j)*10 for j in range(12)) for i in range(12)),
             tuple((tuple((w>>s)&1 for w in range(12)),1) for s in range(4))+
             ((tuple(w%3==0 and 1 or 0 for w in range(12)),1),(tuple((w//3)%2 for w in range(12)),1)),2,0)
    bench_values['shape12_12_6']=bench(lambda *a:advise(*a,depth=2,**OK),[extreme]*12)
    text="abc\n"*260000+"not release is approved"
    bench_values['quote_1040023_bytes']=bench(quote_context,[(text,'release is approved')]*20)
    frontier_rows={f'X{i}':(1,i,tuple('X'+str(j) for j in range(i)),True,True,False) for i in range(64)}
    bench_values['seal_dense64']=bench(seal,[(frontier_rows,20,'v1')]*10)
    sample_expected=[f'd{i}' for i in range(6)]
    result=dict(scope="ASTRA_SYNTHETIC_DEV_ONLY",python=platform.python_version(),machine=platform.machine(),
                system=platform.system(),seed=271828,metrics=stats,designed_variants=sensitivity(),
                named={name:[advise(*args,depth=d,**OK) for d in range(3)] for name,args in DATA.items()},
                benchmark=bench_values,generated=rows,simulated_pairs=[asdict(x) for x in sim],
                simulated_example_only=summarize(sim,'E',expected=sample_expected),
                historical_counterfactuals=bounds)
    print(json.dumps(result,sort_keys=True,allow_nan=False,indent=2))

if __name__=='__main__':
    run()
