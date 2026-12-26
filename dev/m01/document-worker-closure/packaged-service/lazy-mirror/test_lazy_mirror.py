"""Prove the old eager boot strands expired admitted work when the source is gone."""
from contextlib import redirect_stdout
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

SELF=Path(__file__).resolve()
OLD_SHA="996280ead28cf1e195dc789028b00d01f33e9a882950e97f76e60cc5a978ece5"
ENGINE="4fc85ec6bdaa56ccd9e6b9eabc1775c88bdc7090"


def need(ok,message="LAZY_INITIALIZATION_EXPECTATION"):
    if not ok:
        raise AssertionError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def harness(path):
    s=importlib.util.spec_from_file_location("wake_packager",path)
    m=importlib.util.module_from_spec(s)
    sys.modules[s.name]=m
    s.loader.exec_module(m)
    return m


def prepare(probe,app,state,receiver):
    sys.path.insert(0,str(app))
    from dev.m04 import signed_advice_restart_fixture as fixture
    h=harness(probe)
    original=fixture.signed.claims
    recorded=[]
    def limited(action,subject):
        r=original(action,subject)
        if action=="admit":
            r["expires_at"]=r["issued_at"]+4
            recorded.append(r["expires_at"])
        return r
    with patch.object(fixture.signed,"claims",side_effect=limited),redirect_stdout(io.StringIO()) as staged:
        h.configure(app,state,receiver,False)
    need(len(recorded)==1)
    options=json.loads(staged.getvalue())
    need(options["no_recipient_wire_at_work"])
    print(json.dumps({**options,"expires_at":recorded[0]}))


def snapshot(db):
    con=sqlite3.connect(db.resolve(strict=True).as_uri()+"?mode=ro",uri=True)
    try:
        row=con.execute("SELECT status,reason,attempts FROM tasks").fetchall()
        need(len(row)==1)
        return dict(status=row[0][0],reason=row[0][1],attempts=row[0][2],
                    leases=con.execute("SELECT count(*) FROM events WHERE kind='LEASED'").fetchone()[0],
                    receipts=con.execute("SELECT count(*) FROM receipts").fetchone()[0])
    finally:
        con.close()


def run(argv):
    need(os.geteuid()>0 and sys.flags.isolated)
    os.umask(0o077)
    src,manifest,old,new,probe=map(lambda s:Path(s).resolve(strict=True),argv)
    data=json.loads(manifest.read_text())
    need(data["wake_commit"]==ENGINE and sha(old.read_bytes())==OLD_SHA)
    h=harness(probe)
    runtime={k:v for k,v in data["files"].items() if k not in h.OVERLAY}
    supplemental={k:v for k,v in data["files"].items() if k in h.OVERLAY}
    with tempfile.TemporaryDirectory(prefix="m01-lazy-wake-expired-") as directory:
        root=Path(directory)
        pkg=root/h.NAME
        h.pkg(src,runtime,new.read_bytes(),pkg)
        ext=root/"extract"
        subprocess.run(["/usr/bin/dpkg-deb","-x",pkg,ext],check=True)
        app=ext/h.DIR
        need(all(h.gb((app/name).read_bytes())==pin for name,pin in runtime.items()))
        legacy=app/"legacy_eager_fixture.py"
        legacy.write_bytes(old.read_bytes())
        h.stage(src,supplemental,app)
        state=root/"state";receiver=root/"receiver"
        state.mkdir(mode=0o700);receiver.mkdir(mode=0o700)
        used=set()
        cfg=h.separate([SELF,"--produce",probe,app,state,receiver],app,used)
        pin=cfg["config_sha256"]
        db=state/"native.db"
        first=snapshot(db)
        need(first["status"]=="PENDING" and first["leases"]==0 and first["receipts"]==0)
        shutil.rmtree(state/"mirror.git")
        need(not (state/"mirror.git").exists())
        wait=max(cfg["expires_at"]-time.time()+.25,0)
        need(wait<=5)
        time.sleep(wait)
        need(time.time()>cfg["expires_at"])
        before=db.read_bytes()
        rejected=h.separate([legacy,state,pin],app,used,expected=2)
        need(rejected["status"]=="DEV_WAKE_REFUSED" and rejected["reason"]=="NATIVE_OR_IO")
        stranded=snapshot(db)
        need(stranded==first and db.read_bytes()==before,"EAGER_BOOT_DID_EFFECT")
        fixed=h.separate([app/"service_fixture.py",state,pin],app,used)
        evidence=snapshot(db)
        need(fixed["verified"]==0 and fixed["blocked"]==1 and fixed["last_result"]=="BLOCK")
        need(evidence==dict(status="BLOCK",reason="DOCUMENT_APPROVAL_EXPIRED_BEFORE_CLAIM",
                            attempts=0,leases=0,receipts=0),"NATIVE_EXPIRY_NOT_CONSUMED")
        need(not (state/"mirror.git").exists() and not (state/"sealed-checkpoint").exists()
             and not (state/"controller-pins").exists())
        bundle=sha(pkg.read_bytes())
    need(not root.exists())
    print(json.dumps({"schema":"JARVIS-M01-LAZY-MIRROR-BOOT-DEV/1","worker_pin":ENGINE,
      "archive_sha256":bundle,"old_entry_sha256":OLD_SHA,"new_entry_sha256":sha(new.read_bytes()),
      "before":dict(process_exit=2,reply=rejected,state=stranded,store_bytes_unchanged=True),
      "after":dict(process_exit=0,reply=fixed,state=evidence),"mirror_absent_in_both_runs":True,
      "producer_grant_expired_before_both_runs":True,"test_workspaces_cleaned":True,
      "systemd_real":False,"oracle_or_model":False},sort_keys=True,indent=2))


if __name__=="__main__":
    if sys.argv[1:2]==["--produce"]:
        prepare(*(Path(a).resolve(strict=True) for a in sys.argv[2:]))
    else:
        run(sys.argv[1:])
