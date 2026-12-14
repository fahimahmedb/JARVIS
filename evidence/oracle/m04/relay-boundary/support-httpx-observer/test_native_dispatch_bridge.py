"""Exact Hermes dispatcher + header helper + bypass branch; SDK doubles/HTTPX MockTransport."""
import hashlib, json, os, pathlib, subprocess, sys, unittest
from types import SimpleNamespace
import httpx
from dispatch_observer import dispatch_with_observation
from native_dispatch_excerpt import _dispatch_nonstreaming_api_request

URL="http://127.0.0.1:8080/v1/chat/completions"
KW={"model":"fixture","messages":[{"role":"user","content":"synthetic"}]}

def check_pins():
    full={"exchange_capture.py":"497adf4b73ad20d3642852bb8eac51aceecca74b","chat_completion_headers.py":"7bf461aac85dafe9b743c96157568a451cd95cf9"}
    for path,expected in full.items():
        actual=subprocess.check_output(["git","hash-object",path],text=True).strip()
        assert actual==expected,(path,actual)
        print("PIN_FULL",path,actual,flush=True)
    for path,start,expected in [("native_dispatch_excerpt.py","def _dispatch_nonstreaming_api_request",(2402,"edc4630a")),("sdk_bypass_excerpt.py","def bypass_chat_sdk_request_transform",(756,"f285c1f6"))]:
        s=pathlib.Path(path).read_text(); s=s[s.index(start):]; h=2166136261
        for c in s: h=((h^ord(c))*16777619)&0xffffffff
        actual=(len(s),f"{h:x}");assert actual==expected,(path,actual)
        print("PIN_EXTRACT_CODEPOINTS",path,*actual,flush=True)

class SDKCompletionDouble:
    def __init__(self,http,result):
        self.http=http; self.result=result; self.calls=[]
    def create(self,**kwargs):
        self.calls.append(kwargs)
        response=self.http.post(URL,json=kwargs)
        response.raise_for_status()
        return self.result

class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.requests=[]; self.factory_calls=[]; self.status=200
        self.http=httpx.Client(transport=httpx.MockTransport(self.handle),trust_env=False)
        self.addCleanup(self.http.close)
        self.result=object(); self.completions=SDKCompletionDouble(self.http,self.result)
        self.sdk=SimpleNamespace(_client=self.http,chat=SimpleNamespace(completions=self.completions))
        self.agent=SimpleNamespace(api_mode="chat_completions",provider="custom")
        self.original_hooks={k:list(v) for k,v in self.http.event_hooks.items()}

    def handle(self,request):
        self.requests.append(request.content)
        return httpx.Response(self.status,json={"fixture":True})

    def factory(self,*args,**kwargs):
        self.factory_calls.append((args,kwargs)); return self.sdk

    def call(self,**options):
        opts=dict(make_client=self.factory,endpoint=URL,dedicated=True);opts.update(options)
        return dispatch_with_observation(_dispatch_nonstreaming_api_request,self.agent,KW,**opts)

    def detached(self):
        self.assertEqual(self.http.event_hooks,self.original_hooks)
        self.assertFalse(self.http.is_closed)

    def test_exact_native_plain_path(self):
        result,capture=self.call()
        self.assertIs(result,self.result)
        self.assertEqual(self.factory_calls,[(('chat_completion_request',),{})])
        self.assertEqual(self.completions.calls,[KW]); self.assertEqual(len(self.requests),1)
        self.assertEqual(capture["status"],"OBSERVED_BUFFERED_REQUEST_AFTER_RESPONSE")
        self.assertEqual(capture["body"],self.requests[0]);self.assertEqual(json.loads(capture["body"]),KW)
        self.assertEqual(capture["body_sha256"],hashlib.sha256(self.requests[0]).hexdigest())
        self.assertNotIn("provenance_confirmed",capture);self.detached()

    def test_nonadmitted_client_preserves_existing_call(self):
        result,capture=self.call(dedicated=False)
        self.assertIs(result,self.result);self.assertEqual(capture["reason"],"NATIVE_REQUEST_CLIENT_UNBOUND")
        self.assertEqual(len(self.requests),1);self.detached()

    def test_wrong_expected_endpoint_does_not_change_route(self):
        result,capture=self.call(endpoint=URL+"/other/chat/completions")
        self.assertIs(result,self.result);self.assertEqual(capture["reason"],"UNSUPPORTED_REQUEST")
        self.assertEqual(len(self.requests),1);self.detached()

    def test_provider_facade_keeps_existing_direct_call(self):
        self.agent.provider="moa";self.agent.client=self.sdk
        result,capture=self.call()
        self.assertIs(result,self.result);self.assertEqual(self.factory_calls,[])
        self.assertEqual(capture["reason"],"NATIVE_REQUEST_CLIENT_UNBOUND")
        self.assertEqual(len(self.requests),1);self.detached()

    def test_other_native_modes_preserve_factory_signature(self):
        self.agent.api_mode="anthropic_messages"
        self.agent._anthropic_messages_create=lambda kwargs,client:self.result if client is self.sdk else None
        result,capture=self.call()
        self.assertIs(result,self.result);self.assertEqual(self.factory_calls,[(('anthropic_messages_request',),{"kind":"anthropic_messages"})])
        self.assertEqual(capture["reason"],"NATIVE_REQUEST_CLIENT_UNBOUND");self.assertEqual(self.requests,[]);self.detached()

    def test_factory_error_propagates_without_dispatch_retry(self):
        error=RuntimeError("fixture maker failure");called=[]
        def fail(*args,**kwargs): called.append((args,kwargs));raise error
        with self.assertRaises(RuntimeError) as caught: self.call(make_client=fail)
        self.assertIs(caught.exception,error);self.assertEqual(len(called),1)
        self.assertEqual(self.requests,[]);self.detached()

    def test_transport_status_exception_preserved_and_detached(self):
        self.status=503
        with self.assertRaises(httpx.HTTPStatusError): self.call()
        self.assertEqual(len(self.factory_calls),1);self.assertEqual(len(self.requests),1);self.detached()

    def test_unobservable_sdk_client_still_dispatches(self):
        self.sdk=SimpleNamespace(chat=self.sdk.chat)
        result,capture=self.call()
        self.assertIs(result,self.result);self.assertEqual(capture["reason"],"CLIENT_NOT_ADMITTED_FOR_OBSERVATION")
        self.assertEqual(len(self.requests),1);self.detached()

    def test_extra_factory_contrast_never_promotes_first_capture(self):
        # Not a Hermes path: adversarial caller contract contrast.
        def double(agent,kwargs,*,make_client):
            c=make_client("chat_completion_request");first=c.chat.completions.create(**kwargs)
            make_client("other")
            return first
        result,capture=dispatch_with_observation(double,self.agent,KW,make_client=self.factory,endpoint=URL,dedicated=True)
        self.assertIs(result,self.result);self.assertEqual(len(self.factory_calls),2)
        self.assertEqual(capture["reason"],"NATIVE_REQUEST_CLIENT_UNBOUND")
        self.assertNotIn("body",capture);self.assertEqual(len(self.requests),1);self.detached()

if __name__=="__main__":
    print("PRIMARY_PID",os.getpid(),"PYTHON",sys.version.split()[0],"HTTPX",httpx.__version__,flush=True)
    check_pins();unittest.main(verbosity=2)
