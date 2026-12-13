"""Counterfactual only. All optima below are transparent, by inspection.
This is a test of identity binding, not a second solver or model benchmark."""
from itertools import permutations
from prototypes.feedback import assess,seal

def exercise(fn):
    rows={'X':(1,1,(),True,True,False),'Y':(1,6,('X',),True,True,False),
          'Z':(1,5,(),True,True,False)}
    # Budget one: Z=5. Budget two: XY=7 beats XZ=6. Only X unlocks Y.
    ref1=(seal(rows,1,'v1'),5)
    ref2=(seal(rows,2,'v1'),7)
    stale=fn(rows,2,5,['Z'])
    fixed=assess(fn,rows,2,'v1',ref1,['Z'])
    current=assess(fn,rows,2,'v1',ref2,['Z'])
    bad_same_id=assess(fn,rows,2,'v1',(ref2[0],5),['Z'])
    if [v['status'] for v in (stale,fixed,current,bad_same_id)]!=['ACCEPT','UNKNOWN','REVISE','ACCEPT']:
        raise ValueError('stale or same-id control')
    count=0
    for n in range(4):
        for tup in permutations(rows,n):
            plan=list(tup)
            for budget,ref,sol in ((1,ref1,['Z']),(2,ref2,['X','Y'])):
                orig=fn(rows,budget,ref[1],plan)
                now=assess(fn,rows,budget,'v1',ref,plan)
                old=assess(fn,rows,budget,'v1',ref1 if budget==2 else ref2,plan)
                if now!=orig or (now['status']=='ACCEPT')!=(plan==sol) or old['status']!='UNKNOWN':
                    raise ValueError('paired control')
                count+=1
    return dict(case='budget 1 to 2, stale optimum 5, proposal Z, true optimum 7',
                without_binding=stale,with_binding=fixed,with_fresh_oracle=current,
                deliberate_wrong_optimum_same_identity=bad_same_id,
                same_scope_cases=count,stale_scope_abstentions=count,
                inference=False,operational_defect_proved=False)
