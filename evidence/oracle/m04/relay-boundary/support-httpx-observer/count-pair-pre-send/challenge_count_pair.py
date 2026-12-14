"""DEV composition witness only; no model, native caller or authority."""
import hashlib,json,re,subprocess,sys,types,unittest
from pathlib import Path
import httpx
PINS={'m01_excerpt.py':'0e5afc06effcd850b40e60784ff4f9c6f6d70359','m02_excerpt.py':'51bfee3f0e3b2e6f3ecac148984e2b646788be58'}
for p,h in PINS.items():
    if subprocess.check_output(['git','hash-object',p],text=True).strip()!=h:
        raise RuntimeError('SOURCE_DRIFT')
print('PINS=2/2',sys.version.split()[0],httpx.__version__,flush=True)
ns={'hashlib':hashlib,'json':json,'re':re,'MAX_CHAT_BYTES':4*1024*1024}
exec(compile(Path('m01_excerpt.py').read_bytes(),'m01_excerpt.py','exec'),ns)
pin=ns['pin_observed_chat_count_body']
def unused(*a,**kw):raise AssertionError('response parser not in scope')
stub=types.ModuleType('m02_native_response')
for name in ('completion_text','_pairs','_finite','_constant'):setattr(stub,name,unused)
sys.modules['m02_native_response']=stub
from m02_excerpt import capture_request
COUNT='https://fixture.invalid/v1/chat/completions/input_tokens'
INFER='https://fixture.invalid/v1/chat/completions'
def sha(raw):return hashlib.sha256(raw).hexdigest()
def canon(b):return json.dumps(b,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def identity(turn=0):return ('mission','run','attempt','E',sha(b'scope'),turn)
def body(long=False):
    return {'model':'fixture','messages':[{'role':'user','content':'long' if long else 'short'}], 'max_tokens':100,'stream':False,'tools':[],'tool_choice':'none'}
def need(ok,reason):
    if not ok:raise ValueError(reason)
# Only a fixture-side illustration of a caller-owned association. Not product code.
def paired_count(cap,response,expected_id,expected_canonical):
    need(cap.identity==expected_id,'COUNT_IDENTITY')
    need(response.request is cap.request and cap.url==COUNT and
         str(cap.request.url)==COUNT and cap.request.method=='POST' and
         cap.request.content==cap.body and not response.history,'COUNT_PAIR')
    need(response.status_code==200 and response.is_closed and response.is_stream_consumed,'COUNT_RESPONSE')
    obj=response.json()
    need(type(obj) is dict and obj.get('object')=='response.input_tokens' and
         type(obj.get('input_tokens')) is int and obj['input_tokens']>0,'COUNT_SHAPE')
    return pin(cap.body,expected_body_sha256=expected_canonical),obj['input_tokens']
class Fixture:
    def __init__(self):
        self.observed=[];self.override=None
        self.client=httpx.Client(transport=httpx.MockTransport(self.serve))
    def serve(self,req):
        self.observed.append((str(req.url),req.content))
        if str(req.url)==COUNT:
            if self.override is not None:
                status,value=self.override
            else:
                status,value=200,950 if json.loads(req.content)['messages'][-1]['content']=='long' else 100
            return httpx.Response(status,json={'object':'response.input_tokens','input_tokens':value})
        if str(req.url)==INFER:return httpx.Response(200,json={'fixture':True})
        raise AssertionError('unexpected destination')
    def count(self,b,turn=0):
        req=httpx.Request('POST',COUNT,content=canon(b))
        cap=capture_request(req,identity(turn))
        return cap,self.client.send(req,follow_redirects=False)
    def preflight_then_mock_send(self,b,cap,response,expected_id,expected_canonical,raw=None):
        p,n=paired_count(cap,response,expected_id,expected_canonical)
        req=httpx.Request('POST',INFER,content=canon(b) if raw is None else raw)
        final=capture_request(req,expected_id)
        need(final.url==INFER and sha(final.body)==p['wire_body_sha256'],'FINAL_RAW_PIN')
        need(1000-n-100-10>0,'FIXTURE_BUDGET')
        return self.client.send(req,follow_redirects=False)
    def calls(self,url):return sum(u==url for u,_ in self.observed)
class CountPair(unittest.TestCase):
    def setUp(self):self.f=Fixture();self.addCleanup(self.f.client.close)
    def test_nominal(self):
        b=body();cap,r=self.f.count(b)
        self.assertEqual(self.f.preflight_then_mock_send(b,cap,r,identity(),sha(canon(b))).status_code,200)
        self.assertEqual((self.f.calls(COUNT),self.f.calls(INFER)),(1,1))
        print('NOMINAL 1 count + 1 mock inference')
    def test_swapped_count_different_body(self):
        a,ra=self.f.count(body());b,rb=self.f.count(body(True))
        # Raw pin itself is valid for long, but using short count would allow it.
        self.assertEqual(pin(b.body,expected_body_sha256=sha(canon(body(True))))['qualified'],False)
        self.assertGreater(1000-ra.json()['input_tokens']-110,0)
        self.assertLessEqual(1000-rb.json()['input_tokens']-110,0)
        with self.assertRaisesRegex(ValueError,'COUNT_PAIR'):
            self.f.preflight_then_mock_send(body(True),b,ra,identity(),sha(canon(body(True))))
        with self.assertRaisesRegex(ValueError,'FIXTURE_BUDGET'):
            self.f.preflight_then_mock_send(body(True),b,rb,identity(),sha(canon(body(True))))
        self.assertEqual(self.f.calls(INFER),0)
        print('SWAP short=100 long=950; false-fit contrast; zero mock inference')
    def test_same_bytes_different_count_request(self):
        b=body();a,ra=self.f.count(b);c,rc=self.f.count(b)
        self.assertEqual(a.body,c.body);self.assertIsNot(a.request,c.request)
        with self.assertRaisesRegex(ValueError,'COUNT_PAIR'):
            self.f.preflight_then_mock_send(b,c,ra,identity(),sha(canon(b)))
        self.assertEqual(self.f.calls(INFER),0)
        print('SAME_BODY different request object refused')
    def test_cross_turn(self):
        b=body();cap,r=self.f.count(b,turn=0)
        with self.assertRaisesRegex(ValueError,'COUNT_IDENTITY'):
            self.f.preflight_then_mock_send(b,cap,r,identity(1),sha(canon(b)))
        self.assertEqual(self.f.calls(INFER),0)
        print('CROSS_TURN refused before send')
    def test_final_wire_changed(self):
        b=body();cap,r=self.f.count(b)
        raw=json.dumps(b,ensure_ascii=False,indent=2).encode()
        self.assertEqual(json.loads(raw),json.loads(cap.body))
        with self.assertRaisesRegex(ValueError,'FINAL_RAW_PIN'):
            self.f.preflight_then_mock_send(b,cap,r,identity(),sha(canon(b)),raw=raw)
        self.assertEqual(self.f.calls(INFER),0)
        print('RAW_DRIFT equal JSON refused before send')
    def test_http_and_count_shape(self):
        b=body()
        for status,value,reason in [(503,100,'COUNT_RESPONSE'),(200,True,'COUNT_SHAPE')]:
            self.f.override=(status,value);cap,r=self.f.count(b)
            with self.assertRaisesRegex(ValueError,reason):
                self.f.preflight_then_mock_send(b,cap,r,identity(),sha(canon(b)))
        self.assertEqual(self.f.calls(INFER),0)
        print('HTTP503 and bool count refused')
    def test_same_object_retry_limitation(self):
        # Challenge: identical request object is reused. Pair alone cannot prove
        # a unique original count return. No mock inference is sent in this case.
        b=body();cap,first=self.f.count(b)
        self.f.override=(200,950)
        second=self.f.client.send(cap.request,follow_redirects=False)
        a=paired_count(cap,first,identity(),sha(canon(b)))
        z=paired_count(cap,second,identity(),sha(canon(b)))
        self.assertEqual(a[0],z[0]);self.assertEqual((a[1],z[1]),(100,950))
        self.assertEqual((self.f.calls(COUNT),self.f.calls(INFER)),(2,0))
        print('LIMIT same request object sent twice: two count values accepted by pair check; original-return uniqueness external')
if __name__=='__main__':unittest.main(verbosity=2)
