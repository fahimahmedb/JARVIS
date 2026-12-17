"""Exercise the existing M04 document handler through pinned Hermes registry.

A local DEV executable: synthetic bytes, no inference/provider/server, no service
or Oracle access. Does not set the Hermes hosted-mode policy/discovery settings.
Run in a fresh process with a disposable HOME and HERMES_HOME, from the M04 tree.
"""
import argparse
import hashlib
import importlib
import os
from pathlib import Path
import platform
import sys
import subprocess
import uuid

from dev.m04.document_canary import Case
from jarvis.core import Refusal, canonical, digest
from jarvis.hermes_document import bind_document_tool, TOOL_NAME
from jarvis.memory import DocumentGrant, pinned_document_from_bytes
from jarvis.model import strict_json

PINS = {
    "tools/registry.py":"6589558de2ccc474d7668315ba98f121f5084ec7ff504b61e6ab96c16c856942",
    "tools/arg_validation.py":"6bdcc9f422801ac4a9102da1493bd063973e3f8e3cf804f2e3da573881ea4567",
    "tools/context.py":"217b1a10326091a8e51cdf9c78fb829f49dab98bf8e630edff69dbc4a04d7995",
    "hermes_constants.py":"5aaf184cec67d09a83afdde557e70233ce67f9460c2bf6921fe60b67ba2e1440",
}
UPSTREAM = "750c82d8c6ea29fe0d431cd71d4baef86692eb64"


def require(x):
    if not x:
        raise Refusal("DOCUMENT_BRIDGE_REHEARSAL")


def get_registry(root):
    root=Path(root).resolve(strict=True)
    git = ["git","--no-optional-locks","-C",str(root)]
    require(subprocess.check_output(git+["rev-parse","--verify","HEAD"],stderr=subprocess.DEVNULL).decode().strip()==UPSTREAM)
    require(not subprocess.check_output(git+["status","--porcelain","--untracked-files=all"],stderr=subprocess.DEVNULL))
    for name,pin in PINS.items():
        p=root/name
        require(p.resolve(strict=True)==p and digest(p.read_bytes())==pin)
    # This adds the explicitly supplied upstream checkout only for this process.
    sys.path.insert(0,str(root))
    native=importlib.import_module("tools.registry")
    for mod,path in (("tools.registry","tools/registry.py"),
                     ("tools.context","tools/context.py"),
                     ("tools.arg_validation","tools/arg_validation.py"),
                     ("hermes_constants","hermes_constants.py")):
        loaded=importlib.import_module(mod)
        require(Path(loaded.__file__).resolve()==root/path)
    return native


def exercise(native, *, count, scope, lookup="page"):
    case=Case(count,uuid.uuid4().hex)
    raw=case.bytes()
    sha=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\x00"+raw).hexdigest()
    permitted=case.expected_call()
    grant=DocumentGrant(permitted["project"],permitted["commit"],((permitted["path"],sha),))
    called=[]
    def read(active_grant,path):
        require(active_grant is grant and path==permitted["path"])
        called.append(path)
        return pinned_document_from_bytes(grant,path,sha,raw)
    args={k:permitted[k] for k in ("path","commit","index")}
    if lookup == "search":
        args.pop("index")
        args["find_many"]=["PREVU=","VERIFIE=","ACTIVE="]
    else:
        require(lookup=="page")
    require(native.registry.get_entry(TOOL_NAME) is None)
    with bind_document_tool(native,scope=str(scope),grant=grant,reader=read,is_running=lambda:True) as name:
        require(name==TOOL_NAME and native.current_session_tool_scope()==str(scope))
        require(native.registry.get_entry(name) is not None)
        definitions = native.registry.get_definitions({name},quiet=True)
        require(len(definitions)==1 and definitions[0]["function"]["name"]==name
                and definitions[0]["function"]["parameters"]["properties"]["path"]["enum"]==[permitted["path"]])
        wire=native.registry.dispatch(name,args)
        result=strict_json(wire)
        require(type(result) is dict and result.get("source_sha256")==digest(raw)
                and result.get("path")==permitted["path"] and result.get("commit")==permitted["commit"])
        if lookup=="page":
            require(result.get("index")==0 and result.get("text")==raw.decode())
            lines=result["text"].split("\n")
        else:
            searches=result["searches"]
            require([q["query"] for q in searches]==args["find_many"]
                    and [q["matching_lines"] for q in searches]==[1,1,0]
                    and searches[0]["matches"][0]["line"]==2 and searches[1]["matches"][0]["line"]==3
                    and result["model_coverage"]=="EXCERPTS_ONLY")
            lines=[searches[1]["matches"][0]["excerpt"]]
        # Consume the actual returned field; it must change when the document changes.
        observed=[line.split(" ",1)[0].split("=")[1] for line in lines if line.startswith("VERIFIE=")]
        require(len(observed)==1 and observed[0]==str(count) and called==[permitted["path"]])
    require(native.registry.get_entry(TOOL_NAME,scope=str(scope)) is None)
    return {"mode":lookup,"lectures_natives":len(called),"valeur_restituee":int(observed[0]),"outil_retire":True}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--hermes-src",required=True)
    a=p.parse_args(argv)
    try:
        # Scope identifiers are not created as directories, nor is a profile modified.
        home=os.environ.get("HERMES_HOME")
        require(bool(home) and Path(home).is_absolute())
        native=get_registry(a.hermes_src)
        scope=Path(home).resolve().parent/("m04-dev-scope-"+uuid.uuid4().hex)
        results=[exercise(native,count=n,scope=scope,lookup=kind) for kind in ("page","search") for n in (3,8)]
    except (Refusal,ValueError,TypeError,KeyError,OSError,subprocess.CalledProcessError) as exc:
        print("Native document bridge check refused ("+type(exc).__name__+").",file=sys.stderr)
        return 2
    except ImportError as exc:
        print("Native document bridge dependency unavailable: "+str(exc.name),file=sys.stderr)
        return 2
    print(canonical(dict(scope="LOCAL_NATIVE_REGISTRY_WITH_SYNTHETIC_DOCUMENT_ONLY",
                         original_hermes_registry_sha256=PINS["tools/registry.py"],
                         hermes_source_revision=UPSTREAM,python=platform.python_version(),
                         observed=results,model_calls=0,service_used=False,raw_document_published=False)))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
