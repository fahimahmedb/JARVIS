"""M01 pre-boot consistency check, with no network, server, socket or model."""
import ast
import hashlib
import json
from pathlib import Path
import sys
import threading
from types import SimpleNamespace

# The exact already admitted transport/helper captured in the real canary
# receipt 6bb56c2. This verification does not make a new SABLE admission.
PINS={"transport":"8643efe20a8689ce30ae4d36c22736e8c479be988b955d4cd5e43c90bea87a4d",
      "sdk_bind":"ba3f7a5b9bf1ec6d7db7954e1d5f37b543cd159e8713d551f34026da40ab173e"}
SABLE_LIMITS={"WIRE_SECONDS","WATCHDOG_SECONDS","SUPERVISOR_SECONDS","HERMES_BUDGET_SECONDS"}


class Block(ValueError):
    pass


def require(ok,why):
    if not ok:
        raise Block(why)


def parse(file,expected=None):
    raw=file.read_bytes()
    actual=hashlib.sha256(raw).hexdigest()
    require(len(raw)<=64*1024 and (expected is None or expected==actual),"PIN_OR_SOURCE_LENGTH_MISMATCH")
    return ast.parse(raw.decode("utf-8")),actual


def constants(tree):
    found={}
    for node in tree.body:
        if isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name):
            key=node.targets[0].id
            if key in SABLE_LIMITS:
                require(key not in found and isinstance(node.value,ast.Constant)
                       and type(node.value.value) is int and node.value.value>0,"INVALID_MANIFEST_LIMIT")
                found[key]=node.value.value
    require(found.keys()==SABLE_LIMITS,"MANIFEST_LIMIT_MISSING")
    return found


def constructor(transport):
    qualified=[c for c in transport.body if isinstance(c,ast.ClassDef) and c.name=="IdentifiedFixtureTransport"]
    require(len(qualified)==1,"EXACT_TRANSPORT_CLASS_REQUIRED")
    funcs=[f for f in qualified[0].body if isinstance(f,ast.FunctionDef) and f.name=="__init__"]
    require(len(funcs)==1,"EXACT_TRANSPORT_CONSTRUCTOR_REQUIRED")
    caps=[]
    for node in ast.walk(funcs[0]):
        if (isinstance(node,ast.Compare) and isinstance(node.left,ast.Constant) and node.left.value==0
                and len(node.comparators)==2 and isinstance(node.comparators[0],ast.Name)
                and node.comparators[0].id=="timeout" and isinstance(node.ops[0],ast.Lt)
                and isinstance(node.ops[1],ast.LtE) and isinstance(node.comparators[1],ast.Constant)):
            caps.append(node.comparators[1].value)
    require(len(caps)==1 and type(caps[0]) is int,"EXACT_SOCKET_LIMIT_REQUIRED")
    return funcs[0],caps[0]


def check_constructor(function,wire):
    # Execute just the pinned __init__, with fresh dummy objects. The HTTP
    # class and handle_request method cannot be imported or executed here.
    function=ast.parse(ast.unparse(function)).body[0]
    module=ast.Module(body=[function],type_ignores=[])
    scope={"__builtins__":{"type":type,"int":int,"float":float},
           "threading":threading,"require":require}
    exec(compile(ast.fix_missing_locations(module),"<pinned-constructor>","exec"),scope)
    obj=SimpleNamespace()
    try:
        scope["__init__"](obj,None,None,1001,count=2,timeout=wire)
    except Block as refused:
        return {"admissible":False,"reason":str(refused),"calls":0}
    require(obj.timeout==wire and obj.attempted==0,"CONSTRUCTOR_STATE_UNEXPECTED")
    return {"admissible":True,"socket_timeout":obj.timeout,"calls":obj.attempted}


def sdk_read_budget(tree):
    out=[]
    for n in ast.walk(tree):
        if (isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute)
            and isinstance(n.func.value,ast.Name) and n.func.value.id=="httpx" and n.func.attr=="Timeout"
            and n.args and isinstance(n.args[0],ast.Constant) and type(n.args[0].value)is int):
            out.append(n.args[0].value)
    require(len(out)==1,"EXACT_SDK_BUDGET_REQUIRED")
    return out[0]


def inspect(sable,variant,bind):
    code,plan_sha=parse(sable)
    transport,_=parse(variant,PINS["transport"])
    sdk,_=parse(bind,PINS["sdk_bind"])
    options=constants(code)
    require(options["SUPERVISOR_SECONDS"]>options["HERMES_BUDGET_SECONDS"]>options["WATCHDOG_SECONDS"],
            "INVALID_OUTER_BUDGET_ORDER")
    func,cap=constructor(transport)
    before=check_constructor(func,options["WIRE_SECONDS"])
    # Discriminating reference only; never edits a caller's approved source.
    boundary=check_constructor(func,cap)
    beyond=check_constructor(func,cap+1)
    require(boundary["admissible"] and not beyond["admissible"],"BOUNDARY_INVALID")
    return {"schema":"JARVIS-M01-PREBOOT-TIMEOUT-COMPATIBILITY/1","sable_manifest_sha256":plan_sha,
         "pins":PINS,"configuration_seen":options,"constructor_upper_seconds":cap,
         "sdk_timeout_parameter_seconds":sdk_read_budget(sdk),"declared_plan":before,
         "exact_limit_exercised_as_reference":boundary,"limit_plus_one":beyond,
         "outer_wall_time_guarantee_claimed":False,"server_started":False,"sockets_opened":0,"model_calls":0}


if __name__=="__main__":
    gate=sys.argv[1:2]==["--gate"]
    args=sys.argv[2:] if gate else sys.argv[1:]
    require(len(args)==3 and sys.flags.isolated,"DEV_ONLY_INVOCATION")
    report=inspect(*(Path(s).resolve(strict=True) for s in args))
    print(json.dumps(report,sort_keys=True,indent=2))
    if gate and not report["declared_plan"]["admissible"]:
        raise SystemExit(2)
