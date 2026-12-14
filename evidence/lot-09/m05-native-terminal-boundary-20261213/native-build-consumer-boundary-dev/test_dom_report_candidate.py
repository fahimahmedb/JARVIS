"""Synthetic report objects only. Never executes Vitest or the R3 builder."""
import copy, json, os, time, unittest
from dom_report_candidate import DOM_TITLES, dom_report_ok
from historical_dom_guard import DOM_TITLES as OLD_TITLES

PATH='/synthetic/src/app/shell/m05-consultation-view.test.tsx'
def report(titles=sorted(DOM_TITLES)):
    n=len(titles)
    return dict(success=True,numTotalTests=n,numPassedTests=n,numFailedTests=0,numPendingTests=0,numTodoTests=0,testResults=[dict(name=PATH,status='passed',assertionResults=[dict(title=t,status='passed') for t in titles])])

class StrictReport(unittest.TestCase):
    def test_exact_eight(self): self.assertTrue(dom_report_ok(report(),PATH))
    def test_order_does_not_change_exact_set(self): self.assertTrue(dom_report_ok(report(list(reversed(sorted(DOM_TITLES)))),PATH))
    def test_historical_three_rejected(self): self.assertFalse(dom_report_ok(report(sorted(OLD_TITLES)),PATH))
    def test_partial_seven_rejected(self): self.assertFalse(dom_report_ok(report(sorted(DOM_TITLES)[:-1]),PATH))
    def test_extra_case_rejected(self): self.assertFalse(dom_report_ok(report(sorted(DOM_TITLES)+['unexpected']),PATH))
    def test_duplicate_case_rejected(self): self.assertFalse(dom_report_ok(report(sorted(DOM_TITLES)[:-1]+[sorted(DOM_TITLES)[0]]),PATH))
    def test_renamed_case_rejected(self): self.assertFalse(dom_report_ok(report(sorted(DOM_TITLES)[:-1]+['renamed']),PATH))
    def test_wrong_file_rejected(self):
        r=report();r['testResults'][0]['name']=PATH+'.other';self.assertFalse(dom_report_ok(r,PATH))
    def test_multiple_files_rejected(self):
        r=report();r['testResults'].append(copy.deepcopy(r['testResults'][0]));self.assertFalse(dom_report_ok(r,PATH))
    def test_wrong_count_type_rejected(self):
        for k,v in [('numPassedTests',True),('numTotalTests','8'),('numFailedTests',False),('numPendingTests',0.0),('numTodoTests',None)]:
            with self.subTest(k=k):
                r=report();r[k]=v;self.assertFalse(dom_report_ok(r,PATH))
    def test_wrong_status_rejected(self):
        for v in ['failed','pending','todo','skipped']:
            with self.subTest(status=v):
                r=report();r['testResults'][0]['assertionResults'][0]['status']=v;self.assertFalse(dom_report_ok(r,PATH))
        r=report();r['testResults'][0]['status']='failed';self.assertFalse(dom_report_ok(r,PATH))
    def test_failure_pending_todo_and_bad_envelope_rejected(self):
        for k,v in [('success',False),('success',1),('numFailedTests',1),('numPendingTests',1),('numTodoTests',1)]:
            with self.subTest(k=k):
                r=report();r[k]=v;self.assertFalse(dom_report_ok(r,PATH))
        for r in [None,[],{}, {'success':True}]:self.assertFalse(dom_report_ok(r,PATH))

if __name__=='__main__':
    print(json.dumps({'pid':os.getpid(),'utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'expected_title_count':len(DOM_TITLES),'native_tests_executed':0}),flush=True)
    unittest.main(verbosity=2)
