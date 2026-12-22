"""One Oracle systemd wake in an isolated synthetic workspace. No real-project access."""
from __future__ import annotations
import argparse
import json
import os
import platform
import pwd
import re
import socket
import sys
from pathlib import Path
from .core import Store,Refusal
from .daemon import serve
from .model import LocalBackend
from .pilot import Workspace,AuditedLocalBackend

ROOT=Path(__file__).resolve().parents[1]
STATE=Path("/var/lib/jarvis")
WORKSPACE="synthetic-oracle-canary"
RETIRED_MODELS=frozenset({"gpt-oss-10.2b-q4-k-m"})
RETIRED_MODEL_FAMILIES=frozenset({"gpt-oss"})
DEFAULT_MODEL_PORT=8080

def is_retired_model(model: str) -> bool:
    """Return True for any retired historical model ID or family variant."""
    lowered = model.strip().lower()
    return lowered in RETIRED_MODELS or any(family in lowered for family in RETIRED_MODEL_FAMILIES)

def resolve_model_config(model: str | None = None, port: int | str | None = None) -> tuple[str, int]:
    """Require an explicit non-retired model and validated loopback port."""
    chosen = os.environ.get("JARVIS_MODEL") if model is None else model
    if not isinstance(chosen, str) or not chosen.strip():
        raise Refusal("EXPLICIT_MODEL_REQUIRED")
    chosen = chosen.strip()
    if is_retired_model(chosen):
        raise Refusal("HISTORICAL_MODEL_RETIRED")
    raw_port = os.environ.get("JARVIS_MODEL_PORT") if port is None else port
    if raw_port is None or (isinstance(raw_port, str) and not raw_port.strip()):
        resolved_port = DEFAULT_MODEL_PORT
    elif type(raw_port) is int:
        resolved_port = raw_port
    elif isinstance(raw_port, str) and re.fullmatch(r"[0-9]+", raw_port.strip()):
        resolved_port = int(raw_port.strip())
    else:
        raise Refusal("INVALID_MODEL_PORT")
    if not 1 <= resolved_port <= 65535:
        raise Refusal("INVALID_MODEL_PORT")
    # Reuse LocalBackend validation (MODEL regex, bounds) without making a network call.
    LocalBackend(chosen, resolved_port, timeout=120, max_tokens=512, wall_timeout=180)
    return chosen, resolved_port

def require_target(release):
    if socket.gethostname()!="quant-p0-targer" or platform.machine()!="aarch64":
        raise Refusal("ORACLE_TARGET_REQUIRED")
    if os.getuid()==0 or pwd.getpwuid(os.getuid()).pw_name!="jarvis":
        raise Refusal("DEDICATED_JARVIS_USER_REQUIRED")
    if not re.fullmatch(r"[a-f0-9]{40}",release) or ROOT!=Path("/opt/jarvis/releases")/release:
        raise Refusal("EXACT_RELEASE_PATH_REQUIRED")
    if ROOT.stat().st_uid!=0 or os.access(ROOT,os.W_OK):
        raise Refusal("RELEASE_NOT_ROOT_OWNED_READONLY")
    if STATE.is_symlink() or not STATE.is_dir() or STATE.stat().st_uid!=os.getuid() or STATE.stat().st_mode&0o077:
        raise Refusal("STATE_DIRECTORY_NOT_PRIVATE")

def wake(workspace,backend):
    state=serve(workspace.db,workspace.cache,0.1,1,1,step=lambda store:workspace.step(store,backend),stop_on_admission_refusal=True)
    admission=state.get("last_admission") or {}
    # Only for the frozen synthetic canary. Do not infer this policy for actual projects.
    if admission.get("reason")=="MODEL_PROPOSAL_REFUSED" or admission.get("status")=="PARK":
        with Store(workspace.db,workspace.cache) as store:
            if not store.status()["global_stop"]:
                store.stop()
        return {"status":"BLOCK_CANARY_MODEL","scheduler":state,"global_stop":True}
    if admission.get("status")=="BLOCK" or state.get("blocked",0):
        return {"status":"BLOCK_CANARY_SOURCE_OR_EXECUTION","scheduler":state}
    return {"status":"WAKE_FINISHED","scheduler":state}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release",required=True)
    parser.add_argument("--model")
    parser.add_argument("--model-port")
    parser.add_argument("command",choices=("init","wake","status","stop","resume"))
    args=parser.parse_args()
    require_target(args.release)
    if args.command=="init":
        from tools.create_demo_workspace import create_workspace
        name=create_workspace(STATE,WORKSPACE)
        workspace=Workspace(name,base=STATE)
        with Store(workspace.db,workspace.cache,create=True):pass
        result={"status":"INITIALIZED","workspace":name}
    else:
        workspace=Workspace(WORKSPACE,base=STATE)
        if args.command=="wake":
            model,port=resolve_model_config(args.model,args.model_port)
            result=wake(workspace,AuditedLocalBackend(LocalBackend(model,port,timeout=120,max_tokens=512,wall_timeout=180)))
        else:
            with Store(workspace.db,workspace.cache) as store:
                if args.command=="status":
                    result=workspace.status(store)
                else:
                    store.stop(value=args.command=="stop")
                    result={"status":args.command.upper()}
    print(json.dumps({"release":args.release,**result},sort_keys=True,ensure_ascii=False),flush=True)
    return 2 if result.get("status","").startswith("BLOCK") else 0
if __name__=="__main__":
    try:raise SystemExit(main())
    except (Refusal,OSError,ValueError) as exc:
        print(json.dumps({"status":"BLOCK","reason":str(exc)}),file=sys.stderr)
        raise SystemExit(2)
