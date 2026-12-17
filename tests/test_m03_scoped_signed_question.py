"""New DEV delta: real owner-signed question over an already verified result."""
import json
from pathlib import Path
import shutil
import tempfile
import time
import unittest
from unittest.mock import patch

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

    def test_scoped_advice_requires_exact_signed_question_and_current_read(self):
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
