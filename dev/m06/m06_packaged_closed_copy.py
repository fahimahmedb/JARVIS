"""M06 independent check: the exact extracted worker refuses a closed old copy.

Disposable same-owner synthetic fixture only. No mounted service, installation, real
restore, credentials or effect on the user's actual state. The original verified
instance stays intact; the duplicate is never admitted under a new trust identity.
"""
from pathlib import Path
import hashlib
import json
import os
import runpy
import shutil
import sqlite3
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parent
BASE=ROOT/"dev/m01/document-worker-closure/packaged-service"
MANIFEST_PIN="223e22f27cbb46707090dfbc513c083f695b70b2"
RUNNER_PIN="528664049dff5b83e4e0ff587a877145eabee68f"
ENTRY_PIN="010d3360bfacf0af212b87a3d6404adb08e9f930"
ARCHIVE="9379117615b1b59a69be155c31cd0742e74b332724cb88ab01d1846b6ebc935a"


def need(ok):
    if not ok:
        raise AssertionError("independent closed copy rehearsal failed")


def blob(raw):
    return hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()


def old_read(p):
    # Forensic read of test artefacts, never enters the native worker or grants.
    with sqlite3.connect(p.as_uri()+"?mode=ro&immutable=1",uri=True) as db:
        data=db.execute("SELECT generation,evidence FROM receipts").fetchall()
        attempted=db.execute("SELECT generation,attempts FROM tasks").fetchall()
        leased=db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0]
        return data,attempted,leased


def run():
    need(os.geteuid()>0 and sys.flags.isolated)
    os.umask(0o077)
    manifest=BASE/"service-pins.json"
    runner=BASE/"test_packaged_service.py"
    source=(BASE/"service_fixture.py").read_bytes()
    need(blob(manifest.read_bytes())==MANIFEST_PIN and blob(runner.read_bytes())==RUNNER_PIN
         and blob(source)==ENTRY_PIN)
    exact=runpy.run_path(str(runner))
    pins=json.loads(manifest.read_bytes())["files"]
    runtime={p:h for p,h in pins.items() if p not in exact["OVERLAY"]}
    fixture={p:h for p,h in pins.items() if p in exact["OVERLAY"]}
    with tempfile.TemporaryDirectory(prefix="m06-package-closed-copy-") as directory:
        root=Path(directory).resolve()
        archive=root/"fixture.deb"
        exact["pkg"](ROOT,runtime,source,archive)
        need(hashlib.sha256(archive.read_bytes()).hexdigest()==ARCHIVE)
        extract=root/"extract"
        subprocess.run(["/usr/bin/dpkg-deb","-x",archive,extract],check=True)
        app=extract/exact["DIR"]
        need((app/"service_fixture.py").read_bytes()==source)
        need(all(blob((app/p).read_bytes())==h for p,h in runtime.items()))
        exact["stage"](ROOT,fixture,app)
        case,read=root/"state",root/"read"
        case.mkdir()
        read.mkdir()
        proc_ids=set()
        cfg=exact["separate"]([runner,"--produce",app,case,read,"nominal"],app,proc_ids)["config_sha256"]
        first=exact["separate"]([app/"service_fixture.py",case,cfg],app,proc_ids)
        need(first["phase"]=="EXITED" and first["verified"]==1 and not first["recipient_authority_present"])
        db=case/"native.db"
        pins_before=[(case/name).read_bytes() for name in ("sealed-checkpoint","controller-pins")]
        rows=old_read(db)
        need(len(rows[0])==rows[2]==1 and rows[1]==[(1,1)] and rows[0][0][0]==1)
        initial=db.read_bytes()
        original_identity=(db.stat().st_dev,db.stat().st_ino)
        # Keep the original synthetic file. Copy its closed bytes into the
        # fixture path under a different inode, without generating a new grant.
        enrolled=case/"native.db.before-copy"
        db.rename(enrolled)
        shutil.copyfile(enrolled,db)
        need(db.read_bytes()==initial and (db.stat().st_dev,db.stat().st_ino)!=original_identity)
        denied=exact["separate"]([app/"service_fixture.py",case,cfg],app,proc_ids,expected=2)
        need(denied["reason"]=="DATABASE_PIN_MISMATCH")
        need(db.read_bytes()==enrolled.read_bytes()==initial and old_read(db)==old_read(enrolled)==rows)
        need(pins_before==[(case/name).read_bytes() for name in ("sealed-checkpoint","controller-pins")])
    need(not root.exists())
    print(json.dumps({"scope":"ISOLATED_DEV_EXACT_PACKAGED_WORKER_CLOSED_COPY", "archive_sha256":ARCHIVE,
                      "prior_native_receipt_still_readable":True,"copy_byte_exact":True,
                      "different_inode":True,"configured_worker_refused":True,"refusal":"DATABASE_PIN_MISMATCH",
                      "attempts_remained":1,"leases_remained":1,"generation_remained":1,
                      "checkpoint_bytes_unchanged":True,"real_restore_or_service":False,
                      "temporary_scopes_removed":True},sort_keys=True))


if __name__=="__main__":
    run()
