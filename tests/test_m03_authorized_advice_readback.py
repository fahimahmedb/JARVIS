"""M03 consumer: existing M04 durable advice, verified from real native rows.

The M04 worker is reused; child and Git checkout do not survive into the
release. This tests the server boundary, not another storage implementation,
Hermes, an operational route, or a new type of native receipt.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from dev.m02.l06_tool_judgment import direct_judgment, RECONCILE, VERIFY
from dev.m04 import signed_advice_restart_fixture as fixture
from jarvis.authorized_advice_readback import (
    BOUND, COUNT_ONLY, advice_for_current, capture_advice_basis, revalidate_advice_basis,
)
from jarvis.core import Store, Refusal, canonical, digest
from jarvis.model import strict_json

HERE=Path(__file__).resolve().parents[1]
NO_RESULT="DOCUMENT_RESULT_NOT_AVAILABLE"


def need(ok):
    if not ok:
        raise AssertionError("M03 advice release fence")


def setup(root, mode):
    db,cache,state=fixture.initial(root,mode=mode)
    child=fixture.fork("after",root)
    need(child.returncode==-signal.SIGKILL and not child.stdout)
    source=Path(state["checkout"]).resolve(strict=True)
    need(source.is_relative_to(root.resolve(strict=True)) and source!=root)
    shutil.rmtree(source)
    need(not source.exists() and not (root/"keys").exists())
    with Store(db,cache) as store:
        snap=store.status()
        need(len(snap["receipts"])==1 and snap["tasks"][0]["attempts"]==1)
    return state


def context(root):
    db,cache=root/"native.db",root/"fixtures"
    state=strict_json((root/"state").read_bytes())
    # No cached source tree or fallback reader may be used for a release.
    need(not Path(state["checkout"]).exists())
    def forbidden(*_):
        raise AssertionError("release reopened the source")
    c=fixture.signed.runtime(root,{**state,"scope_sizes":False},factory=forbidden)
    return c,db,cache,(root/"read-wire").read_bytes()


def child(root, checkpoint):
    c,db,cache,wire=context(root)
    before=db.read_bytes()
    with Store(db,cache) as view,Store(db,cache) as fence:
        with fence.tx():
            live=c.read_result(view,wire)
            result=advice_for_current(c,view,fence,signed_read=wire,current_readback=live,
                                       checkpoint_dir=checkpoint,may_release=lambda:True)
            need(result.readback==live)
            verdict=None
            citation=None
            if result.status==BOUND:
                loc=result.advice["outils"][0]["exigence"]["source"]
                def scoped():
                    return result.resolve(loc["source"],loc["ligne"])["repere"] == loc
                verdict=direct_judgment(result.advice,scoped,intent="L06_NEXT_STEP_FROM_VERIFIED_PROOFS")
                need(verdict["decision_route"]=="VERIFIED_RULE_NO_MODEL" and not verdict["new_execution_authority"])
                citation=result.resolve(loc["source"],loc["ligne"])
            else:
                need(result.status==COUNT_ONLY and result.advice is None and result.resolve is None and result.version is None)
            evidence=dict(status=result.status,task_id=live["task_id"],receipt_sha256=live["receipt_sha256"],
                counts_sha256=digest(canonical(live["result"]).encode()),
                documents=live["result"]["documents"],queries=live["result"]["queries"],
                occurrences=live["result"]["total_occurrences"],advice=None if verdict is None else verdict["public_action"],
                citation_source=None if citation is None else citation["repere"]["source"],
                no_new_execution=True,source_removed=True)
        if result.resolve is not None:
            try:
                result.resolve(loc["source"],loc["ligne"])
            except Refusal:
                pass
            else:
                raise AssertionError("resolver remained alive outside fence")
    need(db.read_bytes()==before)
    print(canonical(evidence))


def run(root, checkpoint):
    done=subprocess.run([sys.executable,"-B",str(Path(__file__).resolve()),"project",str(root),str(checkpoint)],
        cwd=HERE,env={**os.environ,"PYTHONPATH":str(HERE)},stdin=subprocess.DEVNULL,
        capture_output=True,timeout=22,start_new_session=True)
    if done.returncode!=0:
        raise AssertionError(done.stderr.decode(errors="replace")[-2000:])
    return strict_json(done.stdout)


class AuthorizedAdviceReadbackTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix="m03-v2-advice-fence-")
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.a=self.root/"contradiction"
        self.b=self.root/"copy"
        self.a.mkdir(mode=0o700)
        self.b.mkdir(mode=0o700)
        setup(self.a,"contradiction")
        setup(self.b,"copy")

    def test_detached_native_releases_two_distinct_advisories_and_refuses_substitution(self):
        a,b=run(self.a,self.a),run(self.b,self.b)
        self.assertEqual((a["status"], b["status"]),(BOUND,BOUND))
        self.assertEqual(a["counts_sha256"],b["counts_sha256"])
        self.assertEqual((a["documents"],a["queries"],a["occurrences"]),(7,19,3))
        self.assertEqual((a["advice"],b["advice"]),(RECONCILE,VERIFY))
        self.assertNotEqual(a["receipt_sha256"],b["receipt_sha256"])
        self.assertNotEqual(a["task_id"],b["task_id"])
        self.assertIsNotNone(a["citation_source"])
        cross=[]
        for target,foreign,read in ((self.a,self.b,a),(self.b,self.a,b)):
            swapped=run(target,foreign)
            self.assertEqual((swapped["status"],swapped["advice"],swapped["citation_source"]),(COUNT_ONLY,None,None))
            self.assertEqual(swapped["receipt_sha256"],read["receipt_sha256"])
            self.assertEqual(swapped["counts_sha256"],read["counts_sha256"])
            cross.append(swapped)
        self.synthetic_proof=dict(scope="SYNTHETIC_L06_M03_SERVER_VIEW_AFTER_PROCESS_EXIT",
            authentic_subjects=[a,b],distinct_signed_subjects_equal_counts=True,
            foreign_checkpoint_and_sidecar= cross, no_new_store_or_model=True)

    def test_delayed_calculation_retains_no_fence_and_old_basis_cannot_survive_stop(self):
        c,db,cache,wire=context(self.a)
        start=time.time()
        with Store(db,cache) as view,Store(db,cache) as fence:
            def authority_defaults():
                live=c.read_result(view,wire)
                return dict(signed_read=wire,current_readback=live,
                            checkpoint_dir=self.a,may_release=lambda:True)
            # The signature/receipt/companion all come from the actual Store;
            # there is deliberately no proposal or model inside capture.
            with fence.tx():
                common=authority_defaults()
                basis=capture_advice_basis(c,view,fence,authority_revision=7,**common)
                reference=common["current_readback"]
                self.assertIsNotNone(basis)
                with self.assertRaises(Refusal):
                    revalidate_advice_basis(basis,c,view,fence,authority_revision=7,**common)

            def after_delay(revision,permit=True,checkpoint=None):
                assert not fence.db.in_transaction and not view.db.in_transaction
                with fence.tx():
                    common=authority_defaults()
                    common["may_release"]=lambda:permit
                    if checkpoint is not None:
                        common["checkpoint_dir"]=checkpoint
                    return revalidate_advice_basis(basis,c,view,fence,authority_revision=revision,**common)

            # An inert calculation can take longer than the original document
            # lease. No lease renewal or transaction spans these 35 seconds.
            delayed=start+35
            with patch.object(time,"time",return_value=delayed):
                normal=after_delay(7)
                self.assertEqual((normal.status,normal.readback),(BOUND,reference))
                superseded=after_delay(8)
                self.assertEqual((superseded.status,superseded.advice,superseded.readback),
                                 (COUNT_ONLY,None,reference))
                foreign=after_delay(7,checkpoint=self.b)
                self.assertEqual((foreign.status,foreign.advice,foreign.readback),(COUNT_ONLY,None,reference))
                self.assertIsNone(foreign.resolve)
                with self.assertRaises(Refusal):
                    after_delay(7,permit=False)
                with Store(db,cache) as other_writer:
                    other_writer.stop(c.project)
                    with self.assertRaises(Refusal):
                        after_delay(7)
                    other_writer.stop(c.project,value=False)
                historical=after_delay(7)
                self.assertEqual((historical.status,historical.advice,historical.resolve,historical.readback),
                                 (COUNT_ONLY,None,None,reference))
                snap=view.status()
                self.assertEqual(len(snap["tasks"]),1)
                self.assertEqual(snap["tasks"][0]["attempts"],1)
                self.assertEqual(len(snap["receipts"]),1)
                self.assertEqual(view.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0],1)
        self.delayed_proof=dict(scope="DEV_SYNTHETIC_POST_CALCULATION_FRESH_RELEASE_FENCE",
          receipt_sha256=reference["receipt_sha256"],clock_offset_seconds=35,calculation_under_db_fence=False,
          same_fence_cannot_release=True,current_basis=normal.status,different_authority=superseded.status,
          foreign_companion=foreign.status,stop_resume=historical.status,authority_revocation_refuses=True,
          active_stop_refuses=True,attempts=1,leases=1,model_calls=0,additional_execution=False)

    def test_resolver_is_thread_local_but_basis_can_be_revalidated_in_another_thread(self):
        controller,db,cache,wire=context(self.a)
        before=db.read_bytes()
        probes=[]
        def claim_current():
            probes.append(True)
            return True
        def kwargs(view,auth):
            return dict(signed_read=wire,current_readback=controller.read_result(view,wire),
                        checkpoint_dir=self.a,may_release=auth)
        with ThreadPoolExecutor(max_workers=1) as next_worker:
            with Store(db,cache) as view,Store(db,cache) as fence:
                with fence.tx():
                    now=kwargs(view,claim_current)
                    advice=advice_for_current(controller,view,fence,**now)
                    basis=capture_advice_basis(controller,view,fence,authority_revision=1,**now)
                    loc=advice.advice["outils"][0]["exigence"]["source"]
                    key=loc["source"],loc["ligne"]
                    self.assertEqual(advice.resolve(*key)["repere"],loc)
                    previous=len(probes)
                    with self.assertRaisesRegex(Refusal,NO_RESULT):
                        next_worker.submit(advice.resolve,*key).result(timeout=3)
                    # A different thread does not even invoke this fence's
                    # authority callback; it must open its own connections.
                    self.assertEqual(len(probes),previous)
            def fresh_worker():
                with Store(db,cache) as view,Store(db,cache) as fence:
                    with fence.tx():
                        own=revalidate_advice_basis(basis,controller,view,fence,authority_revision=1,
                                                   **kwargs(view,lambda:True))
                        self.assertEqual(own.resolve(*key)["repere"],loc)
                        return own.status
            self.assertEqual(next_worker.submit(fresh_worker).result(timeout=5),BOUND)
        self.assertEqual(db.read_bytes(),before)

    def test_absent_truncated_untrusted_checkpoint_leaves_unchanged_counter(self):
        expected=run(self.a,self.a)
        empty=self.root/"empty"
        empty.mkdir(mode=0o700)
        truncated=self.root/"truncated"
        truncated.mkdir(mode=0o700)
        pins=self.a/"controller-pins"
        # Competing checkpoint data is never written into the original fixture dir.
        fixture.private_write(truncated/"controller-pins",pins.read_bytes())
        raw=(self.a/"sealed-checkpoint").read_bytes()
        fixture.private_write(truncated/"sealed-checkpoint",raw[:-1])
        external=self.root/"external-link"
        external.symlink_to(self.a,target_is_directory=True)
        wide=self.root/"wide"
        wide.mkdir(mode=0o700)
        fixture.private_write(wide/"sealed-checkpoint",raw)
        fixture.private_write(wide/"controller-pins",pins.read_bytes())
        (wide/"controller-pins").chmod(0o644)
        for incomplete in (empty,truncated,external,wide):
            with self.subTest(case=incomplete.name):
                out=run(self.a,incomplete)
                self.assertEqual((out["status"],out["advice"]),(COUNT_ONLY,None))
                self.assertEqual(out["receipt_sha256"],expected["receipt_sha256"])

    def test_identity_current_authority_and_reference_callback_do_not_outlive_fence(self):
        c,db,cache,wire=context(self.a)
        before=db.read_bytes()
        allowed=[True]
        foreign=run(self.b,self.b)
        with Store(db,cache) as view,Store(db,cache) as fence:
            live=c.read_result(view,wire)
            def get(w=wire, read=live):
                return advice_for_current(c,view,fence,signed_read=w,current_readback=read,
                                           checkpoint_dir=self.a,may_release=lambda:allowed[0])
            with self.assertRaisesRegex(Refusal,NO_RESULT):
                get()
            with fence.tx():
                stale={**live,"task_id":foreign["task_id"],"receipt_sha256":foreign["receipt_sha256"]}
                with self.assertRaisesRegex(Refusal,NO_RESULT):
                    get(read=stale)
                with self.assertRaises(Refusal):
                    get(w=wire+b" ")
                r=get()
                self.assertEqual(r.status,BOUND)
                self.assertIsNotNone(r.version)
                loc=r.advice["outils"][0]["exigence"]["source"]
                key=loc["source"],loc["ligne"]
                self.assertEqual(r.resolve(*key)["repere"],loc)
                with self.assertRaises(Refusal):
                    r.resolve("E09",1)
                allowed[0]=False
                with self.assertRaises(Refusal):
                    r.resolve(*key)
                with self.assertRaisesRegex(Refusal,NO_RESULT):
                    get()
                allowed[0]=True
            with fence.tx():
                # Even an active recipient and stable receipt in a later fence
                # cannot use the old prepared citation resolver.
                with self.assertRaisesRegex(Refusal,NO_RESULT):
                    r.resolve(*key)
                self.assertEqual(get().version,r.version)
        self.assertEqual(db.read_bytes(),before)
        with Store(db,cache) as view,Store(db,cache) as fence:
            with Store(db,cache) as stop:
                stop.submit("unrelated-fixture", "line_count", "inert.txt", 0, "0"*64)
                stop.stop("unrelated-fixture")
                stop.stop("unrelated-fixture",value=False)
            with fence.tx():
                self.assertEqual(advice_for_current(c,view,fence,signed_read=wire,current_readback=live,
                    checkpoint_dir=self.a,may_release=lambda:True).status,BOUND)
            with Store(db,cache) as stop:
                stop.stop(c.project)
            with fence.tx():
                with self.assertRaises(Refusal):
                    advice_for_current(c,view,fence,signed_read=wire,current_readback=live,
                                       checkpoint_dir=self.a,may_release=lambda:True)
            with Store(db,cache) as stop:
                stop.stop(c.project,value=False)
            with fence.tx():
                historical=advice_for_current(c,view,fence,signed_read=wire,current_readback=live,
                                              checkpoint_dir=self.a,may_release=lambda:True)
                self.assertEqual((historical.status,historical.advice,historical.resolve,historical.version),
                                 (COUNT_ONLY,None,None,None))
                self.assertEqual(historical.readback,live)


if __name__=="__main__":
    if len(sys.argv)==4 and sys.argv[1]=="project":
        child(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        unittest.main()
