"""Exercise the stand-alone DEV worker with the exact M03/M04 source closure."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import probe_document_worker as h


def require(x):
    if not x:
        raise AssertionError("independent wake contract failed")


def main():
    os.umask(0o077)
    require(len(sys.argv) in (3,4))
    ref,pins=map(Path,sys.argv[1:3])
    supplied=Path(sys.argv[3]).resolve() if len(sys.argv)==4 else None
    pins=json.loads(pins.read_text())
    require(pins["candidate"]==h.REVISED)
    with tempfile.TemporaryDirectory(prefix="m01-document-fixture-") as tmp:
        cwd=Path(tmp)
        image=supplied or cwd/"app"
        if supplied is None:
            h.stage(ref.resolve(),pins,image)
            entry=image/"fixture_worker.py"
            entry.write_bytes((HERE/"fixture_worker.py").read_bytes())
        else:
            entry=image/"fixture_worker.py"
            require(not (image/"tests").exists() and all(h.gb((image/n).read_bytes())==oid
                    for n,oid in pins["files"].items() if not n.startswith("tests/")))
        sys.path.insert(0,str(image))
        harness=ref.resolve()/h.TEST
        require(h.gb(harness.read_bytes())==pins["files"][h.TEST])
        f=h.document_tool_open(harness)
        reports={}
        for case in ("execute","stop"):
            state=cwd/case
            state.mkdir()
            req,_sizes=h.prepare(f,state/"synthetic",h.SIZES)
            f._command([f.GIT,"-c","protocol.file.allow=always","clone","--bare","--no-local",
                        str(state/"synthetic"),str(state/"git-bare")])
            shutil.rmtree(state/"synthetic")
            (state/"fixtures").mkdir()
            db=state/"native.db"
            with f.Store(db,state/"fixtures",create=True):
                pass
            s=db.stat()
            native_config={"db_identity":[s.st_dev,s.st_ino],"request":req,"bare":True,
                           "scope_sizes":True,"max_file_bytes":661023}
            with tempfile.TemporaryDirectory(prefix="keys-",dir=cwd) as keys:
                owner=f.setup_key(Path(keys),state/"owner.public.pem","owner")
                recp=f.setup_key(Path(keys),state/"recipient.public.pem","recipient")
                pending=f.signed(owner,f.claims("admit",req))
                response_name=f.signed(recp,f.claims("read",req))
            producer=f.make_verifier(state/"owner.public.pem")
            recipient=f.make_verifier(state/"recipient.public.pem")
            config={"schema":"JARVIS-M01-DOC-WORKER-DEV/1","uid":os.geteuid(),
                    "database_device_inode":[s.st_dev,s.st_ino],"owner_key_sha256":producer.public_key_sha256,
                    "recipient_key_sha256":recipient.public_key_sha256,"audience":f.AUDIENCE,
                    "request":req,"max_file_bytes":661023}

            def use_config(c):
                raw=(json.dumps(c,sort_keys=True)+"\n").encode()
                (state/"worker.json").write_bytes(raw)
                return hashlib.sha256(raw).hexdigest()

            def run(action,pin,ok=True):
                out,proc=h.invoke([entry,action,"--dev-state",state,"--configuration-sha256",pin],
                                  cwd,required=ok)
                require(proc["exit"] in (0,2) and proc["process_group_clean"])
                return json.loads(out),proc["exit"]

            refusals={}
            val=use_config(config)
            if case=="execute":
                db_before=db.read_bytes()
                require(run("check",val)[0]["status"]=="DEV_CONFIGURATION_CHECKED")
                cases={"bad-pin":(config,"0"*64,"CONFIG_PIN_MISMATCH"),
                       "stale-db-anchor":({**config,"database_device_inode":[s.st_dev,s.st_ino+1]},None,"DATABASE_PIN_MISMATCH"),
                       "wrong-recipient-key":({**config,"recipient_key_sha256":producer.public_key_sha256},None,"TRUST_KEY_PIN_MISMATCH"),
                       "non-fixture-repo":({**config,"request":{**req,"repository":"example/production"}},None,"SYNTHETIC_REQUEST_REQUIRED"),
                       "wrong-bytes-same-label":({**config,"request":{**req,"files":[{**req["files"][0],"sha256":"0"*64},*req["files"][1:]]}},None,"SYNTHETIC_DOCUMENT_SET_REQUIRED")}
                for name,(bad,pin,expected) in cases.items():
                    computed=use_config(bad)
                    got,code=run("wake",pin or computed,ok=False)
                    require(code==2 and got["reason"]==expected)
                    refusals[name]=got["reason"]
                require(db.read_bytes()==db_before and not db.with_suffix(".scheduler.lock").exists())
            val=use_config(config)
            ctrl=f.runtime(state,native_config)
            with f.Store(db,state/"fixtures") as store:
                require(ctrl.admit(store,pending)["status"]=="PENDING")
                if case=="stop":
                    store.stop(value=True)
            result,code=run("wake",val)
            require(code==0 and result["phase"]=="EXITED")
            with f.Store(db,state/"fixtures") as store:
                snap=store.status()
                if case=="execute":
                    response=ctrl.read_result(store,response_name)
                    require(result["verified"]==1 and len(snap["receipts"])==1 and
                            response["result"]["documents"]==7 and response["result"]["queries"]==19)
                    receipt=response["receipt_sha256"]
                else:
                    require(result["reason"]=="GLOBAL_STOP" and snap["global_stop"] and
                            snap["tasks"][0]["attempts"]==0 and not snap["receipts"])
                    receipt=None
            require(hashlib.sha256(entry.read_bytes()).digest()==hashlib.sha256((HERE/"fixture_worker.py").read_bytes()).digest())
            reports[case]={"exit":code,"scheduler":result,"refusals":refusals,"receipt_sha256":receipt}
    require(not cwd.exists())
    print(json.dumps({"candidate":pins["candidate"],"device":"isolated DEV","systemd":False,"oracle":False,
                      "private_scratch_removed":True,"using_extracted_archive":supplied is not None,"worker_sha256":hashlib.sha256((HERE/"fixture_worker.py").read_bytes()).hexdigest(),
                      "scenarios":reports},sort_keys=True,indent=2))


if __name__=="__main__":
    main()
