"""Exact M02 adapter + real HTTPX; caller trust and SDK lifecycle are fixtures."""
from dataclasses import dataclass, replace
from hashlib import sha256
import gzip, json, os, sys, unittest
from pathlib import Path
import httpx
from m02_feedback_exchange import capture_request, bind_feedback_exchange, IDENTITY
from response_receipt import retain_send_receipt, bind_with_send_receipt

ROOT=Path(__file__).parent
for name,pin in [('m02_feedback_exchange.py','1835740aaa19a6f4f6452e155aa8301b5d6da972'),
                 ('m02_native_response.py','8564f7df04477ea42a623f1316e2ffe04da4de4f')]:
    from hashlib import sha1
    raw=(ROOT/name).read_bytes()
    assert sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()==pin
URL='https://fixture.invalid/v1/chat/completions'
MODEL='jarvis-qwen35-4b'
RAW=b'{"model":"jarvis-qwen35-4b","messages":[{"role":"user","content":"fixture"}],"stream":false}'
ENTITY=b'{"object":"chat.completion","model":"jarvis-qwen35-4b","choices":[{"index":0,"finish_reason":"stop","message":{"role":"assistant","content":"synthetic answer"}}]}'

def digest(raw):return sha256(raw).hexdigest()

@dataclass(frozen=True)
class Attempt:
    # Declared controller fixture with the exact existing field contract.
    mission:str
    run:str
    attempt:str
    arm:str
    scope:str
    turn:int
    prompt_sha256:str
    response_sha256:str

EXPECTED=Attempt('fixture-mission','fixture-run','fixture-attempt','B','a'*64,0,digest(RAW),digest(b'synthetic answer'))
IDENT=tuple(getattr(EXPECTED,k) for k in IDENTITY)

def valid(a):return type(a) is Attempt

class CountedStream(httpx.SyncByteStream):
    def __init__(self,data):self.data=data;self.reads=0;self.closes=0
    def __iter__(self):self.reads+=1;yield self.data
    def close(self):self.closes+=1

class TestReceipt(unittest.TestCase):
    def exchange(self,*,stream=False,compressed=False,status=200,expected_pin=None):
        sent=[]; payload=CountedStream(gzip.compress(ENTITY) if compressed else ENTITY)
        def handler(req):
            sent.append(req)
            return httpx.Response(status,stream=payload,headers={'content-encoding':'gzip'} if compressed else {})
        observed=[]
        # A separate request observation supplies the existing pair contract.
        # Its authority is not asserted here. No new transport callback needed.
        def observe_request(req):observed.append(capture_request(req,IDENT))
        c=httpx.Client(transport=httpx.MockTransport(handler),event_hooks={'request':[observe_request]})
        self.addCleanup(c.close)
        req=c.build_request('POST',URL,content=RAW,headers={'content-type':'application/json','authorization':'Bearer synthetic-only'})
        pre=capture_request(req,IDENT)
        res=c.send(req,stream=stream)
        self.addCleanup(res.close)
        receipt=retain_send_receipt(pre,res,expected_url=URL,expected_request_sha256=digest(RAW) if expected_pin is None else expected_pin)
        self.assertEqual(len(sent),1);self.assertEqual(len(observed),1)
        return observed[0],res,receipt,payload
    def bind(self,cap,res,receipt,expected=EXPECTED,**kw):
        opts=dict(expected_url=URL,model=MODEL,well_formed=valid,allowed=True,dispatched=0);opts.update(kw)
        return bind_with_send_receipt(cap,res,receipt,expected,**opts)
    def test_single_actual_send_before_later_evaluator(self):
        cap,res,receipt,payload=self.exchange()
        self.assertIsNotNone(receipt);self.assertIs(receipt.request,cap.request);self.assertIs(receipt.response,res)
        self.assertEqual(receipt.envelope_sha256,digest(ENTITY));self.assertEqual(self.bind(cap,res,receipt)['status'],'BOUND')
        self.assertEqual((payload.reads,payload.closes),(1,1))
        for secret in ('fixture-mission','fixture.invalid','synthetic-only','synthetic answer',digest(ENTITY)):
            self.assertNotIn(secret,repr(receipt))
        print('ONE_POST ONE_READ ONE_CLOSE BEFORE_LATER_BIND',flush=True)
    def test_same_semantic_text_mutated_bytes_reject(self):
        cap,res,receipt,_=self.exchange()
        res._content=ENTITY+b' '
        # A pin minted by the later evaluator itself would incorrectly accept.
        old=bind_feedback_exchange(cap,res,EXPECTED,expected_url=URL,expected_envelope_sha256=digest(res.content),model=MODEL,well_formed=valid,allowed=True,dispatched=0)
        self.assertEqual(old['status'],'BOUND')
        self.assertEqual(self.bind(cap,res,receipt)['status'],'ENVELOPE_PIN_DRIFT')
        print('SELF_PIN_CONTRAST old=BOUND retained=ENVELOPE_PIN_DRIFT',flush=True)
    def test_same_bytes_different_response_and_request(self):
        cap,res,receipt,_=self.exchange()
        fake=httpx.Response(200,content=ENTITY,request=cap.request)
        self.assertEqual(self.bind(cap,fake,receipt)['status'],'SEND_RECEIPT_DRIFT')
        another,other,_,_=self.exchange()
        self.assertEqual(self.bind(another,other,receipt)['status'],'SEND_RECEIPT_DRIFT')
    def test_external_expected_and_stop_preserved(self):
        cap,res,receipt,_=self.exchange()
        self.assertEqual(self.bind(cap,res,None)['status'],'UNBOUND_SEND_RECEIPT')
        self.assertEqual(self.bind(cap,res,receipt,replace(EXPECTED,attempt='other'))['status'],'SEND_RECEIPT_DRIFT')
        self.assertEqual(self.bind(cap,res,receipt,replace(EXPECTED,response_sha256='0'*64))['status'],'RESPONSE_PIN_DRIFT')
        self.assertEqual(self.bind(cap,res,receipt,allowed=False)['status'],'STOP')
        self.assertEqual(self.bind(cap,res,receipt,dispatched=1)['status'],'UNBOUND_SEND_RECEIPT')
    def test_no_read_or_close_on_unbuffered_stream(self):
        cap,res,receipt,payload=self.exchange(stream=True)
        self.assertIsNone(receipt);self.assertFalse(res.is_closed);self.assertEqual((payload.reads,payload.closes),(0,0))
        self.assertEqual(self.bind(cap,res,receipt)['status'],'UNBOUND_SEND_RECEIPT')
    def test_missing_independent_request_pin_and_http_failure(self):
        for opts in ({'expected_pin':'0'*64},{'status':503}):
            cap,res,receipt,_=self.exchange(**opts);self.assertIsNone(receipt)
    def test_decoded_entity_not_compressed_wire(self):
        cap,res,receipt,payload=self.exchange(compressed=True)
        self.assertEqual(receipt.envelope_sha256,digest(ENTITY));self.assertNotEqual(receipt.envelope_sha256,digest(payload.data))
        self.assertEqual(self.bind(cap,res,receipt)['status'],'BOUND')
    def test_mutated_pre_send_capture_and_response_history(self):
        cap,res,receipt,_=self.exchange()
        self.assertIsNone(retain_send_receipt(replace(cap,body=RAW+b' '),res,expected_url=URL,expected_request_sha256=digest(RAW)))
        res.history=[httpx.Response(302,request=cap.request)]
        self.assertIsNone(retain_send_receipt(cap,res,expected_url=URL,expected_request_sha256=digest(RAW)))
        self.assertEqual(self.bind(cap,res,receipt)['status'],'EXCHANGE_DRIFT')
    def test_response_status_drift(self):
        cap,res,receipt,_=self.exchange();res.status_code=201
        self.assertEqual(self.bind(cap,res,receipt)['status'],'SEND_RECEIPT_DRIFT')

if __name__=='__main__':
    print('PID',os.getpid(),'PYTHON',sys.version.split()[0],'HTTPX',httpx.__version__,flush=True)
    unittest.main(verbosity=2)
