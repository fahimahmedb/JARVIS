import copy, json, os, pathlib, time
from historical_dom_guard import DOM_TITLES, dom_report_ok
p=pathlib.Path(__file__).with_name('historical_dom_guard.py')
raw=p.read_bytes(); h=2166136261
for b in raw:h=((h^b)*16777619)&0xffffffff
assert len(raw)==1079 and h==0x3afaaca7
TITLES=[
 'renders the reported M04 summary, exact proof on demand and UNKNOWN on observed raw states',
 'clears immediately on refresh and does not restore an older response after 401',
 'clears on pagehide, rejects late data, and does not refetch after logout submission',
 'refuses to present inconsistent reported counts, even though transport returned 200',
 'preserves disclosure preference only for a continuous successful read of the same proof',
 'does not reopen changed decoded proof under identical advertised pins',
 'keeps reported summary but hides raw detail containing unrecognized evaluator-only fields',
 'consults without WebCrypto, but does not restore an earlier raw detail automatically',
]
assert len(set(TITLES))==8
path='/synthetic/src/app/shell/m05-consultation-view.test.tsx'
def report(titles):
 return dict(success=True,numTotalTests=len(titles),numPassedTests=len(titles),numFailedTests=0,numPendingTests=0,numTodoTests=0,testResults=[dict(name=path,status='passed',assertionResults=[dict(title=t,status='passed') for t in titles])])
old=report(sorted(DOM_TITLES)); new=report(TITLES)
renamed=report(TITLES[:3]); bad=copy.deepcopy(old);bad['numPassedTests']=True
values={'historical_3_pass':dom_report_ok(old,path),'new_8_all_pass':dom_report_ok(new,path),'new_first_3_renamed':dom_report_ok(renamed,path),'bad_boolean_count':dom_report_ok(bad,path)}
assert values=={'historical_3_pass':True,'new_8_all_pass':False,'new_first_3_renamed':False,'bad_boolean_count':False}
old_bytes=4614+5497+5505;new_bytes=6942+8575+10212+6486;delta=new_bytes-old_bytes
assert delta==16599
print(json.dumps({'pid':os.getpid(),'utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'historical_guard_source':'6828ebfb04aeaa357bd1e08354575e70d7af5675','extract_bytes':len(raw),'extract_fnv32':f'{h:08x}','candidate_test_blob':'a4452a222d26c06fd872c612ddcd0a6cdaff4b94','synthetic_report_verdicts':values,'source_inventory_expected_only':[6747+1,81538600+delta],'source_byte_delta':delta,'native_tests_executed':0,'result':'PASS_SCOPE_HISTORICAL_GUARD_INCOMPATIBILITY_ONLY'},sort_keys=True))
