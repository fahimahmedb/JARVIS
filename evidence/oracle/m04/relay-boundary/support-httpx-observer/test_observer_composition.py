"""Synthetic receipt + actual HTTPX capture + existing observation adapters.
No SDK, model, document reader, real evaluator reference or network.
"""
import ast, hashlib, json, os, pathlib, subprocess, sys, unittest
import httpx
from exchange_capture import observe_one_http_exchange
from jarvis.memory import DocumentGrant
from jarvis.hermes_document import TOOL_NAME, _checked_projection
from m04_observed_projection import observe_document_projection
from d02_observed_find import observed_find_visibility
from astra_visibility import visibility

URL="http://127.0.0.1:8080/v1/chat/completions"

def sha(x): return hashlib.sha256(x).hexdigest()
def wire(x): return json.dumps(x,ensure_ascii=False,separators=(",",":")).encode()

def pins():
    full={"m04_observed_projection.py":"16d4dc4dd3a00b47b361453022b4a320cc9e8cc4", "d02_observed_find.py":"e6760c252aef89e6d99a1a53b7cfee7ac80b53e3"}
    for path,expected in full.items():
        actual=subprocess.check_output(["git","hash-object",path],text=True).strip()
        assert actual==expected,(path,actual)
        print("PIN_FULL",path,actual,flush=True)
    extracted={"jarvis/memory.py":{"DocumentGrant":(820,"6d3492e2"),"valid_document_query":(223,"3122bf64")},"jarvis/model.py":{"unique_pairs":(171,"a23c3956"),"strict_json":(288,"3dc69561")},"jarvis/hermes_document.py":{"_request":(998,"63e4ec49"),"_checked_projection":(3604,"2d373226")},"astra_visibility.py":{"visibility":(640,"fe5e2a82")}}
    for path, expected in extracted.items():
        s=pathlib.Path(path).read_text(); lines=s.splitlines(keepends=True)
        found=set()
        for node in ast.parse(s).body:
            if getattr(node,"name",None) not in expected: continue
            first=min([node.lineno,*[d.lineno for d in getattr(node,"decorator_list",[])]])-1
            b="".join(lines[first:node.end_lineno]).rstrip()+"\n"; h=2166136261
            for x in b.encode(): h=((h^x)*16777619)&0xffffffff
            actual=(len(b),f"{h:x}")
            assert actual==expected[node.name],(node.name,actual,expected[node.name])
            found.add(node.name);print("PIN_EXTRACT",node.name,*actual,flush=True)
        assert found==set(expected)

class Composition(unittest.TestCase):
    def setUp(self):
        self.path="docs/fixture.md"; self.raw=b"PASS_FIXTURE"
        blob=hashlib.sha1(b"blob "+str(len(self.raw)).encode()+b"\0"+self.raw).hexdigest()
        self.grant=DocumentGrant("fixture","1"*40,((self.path,blob),))
        self.args={"path":self.path,"commit":self.grant.commit,"find":"PASS"}
        self.exchange=("fixture-mission","run","attempt","scope","next-body")
        row=dict(commit=self.grant.commit,path=self.path,source_blob=blob,source_sha256=sha(self.raw),source_bytes=len(self.raw),segment_count=1,controller_coverage="COMPLETE_VERIFIED",model_coverage="EXCERPTS_ONLY",search_semantics="CASE_SENSITIVE_LITERAL_FIRST_MATCH_PER_LINE",search=dict(query="PASS",matching_lines=1,shown=1,omitted=0,selection="LAST_MATCHING_LINES_IN_FILE_ORDER",matches=[dict(line=1,column=1,excerpt_start_column=1,excerpt=self.raw.decode(),excerpt_truncated=False,start_byte=0,end_byte=len(self.raw),pages=[0])]))
        self.receipt=_checked_projection(self.grant,self.args,row).encode()
        self.body={"model":"synthetic","messages":[{"role":"assistant","tool_calls":[{"id":"call-1","type":"function","function":{"name":TOOL_NAME,"arguments":wire(self.args).decode()}}]},{"role":"tool","tool_call_id":"call-1","content":self.receipt.decode()}]}
        self.seen=[]
        self.client=httpx.Client(transport=httpx.MockTransport(self.handle),trust_env=False)
        self.addCleanup(self.client.close)

    def handle(self,request):
        self.seen.append(request.content)
        return httpx.Response(200,json={"fixture":True})

    def capture(self):
        with observe_one_http_exchange(self.client,endpoint=URL,dedicated=True) as obs:
            self.client.post(URL,json=self.body)
        r=obs.take(); self.assertEqual(r["status"],"OBSERVED_BUFFERED_REQUEST_AFTER_RESPONSE")
        self.assertEqual(r["body"],self.seen[-1])
        return r

    def evaluate(self,capture,**kwargs):
        # Identity/provenance supplied independently by this fixture caller, NOT by observer.
        opts=dict(grant=self.grant,args=self.args,call_id="call-1",receipt=self.receipt,body=capture["body"],receipt_sha256=sha(self.receipt),body_sha256=capture["body_sha256"],expected_exchange=self.exchange,receipt_exchange=self.exchange,body_exchange=self.exchange,provenance_confirmed=True)
        opts.update(kwargs)
        return observe_document_projection(**opts),observed_find_visibility(**opts,required=("PASS_FIXTURE",),visibility=visibility)

    def test_exact_capture_consumed_by_both_existing_adapters(self):
        m04,d02=self.evaluate(self.capture())
        self.assertEqual(m04["status"],"EXACT_PROJECTION_IN_OBSERVED_OUTBOUND")
        self.assertEqual(d02["status"],"VISIBLE_IN_OBSERVED_TOOL_MESSAGE")
        for result in (m04,d02): self.assertIs(result["authority_granted"],False)

    def test_pretransport_preview_is_not_callback_receipt(self):
        def preview(request):
            b=json.loads(request.content); b["messages"][-1]["content"]="preview only"
            raw=wire(b); request._content=raw; request.stream=httpx.ByteStream(raw); request.headers["content-length"]=str(len(raw))
        self.client.event_hooks={"request":[preview]}
        m04,d02=self.evaluate(self.capture())
        self.assertEqual(m04["reason"],"PROJECTION_NOT_REINJECTED_EXACTLY")
        self.assertEqual(d02["reason"],"RECEIPT_NOT_REINJECTED_EXACTLY")
        self.assertEqual([m04["status"],d02["status"]],["UNKNOWN","UNKNOWN"])

    def test_observer_does_not_manufacture_independent_provenance(self):
        capture=self.capture()
        self.assertNotIn("provenance_confirmed",capture)
        m04,d02=self.evaluate(capture,provenance_confirmed=False)
        self.assertEqual([m04["reason"],d02["reason"]],["EXCHANGE_UNBOUND","EXCHANGE_UNBOUND"])
        m04,d02=self.evaluate(capture,body_exchange=(*self.exchange[:-1],"stale"))
        self.assertEqual([m04["reason"],d02["reason"]],["EXCHANGE_UNBOUND","EXCHANGE_UNBOUND"])

if __name__=="__main__":
    print("PRIMARY_PID",os.getpid(),"PYTHON",sys.version.split()[0],"HTTPX",httpx.__version__,flush=True)
    pins();unittest.main(verbosity=2)
