"""Independent historical receipt-only policy transition check."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

new=Path(sys.argv[1]).resolve(strict=True)
old=Path(sys.argv[2]).resolve(strict=True)
def blob(root,path,sha):
    b=(root/path).read_bytes()
    assert hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()==sha,path
common={"dev/m03/check_textual_policy_transition.py":"ad5b0c3a0d2e00ad13ac652ba9274d94eb4ea27b",
        "jarvis/authorized_advice_readback.py":"75e6f0f9e0bb5b9aa3ba2a2a9d4965a4ab84f737",
        "jarvis/authorized_advice_wake.py":"26bcaea353af3bf5ab3b16e13daa348c86f7495c",
        "dev/m04/textual_evidence_cards.py":"1c78275065f4c2009bd48509c8cd63cb945482e7",
        "dev/m04/bound_tool_advice.py":"1b545de16901b32c5cdf0b48dc924f34706b2a89",
        "tests/test_m03_authorized_textual_profile.py":"7172c64284dad280bc384fda523b25f57861b98b"}
historical={"jarvis/authorized_advice_wake.py":"74c83c37ef19743be2af7b430e23d345bc93aadc",
    "dev/m04/textual_evidence_cards.py":"48308d1e0702d7c2b51432cf8fb26410e976111d",
    "dev/m04/bound_tool_advice.py":"1ac677855c21a9964d125043e95f46dddc3dff9b",
    "tests/test_m03_authorized_textual_profile.py":"ffff743e870bbe2b869bf18310cd3b621f8215c7"}
for p,v in common.items():blob(new,p,v)
for p,v in historical.items():blob(old,p,v)
sys.path.insert(0,str(new))
from jarvis.authorized_advice_readback import COUNT_ONLY
from jarvis.model import strict_json
from tests.test_m03_authorized_textual_profile import NativeTextualSelectionTest,fixture,run
with tempfile.TemporaryDirectory(prefix="m06-textual-policy-history-only-") as work:
    t=NativeTextualSelectionTest()
    t.root=Path(work)
    job,source,wire,pin=t.prepare("old-real-worker","relabelled")
    child=subprocess.run([sys.executable,"-IB","-c","import sys; sys.path.insert(0,sys.argv[1]); "
        "from pathlib import Path; from tests.test_m03_authorized_advice_wake import child_wake; "
        "child_wake(Path(sys.argv[2]),textual_evidence_request_sha256=sys.argv[3])",
        str(old),str(job),pin],cwd=old,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
        start_new_session=True,timeout=22)
    assert child.returncode==0,child.stderr.decode(errors="replace")
    witness=strict_json(child.stdout)
    assert witness["companion"]==["PRIVATE_COMPANION_CHECKPOINTED"]
    assert "trusted_textual_policy" not in strict_json((job/"controller-pins").read_bytes())
    raw_files=("native.db","sealed-checkpoint","controller-pins")
    before={n:(job/n).read_bytes() for n in raw_files}
    snap=t.snapshot(job)
    phase,attempts,leases,receipts=snap
    assert phase=="DONE_VERIFIED" and attempts==leases==len(receipts)==1
    native=strict_json(receipts[0]["evidence"])["receipt_sha256"]
    shutil.rmtree(source["checkout"])
    fixture.private_write(job/"read-wire",wire)
    current=run(job,"read",pin)
    assert current.returncode==0,current.stderr.decode(errors="replace")
    b=strict_json(current.stdout)
    assert b["receipt_sha256"]==native and b["status"]==COUNT_ONLY and b["decision"] is None
    assert t.snapshot(job)==snap and all((job/n).read_bytes()==v for n,v in before.items())
    print(json.dumps({"scope":"DEV_SYNTHETIC_OLD_POLICY_READBACK_ONLY","pins_verified":len(common)+len(historical),
       "reader_status":b["status"],"native_receipt":native,"counts":b["counts"],"old_worker_checkpoint_created":True,
       "unchanged_store_and_companion":True,"removed_source":True,"attempts":attempts,"leases":leases,
       "new_worker_wake_invoked":False,"oracle":False},sort_keys=True))
