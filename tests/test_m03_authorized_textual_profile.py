"""One trusted DEV parser selection, bound to the native signed queue request."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from dev.m04 import signed_advice_restart_fixture as fixture
from dev.m04.bound_tool_advice import CHALLENGE,DELIVERY,LOG,SFD,PREFIX
from dev.m04.l06_representative_fixture import TERMS
from dev.m04.l06_tool_advice import TOOLS as REQUIREMENTS
from dev.m04.run_dossier import material,PATHS,SIZES,_prepare
from dev.m04.textual_evidence_cards import HEADINGS,TABLE
from jarvis.authorized_advice_readback import BOUND,COUNT_ONLY,advice_for_current
from jarvis.core import Store,Refusal,canonical,digest
from jarvis.model import strict_json
from tests.test_m03_authorized_advice_wake import child_wake, result, READY, FACTS

HERE=Path(__file__).resolve().parents[1]
FIELDS=("documents","queries","matched_terms","distinct_matched_lines","total_occurrences")


def marker_free(root, *, mode):
    """The same seven synthetic shapes, documented formats, and no marker."""
    raw=material()
    plan=[HEADINGS["PLAN"],*TABLE,*[f"| \x60{k}\x60 | {v[0]} |" for k,v in REQUIREMENTS.items()]]
    ship=[HEADINGS["DELIVERY"],*[f"- \x60{k}\x60 : déclaré livré dans le lot." for k in REQUIREMENTS]]
    pos=[HEADINGS["TEST"],"Run: independent_good","tests/test_l06_doc.py::test_git_source PASSED"]
    neg=[HEADINGS["TEST"],"Run: independent_bad","tests/test_l06_doc.py::test_git_source FAILED"]
    if mode=="relabelled":
        records=["tests/test_l06_doc.py::test_"+name.replace(".","_")+" PASSED" for name in REQUIREMENTS]
        pos=[HEADINGS["TEST"],"Run: original_archive",*records]
        neg=[HEADINGS["TEST"],"Run: copied_archive",*reversed(records)]
    for path,rows in ((SFD,plan),(DELIVERY,ship),(LOG,pos),(CHALLENGE,neg)):
        text=("\n".join(rows)+"\n\n").encode()
        target=SIZES[PATHS.index(path)]
        assert len(text)<=target
        raw[path]=text+b" "*(target-len(text))
    assert sum(map(len,raw.values()))==696062 and all(PREFIX not in v for v in raw.values())
    repo,commit,rows=_prepare(root,raw)
    return repo,dict(owner="fixture-owner",recipient="fixture-recipient",commit=commit,
         repository="fixture/l06-advice" if mode in {"scoped","relabelled"} else "fixture/other-profile",
         files=[dict(path=x["path"],blob_oid=x["blob_oid"],sha256=x["sha256"],terms=list(terms))
                for x,terms in zip(rows,TERMS,strict=True)]),tuple(map(len,raw.values()))


def read_subject(root,pin=None):
    state=result(root)
    assert not Path(state["checkout"]).exists()
    def no_source(*_):
        raise AssertionError("Native readback reopened the source")
    ctrl=fixture.signed.runtime(root,{**state,"scope_sizes":False},factory=no_source)
    wire=(root/"read-wire").read_bytes()
    db=root/"native.db"
    before=db.read_bytes()
    with Store(db,root/"fixtures") as view,Store(db,root/"fixtures") as fence:
        with fence.tx():
            live=ctrl.read_result(view,wire)
            answer=advice_for_current(ctrl,view,fence,signed_read=wire,current_readback=live,
                                       checkpoint_dir=root,may_release=lambda:True,
                                       textual_evidence_request_sha256=pin)
            facts=[]
            test=None
            if answer.advice is not None:
                item=next(x for x in answer.advice["outils"] if x["outil"]=="git.source")
                for ref in item["test"]["sources"]:
                    got=answer.resolve(ref["source"],ref["ligne"])
                    assert got["outil"]=="git.source"
                    facts.append(got["constat"])
                test=item["test"]
            else:
                assert answer.resolve is None and answer.version is None
            receipt=live["receipt_sha256"]
            counts=[live["result"][x] for x in FIELDS]
    assert db.read_bytes()==before
    print(canonical(dict(status=answer.status,counts=counts,receipt_sha256=receipt,
                         decision=answer.advice["decision"] if answer.advice else None,
                         case_evidence=sorted(facts),test=test)))


def run(root,mode,pin=None):
    cmd=[sys.executable,"-B","-m","tests.test_m03_authorized_textual_profile",mode,str(root)]
    if pin is not None:
        cmd.append(pin)
    return subprocess.run(cmd,cwd=HERE,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE,start_new_session=True,timeout=22)


class NativeTextualSelectionTest(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(prefix="m03-native-textual-profile-")
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)

    def prepare(self,label,mode="scoped"):
        root=self.root/label
        root.mkdir(mode=0o700)
        with patch.object(fixture,"make",marker_free):  # fixture byte generator only
            _,_,state=fixture.initial(root,mode=mode)
        wire=(root/"read-wire").read_bytes()
        (root/"read-wire").unlink()
        pin=digest(canonical(state["request"]).encode())
        self.assertNotIn("profile",state["request"])
        return root,state,wire,pin

    def snapshot(self,root):
        with Store(root/"native.db",root/"fixtures") as s:
            task,=s.status()["tasks"]
            leases=s.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0]
            rr=s.status()["receipts"]
            return task["status"],task["attempts"],leases,rr

    def expect_refusal(self,r,pin):
        out=run(r,"wake",pin)
        self.assertEqual(out.returncode,2,out.stderr.decode())
        self.assertEqual(strict_json(out.stdout)["refusal"],"DOCUMENT_COMPANION_PROFILE_SUBJECT_MISMATCH")
        self.assertEqual(self.snapshot(r),("PENDING",0,0,[]))
        self.assertFalse((r/"sealed-checkpoint").exists())

    def wake_and_read(self,root,state,wire,pin):
        out=run(root,"wake",pin)
        self.assertEqual(out.returncode,0,out.stderr.decode())
        wake=strict_json(out.stdout)
        self.assertEqual((wake["verified"],wake["verified_source_reads"]),(1,7))
        self.assertEqual(wake["companion"],[READY] if pin is not None else [FACTS])
        status,attempt,leasing,rr=self.snapshot(root)
        self.assertEqual((status,attempt,leasing,len(rr)),("DONE_VERIFIED",1,1,1))
        saved=strict_json(rr[0]["evidence"])
        shutil.rmtree(state["checkout"])
        fixture.private_write(root/"read-wire",wire)
        out=run(root,"read",pin)
        self.assertEqual(out.returncode,0,out.stderr.decode())
        answer=strict_json(out.stdout)
        self.assertEqual(answer["receipt_sha256"],saved["receipt_sha256"])
        self.assertEqual(self.snapshot(root),(status,attempt,leasing,rr))
        return answer

    def test_exact_opt_in_changes_only_the_available_evidence_not_identity_or_counts(self):
        chosen,s,w,pin=self.prepare("chosen")
        self.expect_refusal(chosen,"0"*64)
        candidate=self.wake_and_read(chosen,s,w,pin)
        self.assertEqual(candidate["status"],BOUND)
        self.assertEqual(candidate["case_evidence"],["FAIL","PASS"])
        self.assertEqual(candidate["decision"],"ABSTENTION_SUR_PREUVES_CONTRADICTOIRES")
        unconfigured=run(chosen,"read")
        self.assertEqual(unconfigured.returncode,0,unconfigured.stderr.decode())
        downgraded=strict_json(unconfigured.stdout)
        self.assertEqual((downgraded["status"],downgraded["receipt_sha256"],downgraded["counts"]),
                         (COUNT_ONLY,candidate["receipt_sha256"],candidate["counts"]))

        default,s,w,_pin=self.prepare("default")
        previous=self.wake_and_read(default,s,w,None)
        self.assertEqual(previous["status"],COUNT_ONLY)
        self.assertEqual(previous["counts"],candidate["counts"])
        self.assertIsNone(previous["decision"])
        self.text_proof={"scope":"DEV_SYNTHETIC_L06_EXPLICIT_PROFILE",
          "wrong_subject_initially_refused_before_any_lease":True,
          "exact_opt_in":candidate,"without_opt_in":previous,
          "leases_per_admitted_fixture":1,"attempts_per_admitted_fixture":1,
          "checkout_removed_before_authenticated_read":True,"admission_or_wire_format_changed":False,
          "monkeypatch_in_worker_decision":False,"host":False,"oracle":False,"model":False}

    def test_exact_digest_cannot_enable_this_profile_on_another_repository(self):
        other,_,_,pin=self.prepare("out-of-scope","out-of-scope")
        self.expect_refusal(other,pin)


if __name__=="__main__":
    if len(sys.argv)>2:
        mode,root=sys.argv[1],Path(sys.argv[2])
        try:
            if mode=="wake":
                child_wake(root,textual_evidence_request_sha256=sys.argv[3] if len(sys.argv)==4 else None)
            elif mode=="read":
                read_subject(root,sys.argv[3] if len(sys.argv)==4 else None)
            else:
                raise ValueError(mode)
        except Refusal as exc:
            print(canonical({"refusal":str(exc)}))
            raise SystemExit(2)
    else:
        unittest.main()
