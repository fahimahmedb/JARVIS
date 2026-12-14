"""DEV reuse boundary and original-return-locality witness, not a new caller."""
import subprocess,sys,unittest
import httpx
from challenge_count_pair import Fixture,body,canon,sha,identity,COUNT,INFER,paired_count,need,capture_request
if subprocess.check_output(['git','hash-object','response_receipt.py'],text=True).strip()!='90c126eb1c1bc4a0b20c8adc89831101d8d04420':
    raise RuntimeError('SOURCE_DRIFT')
import m02_excerpt
# Only retain_send_receipt is tested. The unrelated post-response binder is a trap.
def unused(*a,**kw):raise AssertionError('binder not in scope')
m02_excerpt.bind_feedback_exchange=unused
sys.modules['m02_feedback_exchange']=m02_excerpt
from response_receipt import retain_send_receipt
print('RECEIPT_PIN=1/1',flush=True)
class OriginalReturn(unittest.TestCase):
    def setUp(self):self.f=Fixture();self.addCleanup(self.f.client.close)
    def test_existing_receipt_scope_is_not_count(self):
        b=body();cap,r=self.f.count(b)
        self.assertIsNone(retain_send_receipt(cap,r,expected_url=COUNT,expected_request_sha256=sha(canon(b))))
        self.assertEqual(self.f.calls(INFER),0)
        req=httpx.Request('POST',INFER,content=canon(b));c=capture_request(req,identity())
        response=self.f.client.send(req,follow_redirects=False)
        receipt=retain_send_receipt(c,response,expected_url=INFER,expected_request_sha256=sha(canon(b)))
        self.assertIsNotNone(receipt)
        self.assertIs(receipt.response,response)
        print('EXISTING RECEIPT count refused, inference positive control retained')
    def test_original_return_local_value_preserved(self):
        b=body(True);cap,original=self.f.count(b)
        # Consume original count return at trusted fixture boundary, before any
        # later observer can supply a response. Only scalar/raw pin retained.
        p,n=paired_count(cap,original,identity(),sha(canon(b)))
        retained=(p['wire_body_sha256'],n,identity())
        self.f.override=(200,100)
        later=self.f.client.send(cap.request,follow_redirects=False)
        self.assertEqual(paired_count(cap,later,identity(),sha(canon(b)))[1],100)
        self.assertEqual(retained[1],950)
        req=httpx.Request('POST',INFER,content=canon(b));final=capture_request(req,identity())
        self.assertEqual((sha(final.body),final.identity),(retained[0],retained[2]))
        with self.assertRaisesRegex(ValueError,'FIXTURE_BUDGET'):
            need(1000-retained[1]-100-10>0,'FIXTURE_BUDGET')
        self.assertEqual(self.f.calls(INFER),0)
        print('ORIGINAL 950 retained, later 100 not substituted; zero mock inference')
    def test_original_return_nominal(self):
        b=body();cap,original=self.f.count(b)
        p,n=paired_count(cap,original,identity(),sha(canon(b)))
        retained=(p['wire_body_sha256'],n,identity())
        req=httpx.Request('POST',INFER,content=canon(b));final=capture_request(req,identity())
        need((sha(final.body),final.identity)==(retained[0],retained[2]),'FINAL_PIN')
        need(1000-retained[1]-100-10>0,'FIXTURE_BUDGET')
        self.assertEqual(self.f.client.send(req,follow_redirects=False).status_code,200)
        self.assertEqual((self.f.calls(COUNT),self.f.calls(INFER)),(1,1))
        print('ORIGINAL nominal one count and one mock inference')
if __name__=='__main__':unittest.main(verbosity=2)
