"""M06 independent same-recipient-key readback isolation in the M04 signed DEV fixture."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import types
from unittest.mock import patch

PINS={
    "jarvis/authorized_advice_wake.py": "dca6907e75d44fb6187552510922e047c520ae0e",
    "dev/m04/bound_tool_advice_fixture.py": "575aa8107650532cc14f9034e666da11a51bfc5d",
    "dev/m04/git_document_fixture.py": "58ad1792aeaa8ad4ee4e6cf48fe416d250857e3c",
    "jarvis/authorized_advice_readback.py": "75e6f0f9e0bb5b9aa3ba2a2a9d4965a4ab84f737",
    "jarvis/authorized_documents.py": "af2cb1c4c285cd7ffd3d5659173fecc6153264cb",
    "jarvis/core.py": "b61ec5e8df9a3189d8d0209a041268cc4aa8511e",
    "dev/m04/two_project_advice_schedule_fixture.py": "9b59c7e12d3f94f20d36ebaa4c40e6419ffe853d"
}

def oid(blob):
    return hashlib.sha1(f"blob {len(blob)}\0".encode()+blob).hexdigest()

def verify(root, fixture_file=None):
    root=root.resolve(strict=True)
    for name,pin in PINS.items():
        p=(root/name).resolve(strict=True)
        is_overlay=name=="dev/m04/two_project_advice_schedule_fixture.py" and fixture_file is not None
        if is_overlay:
            p=fixture_file.resolve(strict=True)
        assert (is_overlay or p.is_relative_to(root)) and oid(p.read_bytes())==pin,name
    sys.path.insert(0,str(root))
    if fixture_file is not None:
        key="dev.m04.two_project_advice_schedule_fixture"
        mod=types.ModuleType(key)
        mod.__file__=str(fixture_file)
        mod.__package__="dev.m04"
        sys.modules[key]=mod
        exec(compile(fixture_file.read_bytes(),str(fixture_file),"exec"),mod.__dict__)
    from dev.m04 import two_project_advice_schedule_fixture as order
    from jarvis.authorized_advice_readback import BOUND,COUNT_ONLY,advice_for_current
    from jarvis.authorized_advice_wake import AdviceWakeSchedule,READY
    from jarvis.core import Store,Refusal
    with tempfile.TemporaryDirectory(prefix="m06-same-test-recipient-key-") as raw:
        loc=Path(raw).resolve()
        fixtures=loc/"fixtures";fixtures.mkdir(mode=0o700)
        db=loc/"native.db"
        with Store(db,fixtures,create=True):
            pass
        keydir=loc/"only-one-recipient-key";keydir.mkdir(mode=0o700)
        setup=order.signed.setup_key
        common_pub=keydir/"recipient-common.pub"
        common_priv=setup(keydir,common_pub,"recipient-common")
        def same(private_dir,pub,name):
            if name!="recipient": return setup(private_dir,pub,name)
            ad=private_dir/"recipient.pem"
            shutil.copyfile(common_priv,ad);ad.chmod(0o600)
            shutil.copyfile(common_pub,pub)
            return ad
        with patch.object(order.signed,"setup_key",side_effect=same):
            a=order.setup_scope(loc,db,"fixture-alpha","contradiction")
            b=order.setup_scope(loc,db,"fixture-beta","copy")
        assert (a["home"]/"recipient.pub").read_bytes()==(b["home"]/"recipient.pub").read_bytes()
        assert (a["home"]/"owner.pub").read_bytes()!=(b["home"]/"owner.pub").read_bytes()
        shutil.rmtree(keydir)
        assert not any((scope["home"]/"fixture-keys").exists() for scope in (a,b))
        group=AdviceWakeSchedule(tuple((j["controller"],j["wake"]) for j in (a,b)))
        with Store(db,fixtures) as st:
            for j in (a,b):
                assert j["controller"].admit(st,j["admit_wire"])["status"]=="PENDING"
            ran=[]
            for _ in range(2):
                out=group.cycle(order.signed.supervisor(st))
                assert out["execution"]["status"]=="DONE_VERIFIED" and out["companion"]==READY
                ran.append(out["execution"]["task_id"])
            assert set(ran)=={u["controller"].task_id for u in (a,b)}
        for j in (a,b): shutil.rmtree(j["repo"])
        def advice(j,wire,native,view,fence,companion=None):
            return advice_for_current(j["controller"],view,fence,signed_read=wire,current_readback=native,
                  checkpoint_dir=j["checkpoint"] if companion is None else companion,may_release=lambda:True)
        def denied(expect,operation):
            try: operation()
            except Refusal as exc: assert str(exc)==expect,(expect,str(exc))
            else: raise AssertionError(expect)
        stable={}
        before=db.read_bytes()
        with Store(db,fixtures) as view,Store(db,fixtures) as fence:
            with fence.tx():
                for j in (a,b):
                    stable[j["project"]]=j["controller"].read_result(view,j["read"])
                facts=[stable[j["project"]] for j in (a,b)]
                assert facts[0]["result"]==facts[1]["result"] and facts[0]["receipt_sha256"]!=facts[1]["receipt_sha256"]
                for j,k,expected in ((a,b,"ABSTENTION_SUR_PREUVES_CONTRADICTOIRES"),(b,a,"USAGE_REEL_NON_ETABLI")):
                    own,foreign=stable[j["project"]],stable[k["project"]]
                    r=advice(j,j["read"],own,view,fence)
                    assert r.status==BOUND and r.advice["decision"]==expected
                    # Both signatures verify with the same public key; the other request is still wrong.
                    denied("DOCUMENT_APPROVAL_SCOPE_MISMATCH",lambda:advice(j,k["read"],own,view,fence))
                    denied("DOCUMENT_RESULT_NOT_AVAILABLE",lambda:advice(j,j["read"],foreign,view,fence))
                    assert advice(j,j["read"],own,view,fence,companion=k["checkpoint"]).status==COUNT_ONLY
        assert db.read_bytes()==before
        with Store(db,fixtures) as writer:
            writer.stop(a["project"]);writer.stop(a["project"],False)
        with Store(db,fixtures) as view,Store(db,fixtures) as fence:
            with fence.tx():
                assert a["controller"].read_result(view,a["read"])==stable[a["project"]]
                assert advice(a,a["read"],stable[a["project"]],view,fence).status==COUNT_ONLY
                assert advice(b,b["read"],stable[b["project"]],view,fence).status==BOUND
                assert fence.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0]==2
                assert fence.db.execute("SELECT COUNT(*) FROM receipts").fetchone()[0]==2
        print(json.dumps({"schema":"JARVIS-M06-SAME-RECIPIENT-KEY-ADVICE-REVIEW/1",
            "source_pins_validated":len(PINS),"same_public_recipient_key":True,
            "owner_keys_distinct":True,"same_counts_distinct_receipts":True,
            "crossed_validly_signed_read_refused_in_both_directions":True,
            "crossed_already_read_result_refused_in_both_directions":True,
            "crossed_companion_only_counts_in_both_directions":True,
            "stop_resume_keeps_only_counts_for_target":True,"neighbor_advice_unchanged":True,
            "document_leases":2,"no_model_route_or_oracle":True},sort_keys=True))

if __name__=="__main__":
    os.umask(0o077)
    assert os.geteuid()>0 and sys.flags.optimize==0 and len(sys.argv) in (2,3)
    verify(Path(sys.argv[1]),Path(sys.argv[2]) if len(sys.argv)==3 else None)
