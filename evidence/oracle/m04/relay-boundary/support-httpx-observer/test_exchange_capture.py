import hashlib
import json
import os
import sys
import threading
import unittest
from types import SimpleNamespace

import httpx
from exchange_capture import observe_one_http_exchange
from served_model import install_served_model_capture

URL = "http://127.0.0.1:8080/v1/chat/completions"
BODY = {"model": "synthetic", "messages": [{"role": "tool", "tool_call_id": "fixture", "content": "fixture exact"}]}

class ExchangeTests(unittest.TestCase):
    def setUp(self):
        self.seen = []
        self.status = 200
        self.client = httpx.Client(transport=httpx.MockTransport(self.handle), trust_env=False)
        self.agent = SimpleNamespace(last_served_model=None)
        self.sdk_double = SimpleNamespace(_client=self.client)
        install_served_model_capture(self.agent, self.sdk_double)
        self.addCleanup(self.client.close)

    def handle(self, request):
        self.seen.append(request.content)
        return httpx.Response(self.status, json={"fixture": True}, headers={"x-litellm-model-id":"synthetic-route"})

    def send(self, **kw):
        return self.client.post(URL, json=BODY, **kw)

    def scope(self):
        return observe_one_http_exchange(self.client, endpoint=URL, dedicated=True)

    def unknown(self, obs, reason=None):
        r = obs.take()
        self.assertEqual(r["status"], "UNKNOWN")
        if reason is not None:
            self.assertEqual(r["reason"], reason)
        self.assertNotIn("body", r)
        self.assertNotIn("body_sha256", r)

    def test_exact_capture_and_native_hook_preserved(self):
        before = {k:list(v) for k,v in self.client.event_hooks.items()}
        with self.scope() as obs:
            response = self.send()
            self.assertEqual(obs.take()["reason"], "SCOPE_OPEN")
        r = obs.take()
        self.assertEqual(r["status"], "OBSERVED_BUFFERED_REQUEST_AFTER_RESPONSE")
        self.assertEqual(r["body"], self.seen[0])
        self.assertEqual(r["body"], response.request.content)
        self.assertEqual(r["body_sha256"], hashlib.sha256(self.seen[0]).hexdigest())
        self.assertEqual(response.json(), {"fixture": True})
        self.assertEqual(self.agent.last_served_model, "synthetic-route")
        self.assertEqual(self.client.event_hooks, before)
        self.assertEqual(obs.take()["reason"], "ALREADY_TAKEN")

    def test_two_requests_no_attribution(self):
        with self.scope() as obs:
            self.send(); self.send()
        self.unknown(obs,"REQUEST_SCOPE_DRIFT")
        self.assertEqual(len(self.seen), 2)

    def test_error_response_no_capture(self):
        self.status = 503
        with self.scope() as obs:
            self.assertEqual(self.send().status_code,503)
        self.unknown(obs,"RESPONSE_SCOPE_DRIFT")

    def test_exception_preserved(self):
        class CallerError(Exception): pass
        with self.assertRaises(CallerError):
            with self.scope() as obs:
                self.send()
                raise CallerError
        self.unknown(obs,"CALL_FAILED")

    def test_wrong_endpoint_and_missing_pair(self):
        with self.scope() as obs:
            self.client.post(URL+"/other",json=BODY)
        self.unknown(obs,"UNSUPPORTED_REQUEST")
        with self.scope() as obs: pass
        self.unknown(obs,"NO_SINGLE_COMPLETE_PAIR")

    def test_existing_request_hook_mutation_observed_after_hook(self):
        def replace(request):
            # Synthetic stand-in for a request transformation before transport.
            b=json.dumps({"messages":[{"role":"tool","content":"preview"}]}).encode()
            request._content=b
            request.stream=httpx.ByteStream(b)
            request.headers["content-length"]=str(len(b))
        self.client.event_hooks={**self.client.event_hooks,"request":[replace]}
        with self.scope() as obs: self.send()
        r=obs.take()
        self.assertEqual(r["body"],self.seen[0])
        self.assertIn(b"preview",r["body"])
        self.assertNotIn(b"fixture exact",r["body"])
        self.assertEqual(self.client.event_hooks["request"],[replace])

    def test_later_response_hook_mutation_invalidates(self):
        def drift(response): response.request._content=b'{"changed":true}'
        self.client.event_hooks={**self.client.event_hooks,"response":[*self.client.event_hooks["response"],drift]}
        with self.scope() as obs: self.send()
        self.unknown(obs,"BUFFER_DRIFT_AT_SCOPE_EXIT")
        self.assertIn(drift,self.client.event_hooks["response"])

    def test_hook_drift_preserves_other_hooks(self):
        def extra(response): pass
        with self.scope() as obs:
            self.send()
            self.client.event_hooks={**self.client.event_hooks,"response":[*self.client.event_hooks["response"],extra]}
        self.unknown(obs,"HOOK_SCOPE_DRIFT")
        self.assertIn(extra,self.client.event_hooks["response"])
        self.assertFalse(any(getattr(h,"_jarvis_dev_exchange_observer",False) for hooks in self.client.event_hooks.values() for h in hooks))

    def test_nested_and_nonadmitted_scope(self):
        with self.scope() as outer:
            with self.scope() as inner: self.send()
        self.unknown(inner,"OBSERVER_UNAVAILABLE")
        self.unknown(outer,"NESTED_OBSERVATION")
        with observe_one_http_exchange(self.client,endpoint=URL,dedicated=False) as obs: self.send()
        self.unknown(obs,"CLIENT_NOT_ADMITTED_FOR_OBSERVATION")

    def test_wrong_thread_invalidates(self):
        with self.scope() as obs:
            t=threading.Thread(target=self.send); t.start(); t.join()
        self.unknown(obs,"REQUEST_SCOPE_DRIFT")

    def test_stream_and_oversize_not_observed(self):
        with self.scope() as obs:
            self.client.post(URL, content=iter([b"{}"]), headers={"content-type":"application/json"})
        self.unknown(obs,"UNSUPPORTED_REQUEST")
        with self.scope() as obs:
            self.client.post(URL, content=b"x"*(4*1024*1024+1), headers={"content-type":"application/json"})
        self.unknown(obs,"UNSUPPORTED_REQUEST")

    def test_transport_exception_is_not_retried(self):
        self.client.close()
        count=[]
        def fail(request):
            count.append(1)
            raise httpx.ReadTimeout("synthetic timeout",request=request)
        self.client=httpx.Client(transport=httpx.MockTransport(fail),trust_env=False)
        self.addCleanup(self.client.close)
        with self.assertRaises(httpx.ReadTimeout):
            with self.scope() as obs: self.send()
        self.unknown(obs,"CALL_FAILED")
        self.assertEqual(count,[1])

    def test_observer_does_not_read_response_stream(self):
        self.client.close()
        reads=[]
        class Unread(httpx.SyncByteStream):
            def __iter__(self):
                reads.append(1)
                yield b"synthetic"
        self.client=httpx.Client(transport=httpx.MockTransport(lambda r:httpx.Response(200,stream=Unread())),trust_env=False)
        self.addCleanup(self.client.close)
        with self.scope() as obs:
            response=self.client.send(self.client.build_request("POST",URL,json=BODY),stream=True)
            self.addCleanup(response.close)
        self.assertEqual(obs.take()["status"],"OBSERVED_BUFFERED_REQUEST_AFTER_RESPONSE")
        self.assertEqual(reads,[])
        self.assertEqual(response.read(),b"synthetic")
        self.assertEqual(reads,[1])

    def test_redirect_not_observed(self):
        self.client.close()
        def redirect(request):
            if request.url.path.endswith("/chat/completions"):
                return httpx.Response(307,headers={"location":URL+"/elsewhere"})
            return httpx.Response(200,json={"ok":True})
        self.client=httpx.Client(transport=httpx.MockTransport(redirect),trust_env=False,follow_redirects=True)
        self.addCleanup(self.client.close)
        with self.scope() as obs:
            self.assertEqual(self.send().status_code,200)
        self.unknown(obs,"RESPONSE_SCOPE_DRIFT")

if __name__ == "__main__":
    print("PRIMARY_PID",os.getpid(),"PYTHON",sys.version.split()[0],"HTTPX",httpx.__version__,flush=True)
    unittest.main(verbosity=2)
