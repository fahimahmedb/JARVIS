"""R07 exact M03/M04 checkout -> guarded M05 HTTP-over-memory, no sockets."""
from contextlib import contextmanager
from dataclasses import replace
from html.parser import HTMLParser
from http.client import HTTPResponse
from http.server import BaseHTTPRequestHandler
import io
import json
from pathlib import Path
import runpy
import sqlite3
import sys
import threading
import time
import unittest

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[2]
sys.path.insert(0,str(REPO))
sys.path.insert(0,str(HERE))
from native_release import AlreadyHandedOff, Grant, NativeRelease, UNAVAILABLE

M03=runpy.run_path(str(REPO/"tests/test_m03_authorized_documents.py"))
PROJECT=M03["PROJECT"]
RECIPIENT=M03["RECIPIENT"]

class Gate:
    def __init__(self, value):
        self.mu=threading.RLock()
        self.value=value

    @contextmanager
    def locked(self):
        with self.mu:
            yield self.value

    def change(self,value):
        with self.mu:
            self.value=value

class FakeHttpSocket:
    def __init__(self, captured):
        self.captured=captured
    def makefile(self, mode):
        assert mode=="rb"
        return io.BytesIO(self.captured)

class HTML(HTMLParser):
    def __init__(self, body):
        super().__init__()
        self.fields=[]
        self.inside=False
        self.feed(body.decode())
    def handle_starttag(self, name, attrs):
        if name=="dd":
            self.inside=True
    def handle_endtag(self, name):
        if name=="dd":
            self.inside=False
    def handle_data(self, value):
        if self.inside:
            self.fields.append(int(value.replace("\u202f","")))

class Review(unittest.TestCase):
    def setUp(self):
        f=M03["AuthorizedDocumentTest"]("test_auth_admission_persists_detached_worker_and_signed_private_readback")
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.fixture=f
        self.arm()

    def arm(self):
        f=self.fixture
        with f.store() as s:
            outcome=f.ctrl.cycle(s,f.wire("admit"))
            self.assertEqual(outcome["execution"]["status"],"DONE_VERIFIED")
            # Server expectation is from the native receipt row, not read_result.
            row=s.db.execute("SELECT evidence,created FROM receipts WHERE task_id=?", (f.ctrl.task_id,)).fetchone()
        self.created=float(row["created"])
        self.original=Grant(RECIPIENT,f.ctrl.task_id,json.loads(row["evidence"])["receipt_sha256"],
                            1,f.wire("read"))
        self.gate=Gate(self.original)
        self.clock_wall=self.created+1
        self.clock_tick=20.
        view,fence=f.store(),f.store()
        self.addCleanup(view.close)
        self.addCleanup(fence.close)
        self.release=NativeRelease(f.ctrl,view,fence,locked_authority=self.gate.locked,
                                   max_receipt_age=30,max_prepared_age=4,
                                   wall_time=lambda:self.clock_wall,ticks=lambda:self.clock_tick)

    def serve(self, recipient=RECIPIENT, after_prepare=lambda:None):
        release=self.release
        class Handler(BaseHTTPRequestHandler):
            def setup(self):
                self.rfile=io.BytesIO(self.request)
                self.wfile=io.BytesIO()
            def finish(self):
                self.server.append(self.wfile.getvalue())
            def log_message(self,*args):
                pass
            def do_GET(self):
                assert self.path=="/dev/read"
                staged=release.prepare(recipient)
                after_prepare()
                def emit(status,headers,body):
                    self.send_response_only(status)
                    for key,value in headers:
                        self.send_header(key,value)
                    self.send_header("Content-Length",str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                release.handoff(recipient,staged,emit)
        replies=[]
        # This header must never establish the authenticated recipient.
        Handler(b"GET /dev/read HTTP/1.1\r\nHost: dev.local\r\nX-Recipient: fixture-recipient\r\n\r\n",
                ("dev-local",0),replies)
        self.assertEqual(len(replies),1)
        response=HTTPResponse(FakeHttpSocket(replies[0]))
        response.begin()
        self.assertEqual(response.status,200)
        self.assertEqual(response.getheader("Cache-Control"),"private, no-store, max-age=0")
        self.assertIsNone(response.getheader("ETag"))
        body=response.read()
        self.assertEqual(len(body),int(response.getheader("Content-Length")))
        self.assertNotIn(self.original.task_id.encode(),body)
        self.assertNotIn(self.original.receipt_sha256.encode(),body)
        for marker in (b"alpha",b"doc/0.txt",b"fixture-recipient",b"PRIVATE KEY",b"Set-Cookie"):
            self.assertNotIn(marker,replies[0])
        return body

    def state(self):
        with self.fixture.store() as store:
            return {table:[tuple(row) for row in store.db.execute("SELECT * FROM "+table)]
              for table in ("control","projects","tasks","events","receipts","quota")}

    def assert_neutral(self,body):
        self.assertEqual(body,UNAVAILABLE)
        self.assertEqual(HTML(body).fields,[])
        self.assertNotIn(b"<details>",body)

    def test_native_fourteen_receipt_into_decision_first_http_no_writes(self):
        before=self.state()
        doc=self.serve()
        self.assertEqual(HTML(doc).fields,[7,14,7,7,14])
        self.assertLess(doc.index(b"Recommandation"),doc.index(b"<strong>Limite"))
        self.assertLess(doc.index(b"<strong>Limite"),doc.index(b"<strong>D"))
        self.assertLess(doc.index(b"<strong>D"),doc.index(b"<details>"))
        self.assertIn(b"Justification autoris",doc)
        self.assertEqual(self.state(),before)

    def test_revocation_after_prepare_then_new_authority_same_user(self):
        saved=self.original
        def drop_and_regrant():
            self.gate.change(None)
            self.gate.change(replace(saved,revision=2))
        self.assert_neutral(self.serve(after_prepare=drop_and_regrant))
        # A separate explicit visit with the currently admitted revision is valid.
        self.assertEqual(HTML(self.serve()).fields,[7,14,7,7,14])
        self.assert_neutral(self.serve(after_prepare=lambda:self.gate.change(None)))
        self.assertEqual(len(self.state()["receipts"]),1)

    def test_recipient_other_scope_wrong_trusted_receipt(self):
        self.assert_neutral(self.serve(recipient="other"))
        # A grant falsely attributed by a caller must still match M03’s origin.
        self.gate.change(replace(self.original,recipient="other"))
        self.assert_neutral(self.serve(recipient="other"))
        self.gate.change(replace(self.original,receipt_sha256="b"*64))
        self.assert_neutral(self.serve())

    def test_native_nonrecipient_signer_and_expired_wire(self):
        f=self.fixture
        claims=M03["claims"]("read",f.req)
        wrong=M03["signed"](f.owner,claims)
        self.gate.change(replace(self.original,signed_read=wrong))
        self.assert_neutral(self.serve())
        self.gate.change(self.original)
        claims["issued_at"]=int(time.time())-9
        claims["expires_at"]=int(time.time())-1
        expired=M03["signed"](f.receiver,claims)
        self.assert_neutral(self.serve(after_prepare=lambda:self.gate.change(replace(self.original,signed_read=expired))))

    def test_actual_stop_and_stop_resume_invalidate_prepared(self):
        def stop():
            with self.fixture.store() as s:
                s.stop(PROJECT)
        def resume():
            with self.fixture.store() as s:
                s.stop(PROJECT,False)
        def roundtrip():
            stop()
            resume()
        self.assert_neutral(self.serve(after_prepare=roundtrip))
        self.assertEqual(HTML(self.serve()).fields,[7,14,7,7,14])
        self.assert_neutral(self.serve(after_prepare=stop))
        self.assert_neutral(self.serve())
        self.assertEqual(len(self.state()["receipts"]),1)
        with self.fixture.store() as s:
            self.assertEqual(s.db.execute("SELECT attempts FROM tasks").fetchone()[0],1)

    def test_receipt_must_be_fresh_at_release(self):
        self.assert_neutral(self.serve(after_prepare=lambda:setattr(self,"clock_wall",self.created+31)))
        self.assert_neutral(self.serve())
        self.clock_wall=self.created-1
        self.assert_neutral(self.serve())
        self.clock_wall=self.created+1
        self.assert_neutral(self.serve(after_prepare=lambda:setattr(self,"clock_tick",29.)))

    def test_uncertain_frame_is_not_replayed(self):
        staged=self.release.prepare(RECIPIENT)
        calls=[]
        def missing_ack(*reply):
            calls.append(reply)
            raise IOError("local fixture sink has no acknowledgement")
        with self.assertRaises(IOError):
            self.release.handoff(RECIPIENT,staged,missing_ack)
        with self.assertRaises(AlreadyHandedOff):
            self.release.handoff(RECIPIENT,staged,missing_ack)
        self.assertEqual(len(calls),1)
        self.assertEqual(HTML(calls[0][2]).fields,[7,14,7,7,14])
        self.assertEqual(len(self.state()["receipts"]),1)

    def test_unavailable_reader_does_not_stop_ordinary_follow_on(self):
        before=self.state()
        self.gate.change(None)
        self.assert_neutral(self.serve())
        self.assertEqual(self.state(),before)
        with self.fixture.store() as s:
            raw=M03["digest"](b"fixture\n")
            ordinary=s.submit(PROJECT,"line_count","a.txt",1,raw)
            completed=s.run_once()
            self.assertEqual((completed["task_id"],completed["status"]),
                             (ordinary["task_id"],"DONE_VERIFIED"))
        self.assert_neutral(self.serve())
        self.assertEqual(len(self.state()["receipts"]),2)
        self.assertEqual(self.state()["control"][0][1],0)

    def test_global_stop_withholds_a_project_read(self):
        def stop():
            with self.fixture.store() as s:
                s.stop()
        self.assert_neutral(self.serve(after_prepare=stop))
        self.assert_neutral(self.serve())
        self.assertEqual(len(self.state()["receipts"]),1)

    def test_writer_cannot_change_stop_during_frame_handoff(self):
        staged=self.release.prepare(RECIPIENT)
        with sqlite3.connect(self.fixture.path,isolation_level=None,timeout=0) as writer:
            def emit(status,headers,body):
                with self.assertRaisesRegex(sqlite3.OperationalError,"locked"):
                    writer.execute("BEGIN IMMEDIATE")
                return body
            self.assertEqual(HTML(self.release.handoff(RECIPIENT,staged,emit)).fields,[7,14,7,7,14])
            writer.execute("BEGIN IMMEDIATE")
            writer.execute("ROLLBACK")

class VerifiedZero(Review):
    # Run only the independent verified-zero test against the same native
    # controller; no recopy/transformation of the different M06 result.
    def setUp(self):
        f=M03["AuthorizedDocumentTest"]("test_auth_admission_persists_detached_worker_and_signed_private_readback")
        self.addCleanup(f.doCleanups)
        f.setUp()
        current=f.req
        files=[{**entry,"terms":["absent_unique_term_a","absent_unique_term_b"]} for entry in current["files"]]
        f.req=M03["build_request"](project=PROJECT,owner=current["owner"],repository=current["repository"],
                                  commit=current["commit"],recipient=current["recipient"],files=files)
        f.state["request"]=f.req
        f.ctrl=M03["runtime"](f.root,f.state)
        self.fixture=f
        self.arm()

    def test_exact_zero_distinct_from_unavailable(self):
        body=self.serve()
        self.assertEqual(HTML(body).fields,[7,14,0,0,0])
        self.assertIn("Aucune occurrence dans le périmètre".encode(),body)
        self.assertIn("Justification autorisée".encode(),body)
        self.assert_neutral(self.serve(after_prepare=lambda:self.gate.change(None)))

if __name__=="__main__":
    suite=unittest.TestLoader().loadTestsFromTestCase(Review)
    suite.addTest(VerifiedZero("test_exact_zero_distinct_from_unavailable"))
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(not result.wasSuccessful())
