"""Controlled synthetic Git-to-task pipeline; never reads real project repositories."""
from __future__ import annotations
import argparse
import json
import sqlite3
import sys
import time
from pathlib import Path
from .__main__ import VAR
from .core import Store, Refusal, SAFE_NAME, read_fixture, canonical, digest
from .daemon import serve
from .memory import GitMemory
from .model import strict_json, LocalBackend
from .supervisor import Supervisor

def synthetic_id(value):
    return isinstance(value,str) and value.startswith("synthetic-") and SAFE_NAME.fullmatch(value) is not None

class UnavailableMemory:
    def __init__(self,project,reason):
        self.project=project; self.reason=reason
    def snapshot(self):
        raise Refusal(self.reason)

class AuditedLocalBackend:
    """Synthetic-only trace of actual backend proposals, without response text or secrets."""
    def __init__(self, backend):
        self.backend=backend
    def propose(self,candidates):
        start=time.monotonic()
        trace={"model":self.backend.model,"candidate_sha256":digest(canonical(candidates).encode()),
               "candidate_ids":[c["task_id"] for c in candidates]}
        try:
            result=self.backend.propose(candidates)
            trace.update(status="VALID_PROPOSAL",proposal=result)
            return result
        except Refusal as exc:
            trace.update(status="REFUSED",reason=str(exc))
            raise
        finally:
            trace["elapsed_seconds"]=round(time.monotonic()-start,3)
            print("REAL_MODEL_TRACE "+json.dumps(trace,sort_keys=True),file=sys.stderr,flush=True)

class Workspace:
    def __init__(self,name,base=VAR):
        if not synthetic_id(name):
            raise Refusal("SYNTHETIC_WORKSPACE_REQUIRED")
        base=Path(base)
        root=base/name
        if base.is_symlink() or root.is_symlink() or not root.is_dir() or root.resolve().parent!=base.resolve():
            raise Refusal("WORKSPACE_NOT_ADMITTED")
        self.root=root
        self.repos=root/"repos"
        self.cache=root/"cache"
        self.db=root/"state.sqlite"
        for p in (self.repos,self.cache):
            if p.is_symlink() or not p.is_dir():
                raise Refusal("WORKSPACE_DIRECTORY_NOT_ADMITTED")
        self.catalog()
    def catalog(self):
        raw=read_fixture(self.root,"catalog.json")
        if len(raw)>16384:
            raise Refusal("CATALOG_TOO_LARGE")
        value=strict_json(raw)
        if not isinstance(value,dict) or set(value)!={"projects"} or not isinstance(value["projects"],list) or not 1<=len(value["projects"])<=10:
            raise Refusal("INVALID_WORKSPACE_CATALOG")
        seen=set();repos=set()
        for p in value["projects"]:
            if not isinstance(p,dict) or set(p)!={"repo","project"} or not synthetic_id(p["repo"]) or not synthetic_id(p["project"]) or p["project"] in seen or p["repo"] in repos:
                raise Refusal("INVALID_WORKSPACE_PROJECT")
            seen.add(p["project"]);repos.add(p["repo"])
        return value["projects"]
    def step(self,store,backend=None):
        memories=[]
        for p in self.catalog():
            try:
                memories.append(GitMemory(self.repos,p["repo"],p["project"]))
            except (Refusal,OSError,ValueError) as exc:
                memories.append(UnavailableMemory(p["project"],str(exc)))
        return Supervisor(store,memories,backend=backend).cycle()
    def status(self,store):
        snapshot=store.status()
        snapshot["origins"]={t["id"]:store.provenance(t["id"]) for t in snapshot["tasks"]}
        heartbeat=self.db.with_suffix(".scheduler.json")
        snapshot["scheduler_last_observation"]=strict_json(read_fixture(self.root,heartbeat.name)) if heartbeat.exists() else None
        snapshot["scheduler_liveness"]="NOT_ASSERTED_FROM_HEARTBEAT"
        return snapshot

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace",required=True)
    sp=parser.add_subparsers(dest="command",required=True)
    for name in ("init","status"):
        sp.add_parser(name)
    for name in ("stop","resume"):
        p=sp.add_parser(name);p.add_argument("--project")
    p=sp.add_parser("run")
    p.add_argument("--interval",type=float,default=5)
    p.add_argument("--batch",type=int,default=1)
    p.add_argument("--max-wakes",type=int,default=10)
    p.add_argument("--local-model")
    p.add_argument("--model-port",type=int)
    args=parser.parse_args()
    try:
        w=Workspace(args.workspace)
        if args.command=="init":
            with Store(w.db,w.cache,create=True):
                result={"status":"INITIALIZED"}
        elif args.command=="run":
            if (args.local_model is None)!=(args.model_port is None):
                raise Refusal("MODEL_CONFIG_PAIR_REQUIRED")
            backend=AuditedLocalBackend(LocalBackend(args.local_model,args.model_port,timeout=120,max_tokens=512,wall_timeout=180)) if args.local_model is not None else None
            result=serve(w.db,w.cache,args.interval,args.batch,args.max_wakes,step=lambda store:w.step(store,backend),stop_on_admission_refusal=backend is not None)
        else:
            with Store(w.db,w.cache) as store:
                if args.command=="status":
                    result=w.status(store)
                else:
                    if args.project is not None and not synthetic_id(args.project):
                        raise Refusal("SYNTHETIC_PROJECT_REQUIRED")
                    store.stop(args.project,args.command=="stop")
                    result={"status":args.command.upper()}
        print(json.dumps(result,ensure_ascii=False,sort_keys=True))
        return 0
    except (Refusal,OSError,sqlite3.Error,ValueError,TypeError) as exc:
        print(json.dumps({"status":"BLOCK","reason":str(exc)}),file=sys.stderr)
        return 2
if __name__=="__main__":
    sys.exit(main())
