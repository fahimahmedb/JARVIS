"""New DEV delta: real owner-signed question over an already verified result."""
import json
from pathlib import Path
import shutil
import tempfile
import time
import unittest
from unittest.mock import patch

from dev.m02 import authorized_closed_advice as m02
from dev.m03 import scoped_signed_question as q
from dev.m04 import signed_advice_restart_fixture as fixture
from jarvis.core import Refusal, Store, canonical, digest
from tests import test_m03_authorized_documents as signed
from tests import test_m03_authorized_textual_profile as textual


def owner_question(key, claims, scratch):
    message = scratch/"fixture-question"
    message.write_bytes(q.QUESTION_DOMAIN + canonical(claims).encode())
    try:
        sig = signed._command([signed.SSL, "pkeyutl","-sign","-rawin","-inkey",str(key),"-in",str(message)])
    finally:
        message.unlink()
    return canonical({"claims":claims,"signature":sig.hex()}).encode()


class SignedQuestionTest(unittest.TestCase):
    def setUp(self):
        stage=tempfile.TemporaryDirectory(prefix="m03-test-question-")
        self.addCleanup(stage.cleanup)
        self.root=Path(stage.name)
        self.fixture=textual.NativeTextualSelectionTest()
        self.fixture.root=self.root

    def prepare_signed_question_fixture(self):
        signers = self.root/"fixture-operator"
        signers.mkdir(mode=0o700)
        original_setup = signed.setup_key
        def preserve_only_in_operator_fixture(key_dir,public_path,name):
            k=original_setup(key_dir,public_path,name)
            shutil.copyfile(k,signers/name)
            (signers/name).chmod(0o600)
            return k
        with patch.object(signed,"setup_key",side_effect=preserve_only_in_operator_fixture):
            root,state,wire,pin = self.fixture.prepare("synthetic")
        worker = textual.run(root,"wake",pin)
        self.assertEqual(worker.returncode,0,worker.stderr.decode())
        self.assertFalse((root/"keys").exists())
        shutil.rmtree(state["checkout"])
        now = int(time.time())
        db = root/"native.db"
        before = db.read_bytes()
        controller = fixture.signed.runtime(root,{**state,"scope_sizes":False},
            factory=lambda *_:self.fail("the question reopened the document stock"))
        return root, state, wire, pin, signers, db, before, controller, now

    def test_scoped_advice_requires_exact_signed_question_and_current_read(self):
        root, state, wire, pin, signers, db, before, controller, now = self.prepare_signed_question_fixture()
        with Store(db, root/"fixtures") as view, Store(db, root/"fixtures") as fence, fence.tx():
            receipt = controller.read_result(view,wire)
            grant = {"action":q.QUESTION_ACTION,"owner":state["request"]["owner"],
                     "recipient":state["request"]["recipient"],"task_id":controller.task_id,
                     "audience":controller.audience,"project":controller.project,
                     "request_sha256":pin,"receipt_sha256":receipt["receipt_sha256"],
                     "signed_read_sha256":digest(wire),"tool":"git.source",
                     "issued_at":now,"expires_at":now+7}
            authorized = owner_question(signers/"owner",grant,signers)
            renewal = json.loads(wire)["claims"]
            renewal["expires_at"] += 1
            renewed = signed.signed(signers/"recipient", renewal)
            self.assertEqual(controller.read_result(view,renewed),receipt)
            with self.assertRaises(Refusal):
                controller.read_result(view,authorized)
            def render(question, *, read=wire, alive=lambda:True):
                return q.view_for_signed_question(controller,view,fence,signed_read=read,current_readback=receipt,
                    signed_question=question, checkpoint_dir=root,may_release=alive,
                    textual_evidence_request_sha256=pin)
            allowed = render(authorized)
            self.assertIsNotNone(allowed)
            self.assertEqual(allowed["outil"],"git.source")
            self.assertEqual({i["constat"] for i in allowed["justifications"]},{"PASS","FAIL"})
            self.assertEqual(allowed["usage_observe"],"NON_ETABLI")
            self.assertNotIn(receipt["receipt_sha256"],canonical(allowed))
            self.assertIsNone(render(None))
            self.assertIsNone(render(authorized,read=renewed))
            self.assertIsNone(render(authorized,alive=lambda:False))
            self.assertIsNone(render(owner_question(signers/"recipient",grant,signers)))
            for key,value in (("audience","jarvis-document-dev:other"),("request_sha256","0"*64),
                              ("receipt_sha256","1"*64),("tool","unadmitted")):
                with self.subTest(field=key):
                    self.assertIsNone(render(owner_question(signers/"owner",{**grant,key:value},signers)))
            real_project = q.for_admitted_tool
            current = [float(now)]
            def expires_after_project(*args,**kwargs):
                packet = real_project(*args,**kwargs)
                self.assertEqual(packet,allowed)
                current[0] = float(grant["expires_at"])
                return packet
            with patch.object(q,"for_admitted_tool",side_effect=expires_after_project), \
                    patch.object(time,"time",side_effect=lambda:current[0]):
                self.assertIsNone(render(authorized))
                self.assertEqual(controller.read_result(view,wire),receipt)
            stored = view.db.execute("SELECT generation,evidence FROM receipts").fetchone()
            self.assertEqual(json.loads(stored["evidence"])["receipt_sha256"],receipt["receipt_sha256"])
            self.assertEqual(view.db.execute("SELECT count(*) FROM events WHERE kind='LEASED'").fetchone()[0],1)
            self.assertEqual(view.db.execute("SELECT attempts FROM tasks").fetchone()[0],1)
        self.assertEqual(db.read_bytes(),before)
        self.synthetic_proof={"task_id":receipt["task_id"],"receipt_sha256":receipt["receipt_sha256"],
            "generation":stored["generation"],"attempts":1,"leases":1,
            "scope":"SYNTHETIC_EXPLICIT_QUESTION_ONLY","tool":allowed["outil"],
            "view":allowed["action"],"facts":sorted(i["constat"] for i in allowed["justifications"]),
            "native_receipt_unchanged":True,"source_removed_before_view":True,
            "missing_question_wrong_scope_and_renewed_read_withheld":True,
            "question_expired_after_projection_withheld":True,"question_is_not_a_read_grant":True,
            "oracle":False,"iphone":False,"route":False}

    def test_scoped_question_cannot_be_substituted_after_unlocked_calculation(self):
        root, state, wire, pin, signers, db, before, controller, start = self.prepare_signed_question_fixture()
        clock=[float(start)]
        with patch.object(time,"time",side_effect=lambda:clock[0]), Store(db,root/"fixtures") as view, \
                Store(db,root/"fixtures") as fence:
            with fence.tx():
                receipt = controller.read_result(view,wire)
                claims = {"action":q.QUESTION_ACTION,"owner":state["request"]["owner"],
                    "recipient":state["request"]["recipient"],"task_id":controller.task_id,
                    "audience":controller.audience,"project":controller.project,
                    "request_sha256":pin,"receipt_sha256":receipt["receipt_sha256"],
                    "signed_read_sha256":digest(wire),"tool":"git.source",
                    "issued_at":start,"expires_at":start+70}
                original = owner_question(signers/"owner",claims,signers)
                context = dict(signed_read=wire, current_readback=receipt, signed_question=original,
                               checkpoint_dir=root, may_release=lambda:True,
                               textual_evidence_request_sha256=pin, authority_revision=1)
                basis = q.capture_signed_question_basis(controller,view,fence,**context)
                self.assertIs(type(basis),q.SignedQuestionBasis)
                self.assertFalse(hasattr(basis,"resolve"))
                self.assertIsNone(q.revalidate_signed_question_basis(basis,controller,view,fence,**context))
            self.assertFalse(fence.db.in_transaction or view.db.in_transaction)
            # The calculation boundary does not reserve a writer or acquire
            # another lease. To distinguish it from a sleep under transaction,
            # take and release an independent writer on the same immutable job.
            with Store(db,root/"fixtures") as independent, independent.tx():
                self.assertTrue(independent.db.in_transaction)
            clock[0] += 35
            different = owner_question(signers/"owner",{**claims,"tool":"git.manifest"},signers)
            renewed = owner_question(signers/"owner",{**claims,"expires_at":start+71},signers)
            with fence.tx():
                self.assertEqual(controller.read_result(view,wire),receipt)
                packet = q.revalidate_signed_question_basis(basis,controller,view,fence,**context)
                self.assertIsNotNone(packet)
                self.assertEqual(packet["outil"],"git.source")
                self.assertEqual({item["constat"] for item in packet["justifications"]},{"PASS","FAIL"})
                self.assertIsNone(q.revalidate_signed_question_basis(basis,controller,view,fence,
                    **{**context,"signed_question":different}))
                self.assertIsNone(q.revalidate_signed_question_basis(basis,controller,view,fence,
                    **{**context,"signed_question":renewed}))
                self.assertIsNone(q.revalidate_signed_question_basis(basis,controller,view,fence,
                    **{**context,"authority_revision":2}))
                # A freshly requested different question can still be answered
                # on its own signed terms, not by adopting the previous basis.
                independent_context={k:v for k,v in context.items() if k!="authority_revision"}
                independent_context["signed_question"]=different
                new_reply = q.view_for_signed_question(controller,view,fence,**independent_context)
                self.assertIsNotNone(new_reply)
                self.assertEqual(new_reply["outil"],"git.manifest")
            self.assertEqual(view.db.execute("SELECT count(*) FROM events WHERE kind='LEASED'").fetchone()[0],1)
            native = view.db.execute("SELECT generation,evidence FROM receipts").fetchone()
            self.assertIsNotNone(native)
            self.assertEqual(native["generation"],1)
            self.assertEqual(json.loads(native["evidence"])["receipt_sha256"],receipt["receipt_sha256"])
            self.assertEqual(view.db.execute("SELECT attempts FROM tasks").fetchone()[0],1)
        self.assertEqual(db.read_bytes(),before)
        self.synthetic_proof={"task_id":receipt["task_id"],"receipt_sha256":receipt["receipt_sha256"],
            "generation":native["generation"],"attempts":1,"leases":1,"seconds_outside_transaction":35,
            "original_question_facts":[i["constat"] for i in packet["justifications"]],
            "same_fence_reuse":False,"independent_writer_available":True,"changed_question_reused":False,
            "same_tool_renewed_question_reused":False,"changed_revision_reused":False,
            "different_question_allowed_under_own_signature":True,"sqlite_unchanged":True,
            "model":False,"oracle":False,"iphone":False,"route":False}

    def test_m02_checks_only_a_proposal_for_the_current_signed_question(self):
        root, state, wire, pin, signers, db, before, controller, t0 = self.prepare_signed_question_fixture()
        clock=[float(t0)]
        expected = {
            "action":"RECONCILE_SOURCE_TEST", "tool":"git.source", "usage":"NON_ETABLI",
            # Marker-free fixture: heading, run name, then the result line.
            "evidence":[{"source":"E04","ligne":3},{"source":"E03","ligne":3}],
        }
        with patch.object(time,"time",side_effect=lambda:clock[0]), Store(db,root/"fixtures") as view, \
                Store(db,root/"fixtures") as fence:
            with fence.tx():
                read = controller.read_result(view,wire)
                claims = {"action":q.QUESTION_ACTION,"owner":state["request"]["owner"],
                    "recipient":state["request"]["recipient"],"task_id":controller.task_id,
                    "audience":controller.audience,"project":controller.project,
                    "request_sha256":pin,"receipt_sha256":read["receipt_sha256"],
                    "signed_read_sha256":digest(wire),"tool":"git.source",
                    "issued_at":t0,"expires_at":t0+70}
                question = owner_question(signers/"owner",claims,signers)
                ctx = dict(signed_read=wire,current_readback=read,signed_question=question,
                           checkpoint_dir=root,may_release=lambda:True,textual_evidence_request_sha256=pin,
                           authority_revision=1)
                basis = q.capture_signed_question_basis(controller,view,fence,**ctx)
                self.assertIs(type(basis),q.SignedQuestionBasis)
            self.assertFalse(fence.db.in_transaction or view.db.in_transaction)
            # The proposed object is a local inert fixture, not model output.
            clock[0]+=37
            with fence.tx():
                self.assertEqual(controller.read_result(view,wire),read)
                ok=q.check_deferred_scoped_proposal(basis,controller,view,fence,proposal=canonical(expected),**ctx)
                self.assertEqual(ok,{"status":"NON_AUTHORIZING_ADVICE","advice":expected,
                                     "origin":"CHECKED_PROPOSAL","authority_granted":False})
                bad = {
                    "action":{**expected,"action":"VERIFY_REAL_PILOT_USE"},
                    "tool":{**expected,"tool":"git.manifest"},
                    "citation":{**expected,"evidence":[{"source":"E04","ligne":2},expected["evidence"][1]]},
                    "unsupported_use":{**expected,"usage":"OBSERVE"},
                }
                for name,item in bad.items():
                    with self.subTest(case=name):
                        self.assertIsNone(q.check_deferred_scoped_proposal(
                            basis,controller,view,fence,proposal=canonical(item),**ctx))
                self.assertIsNone(q.check_deferred_scoped_proposal(basis,controller,view,fence,proposal=None,**ctx))
                still_allowed=[True]
                original=m02.after_authorized_readback
                def revoke_after_check(*args,**kwargs):
                    checked=original(*args,**kwargs)
                    self.assertEqual(checked,ok)
                    still_allowed[0]=False
                    return checked
                with patch.object(m02,"after_authorized_readback",side_effect=revoke_after_check):
                    self.assertIsNone(q.check_deferred_scoped_proposal(basis,controller,view,fence,
                        proposal=canonical(expected),**{**ctx,"may_release":lambda:still_allowed[0]}))
                self.assertEqual(controller.read_result(view,wire),read)
            self.assertEqual(view.db.execute("SELECT count(*) FROM events WHERE kind='LEASED'").fetchone()[0],1)
            native=view.db.execute("SELECT generation,evidence FROM receipts").fetchone()
            self.assertEqual(native["generation"],1)
            self.assertEqual(json.loads(native["evidence"])["receipt_sha256"],read["receipt_sha256"])
            self.assertEqual(view.db.execute("SELECT attempts FROM tasks").fetchone()[0],1)
        self.assertEqual(db.read_bytes(),before)
        self.synthetic_proof={
            "task_id":read["task_id"],"receipt_sha256":read["receipt_sha256"],
            "generation":native["generation"],"attempts":1,"leases":1,"seconds_outside_transaction":37,
            "verified_proposal":ok["advice"],"authority_granted":False,
            "rejected_without_replacement":sorted(list(bad)+["absent","authority_revoked_after_check"]),
            "sqlite_unchanged":True,"model":False,"oracle":False,"iphone":False,"route":False,
        }
