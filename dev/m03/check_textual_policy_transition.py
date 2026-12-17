"""One real old worker's checkpoint and one new controlled textual worker."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from jarvis.authorized_advice_readback import BOUND,COUNT_ONLY,TEXTUAL_ADVICE_POLICY
from jarvis.model import strict_json
from tests.test_m03_authorized_textual_profile import NativeTextualSelectionTest,fixture,run

# Only code from the earlier immutable DEV fixture, no live database stock.
OLD={
    "jarvis/authorized_advice_wake.py":"74c83c37ef19743be2af7b430e23d345bc93aadc",
    "dev/m04/textual_evidence_cards.py":"48308d1e0702d7c2b51432cf8fb26410e976111d",
    "dev/m04/bound_tool_advice.py":"1ac677855c21a9964d125043e95f46dddc3dff9b",
    "tests/test_m03_authorized_textual_profile.py":"ffff743e870bbe2b869bf18310cd3b621f8215c7",
}


def check(previous):
    for name,pin in OLD.items():
        raw=(previous/name).read_bytes()
        assert hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()==pin,name
    with tempfile.TemporaryDirectory(prefix="m03-policy-transition-") as directory:
        stage=Path(directory).resolve()
        t=NativeTextualSelectionTest()
        t.root=stage
        old,state,wire,pin=t.prepare("already-done","relabelled")
        done=subprocess.run([sys.executable,"-IB","-c",
              "import sys; sys.path.insert(0,sys.argv[1]); "
              "from pathlib import Path; "
              "from tests.test_m03_authorized_advice_wake import child_wake; "
              "child_wake(Path(sys.argv[2]),textual_evidence_request_sha256=sys.argv[3])",
              str(previous),str(old),pin],cwd=previous,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
              stdin=subprocess.DEVNULL,start_new_session=True,timeout=22)
        assert done.returncode==0,done.stderr.decode(errors="replace")
        assert strict_json(done.stdout)["companion"]==["PRIVATE_COMPANION_CHECKPOINTED"]
        assert "trusted_textual_policy" not in strict_json((old/"controller-pins").read_bytes())
        status,attempt,leasing,rr=t.snapshot(old)
        assert status=="DONE_VERIFIED" and attempt==leasing==len(rr)==1
        native=strict_json(rr[0]["evidence"])["receipt_sha256"]
        before={p:(old/p).read_bytes() for p in ("native.db","sealed-checkpoint","controller-pins")}
        # The test wrapper has no recipient wire until after the second poll
        # of the already-done job. Then remove the mirror before any readback.
        repeated=run(old,"wake",pin)
        assert repeated.returncode==0,repeated.stderr.decode(errors="replace")
        assert strict_json(repeated.stdout)["verified"]==0
        shutil.rmtree(state["checkout"])
        fixture.private_write(old/"read-wire",wire)
        reopened=run(old,"read",pin)
        assert reopened.returncode==0,reopened.stderr.decode(errors="replace")
        kept=strict_json(reopened.stdout)
        assert kept["receipt_sha256"]==native and kept["status"]==COUNT_ONLY and kept["decision"] is None
        assert t.snapshot(old)==(status,attempt,leasing,rr)
        assert all((old/p).read_bytes()==v for p,v in before.items())

        new,ns,nw,np=t.prepare("fresh-separate-fixture","relabelled")
        correct=t.wake_and_read(new,ns,nw,np)
        assert correct["status"]==BOUND and correct["counts"]==kept["counts"]
        assert correct["test"]["etat"]=="POSITIF_CONSIGNE" and correct["test"]["preuves_distinctes"]==1
        assert len(correct["test"]["sources"])==1
        assert strict_json((new/"controller-pins").read_bytes())["trusted_textual_policy"]==TEXTUAL_ADVICE_POLICY
        unconfigured=run(new,"read")
        assert unconfigured.returncode==0,unconfigured.stderr.decode(errors="replace")
        assert strict_json(unconfigured.stdout)["status"]==COUNT_ONLY
    assert not stage.exists()
    return dict(schema="JARVIS-M03-TEXTUAL-POLICY-LINEAGE-DEV/1",old_actual_worker="7663408aa4e011efa1aab95f09d136c6304c309c",
        old_native_receipt_sha256=native,old_companion_unlabelled=True,old_policy_after_reopen=kept,
        fresh_fixture=correct,current_textual_policy=TEXTUAL_ADVICE_POLICY,old_case_same_lease_and_artifacts=True,
        old_case_reperformed=False,configured_policy_needed_for_new_advice=True,
        source_removed_before_read=True,oracle=False,model=False,iphone=False,worker_installed=False)


if __name__=="__main__":
    assert sys.flags.optimize==0 and len(sys.argv)==2
    print(json.dumps(check(Path(sys.argv[1]).resolve(strict=True)),sort_keys=True,indent=2))
