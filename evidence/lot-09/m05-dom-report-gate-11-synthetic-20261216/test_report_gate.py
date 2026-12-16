import copy
import hashlib

HISTORICAL = '''DOM_TITLES={
 "renders the reported M04 summary, exact proof on demand and UNKNOWN on observed raw states",
 "clears immediately on refresh and does not restore an older response after 401",
 "clears on pagehide, rejects late data, and does not refetch after logout submission",
 "refuses to present inconsistent reported counts, even though transport returned 200",
 "preserves disclosure preference only for a continuous successful read of the same proof",
 "does not reopen changed decoded proof under identical advertised pins",
 "keeps reported summary but hides raw detail containing unrecognized evaluator-only fields",
 "consults without WebCrypto, but does not restore an earlier raw detail automatically",
}

def dom_report_ok(report, expected_file):
 if not isinstance(report,dict) or report.get("success") is not True:return False
 for key,value in (("numTotalTests",8),("numPassedTests",8),("numFailedTests",0),("numPendingTests",0),("numTodoTests",0)):
  if type(report.get(key)) is not int or report[key]!=value:return False
 files=report.get("testResults")
 if not isinstance(files,list) or len(files)!=1 or not isinstance(files[0],dict):return False
 f=files[0]
 if f.get("name")!=str(expected_file) or f.get("status")!="passed":return False
 cases=f.get("assertionResults")
 if not isinstance(cases,list) or len(cases)!=8:return False
 if not all(isinstance(x,dict) and x.get("status")=="passed" and isinstance(x.get("title"),str) for x in cases):return False
 return {x["title"] for x in cases}==DOM_TITLES
'''
ADDITIONAL = (
 'keeps the summary but hides raw detail when a search has an unrecognized evaluator-only field',
 'keeps the summary but hides raw detail when a match has an unrecognized evaluator-only field',
 'distinguishes the browser network hint from actual source availability',
)
CANDIDATE = HISTORICAL.replace('\n}\n', ''.join('\n '+repr(t)+',' for t in ADDITIONAL)+'\n}\n', 1).replace('Tests",8)', 'Tests",11)').replace('len(cases)!=8', 'len(cases)!=11')
old, new = {}, {}
exec(compile(HISTORICAL, '<historical-slice>', 'exec'), old)
exec(compile(CANDIDATE, '<candidate-slice>', 'exec'), new)
assert len(old['DOM_TITLES']) == 8 and len(new['DOM_TITLES']) == 11
FILE = '/fixture/src/app/shell/m05-consultation-view.test.tsx'
def report(titles):
 return dict(success=True,numTotalTests=len(titles),numPassedTests=len(titles),numFailedTests=0,numPendingTests=0,numTodoTests=0,testResults=[dict(name=FILE,status='passed',assertionResults=[dict(title=t,status='passed') for t in sorted(titles)])])
def check(name, validator, payload, expected):
 actual=validator(payload, FILE)
 assert actual is expected, (name,actual,expected)
 print('PASS', name)
a,b=report(old['DOM_TITLES']),report(new['DOM_TITLES'])
check('historical-8',old['dom_report_ok'],a,True)
check('historical-rejects-11',old['dom_report_ok'],b,False)
check('candidate-11',new['dom_report_ok'],b,True)
check('candidate-rejects-8',new['dom_report_ok'],a,False)
for name, mutate, expected in (
 ('reordered',lambda r:r['testResults'][0]['assertionResults'].reverse(),True),
 ('duplicate-title',lambda r:r['testResults'][0]['assertionResults'].__setitem__(0,r['testResults'][0]['assertionResults'][1]),False),
 ('foreign-title',lambda r:r['testResults'][0]['assertionResults'][0].update(title='foreign'),False),
 ('missing-case',lambda r:r['testResults'][0]['assertionResults'].pop(),False),
 ('extra-case',lambda r:r['testResults'][0]['assertionResults'].append(dict(title='extra',status='passed')),False),
 ('wrong-file',lambda r:r['testResults'][0].update(name=FILE+'.other'),False),
 ('extra-file',lambda r:r['testResults'].append(r['testResults'][0]),False),
 ('failed-file',lambda r:r['testResults'][0].update(status='failed'),False),
 ('skipped-case',lambda r:r['testResults'][0]['assertionResults'][0].update(status='skipped'),False),
 ('bad-count',lambda r:r.update(numPassedTests=10),False),
 ('boolean-zero',lambda r:r.update(numFailedTests=False),False),
 ('missing-count',lambda r:r.pop('numTodoTests'),False),
 ('false-success',lambda r:r.update(success=False),False),
 ('pending',lambda r:r.update(numPendingTests=1),False),
):
 c=copy.deepcopy(b);mutate(c);check(name,new['dom_report_ok'],c,expected)
for name, source in [('historical',HISTORICAL),('candidate',CANDIDATE)]:
 data=source.encode();print(name,'git-blob',hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest(),'sha256',hashlib.sha256(data).hexdigest())
print('PASS 18/18 synthetic report assertions; no stage or DOM executed')
