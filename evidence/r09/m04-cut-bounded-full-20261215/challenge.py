# Reuse fixture definitions and exact verifier loader, not timing campaign.
from pathlib import Path
source=Path('full.py').read_text();prefix=source.split("profiles={'no_hits':",1)[0];exec(compile(prefix,'full_setup_only','exec'))
D=16384
checked=0;single_accepted=0
for k in (2,3,4,16,31,61):
    for qs in (['A','C'],['C','A']):
        g,args,row=produce('x'*(k*D-5)+'\nAB\nCD\n'+'x'*100,qs)
        assert a(g,args,row)==b(g,args,row)
        hits={s['query']:s['matches'][0] for s in row['searches']}
        assert hits['A']['pages']==[k-1] and hits['C']['pages']==[k-1,k]
        hits['A']['pages']=[k-1,k]
        # Individually possible, jointly impossible. Exact unchanged constrain must still refuse both arms.
        for s in row['searches']:
            single={key:value for key,value in row.items() if key!='searches'};single['search']=s
            aa={'path':args['path'],'commit':args['commit'],'find':s['query']}
            assert a(g,aa,single)==b(g,aa,single);single_accepted+=1
        for fn in (a,b):
            try:fn(g,args,row)
            except Refusal as e:assert str(e)=='DOCUMENT_PROJECTION_INVALID'
            else:raise AssertionError(('accepted contradictory cuts',k,qs))
        checked+=1
print('PASS common cut contradiction',checked,'individually possible',single_accepted,'PID',__import__('os').getpid())
