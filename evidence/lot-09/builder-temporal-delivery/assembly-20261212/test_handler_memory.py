"""L09A handler dispatch/serialization using in-memory streams only."""
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]/"src"
sys.path.insert(0,str(ROOT))
from jarvis import dashboard
from jarvis.core import Store,Refusal,digest
from jarvis.pilot import Workspace

T=1_800_000_000.0
PORT=54321
HOST=f"127.0.0.1:{PORT}"

class HandlerMemory(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix="handler-memory-",dir=ROOT)
        base=Path(self.temp.name)
        root=base/"synthetic-handler"
        root.mkdir()
        (root/"repos").mkdir()
        (root/"cache").mkdir()
        (root/"catalog.json").write_text(json.dumps({"projects":[{"repo":"synthetic-view","project":"synthetic-view"}]}))
        data=b"fixture\n"
        (root/"cache"/"fixture.txt").write_bytes(data)
        self.w=Workspace("synthetic-handler",base=base)
        with Store(self.w.db,self.w.cache,create=True) as store:
            store.submit("synthetic-view","line_count","fixture.txt",1,digest(data),label="<script>fixture</script>")
            self.assertEqual(store.claim("fixture-owner",seconds=30,now=T-10)["lease_until"],T+20)
        self.hb=self.w.db.with_suffix(".scheduler.json")
        self.hb.write_text(json.dumps({"phase":"RUNNING","observed_at":T-2}))
        self.dbhash=digest(self.w.db.read_bytes())
        self.hbbytes=self.hb.read_bytes()
        # A fake constructor captures the real handler class without binding.
        with patch.object(dashboard,"HTTPServer",side_effect=lambda address,handler:handler) as constructor:
            self.Handler=dashboard.make_server(self.w,0)
            constructor.assert_called_once_with(("127.0.0.1",0),self.Handler)
    def tearDown(self):
        self.temp.cleanup()
    def dispatch(self,method="GET",path="/",headers=None,now=T):
        hdr=[("Host",HOST)] if headers is None else headers
        raw=(f"{method} {path} HTTP/1.1\r\n"+"".join(f"{k}: {v}\r\n" for k,v in hdr)+"\r\n").encode("ascii")
        h=self.Handler.__new__(self.Handler)
        h.server=SimpleNamespace(server_port=PORT)
        h.client_address=("127.0.0.1",0)
        h.rfile=io.BytesIO(raw)
        h.wfile=io.BytesIO()
        h.close_connection=True
        with patch.object(dashboard.time,"time",return_value=now):
            h.handle_one_request()
        head,body=h.wfile.getvalue().split(b"\r\n\r\n",1)
        lines=head.decode("latin1").split("\r\n")
        status=int(lines[0].split()[1])
        fields=dict(line.split(": ",1) for line in lines[1:])
        self.assertEqual(int(fields["Content-Length"]),len(body))
        self.assertEqual(fields["Cache-Control"],"no-store")
        self.assertIn("default-src 'none'",fields["Content-Security-Policy"])
        self.assertEqual(fields["X-Content-Type-Options"],"nosniff")
        self.assertEqual(fields["Connection"],"close")
        self.assertTrue(h.close_connection)
        self.assertEqual(digest(self.w.db.read_bytes()),self.dbhash)
        return status,fields,body.decode("utf-8")
    def test_handler_routes_read_witness_and_json(self):
        with Store(self.w.db,self.w.cache) as store:
            expected=self.w.status(store)
        code,headers,body=self.dispatch()
        self.assertEqual(code,200)
        self.assertEqual(headers["Content-Type"],"text/html; charset=utf-8")
        self.assertIn("Dernière lecture réussie : 2027-01-15T08:00:00+00:00",body)
        self.assertIn("Ancienneté à la lecture : 2 s",body)
        self.assertIn("non échu à la lecture",body)
        self.assertIn("Présence réelle du processus : UNKNOWN",body)
        self.assertIn("&lt;script&gt;fixture&lt;/script&gt;",body)
        self.assertNotIn("<script>",body)
        code,headers,body=self.dispatch(path="/api/status",now=T+600)
        self.assertEqual(code,200)
        self.assertEqual(headers["Content-Type"],"application/json; charset=utf-8")
        self.assertEqual(json.loads(body),expected)
        self.assertEqual(body,json.dumps(expected,ensure_ascii=False,sort_keys=True))
        self.assertEqual(self.hb.read_bytes(),self.hbbytes)
    def test_native_error_returns_generic_failure_without_render(self):
        self.hb.write_bytes(b'{"phase":')
        invalid=self.hb.read_bytes()
        with patch.object(dashboard,"render",side_effect=AssertionError("render on failed read")) as render:
            for path in ("/","/api/status"):
                with self.subTest(path=path):
                    code,_,body=self.dispatch(path=path,now=T+600)
                    self.assertEqual((code,body),(503,"SNAPSHOT_UNAVAILABLE"))
            render.assert_not_called()
        self.assertEqual(self.hb.read_bytes(),invalid)
    def test_refusals_precede_read(self):
        with patch.object(dashboard,"_read_snapshot",side_effect=AssertionError("read before scope check")) as read:
            cases=[("GET","/",[],403),("GET","/",[("Host","foreign.invalid")],403),
                   ("GET","/",[("Host",HOST),("Host",HOST)],403),
                   ("GET","/",[("Host",HOST),("Origin","http://foreign.invalid")],403),
                   ("GET","/",[("Host",HOST),("Sec-Fetch-Site","cross-site")],403),
                   ("GET","/unknown",None,404)]
            cases += [(m,"/api/status",None,405) for m in ("POST","PUT","PATCH","DELETE","OPTIONS")]
            for method,path,headers,status in cases:
                with self.subTest(method=method,path=path,headers=headers):
                    self.assertEqual(self.dispatch(method,path,headers)[0],status)
            read.assert_not_called()
        self.assertEqual(self.hb.read_bytes(),self.hbbytes)
    def test_invalid_port_never_constructs(self):
        with patch.object(dashboard,"HTTPServer",side_effect=AssertionError("constructor called")) as c:
            for port in (True,-1,65536,"0"):
                with self.subTest(port=port):
                    with self.assertRaisesRegex(Refusal,"INVALID_DASHBOARD_PORT"):dashboard.make_server(self.w,port)
            c.assert_not_called()

if __name__=="__main__":unittest.main(verbosity=2)
