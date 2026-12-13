"""Run exact Hermes worker-guard AST and delegation context; component-only.
The error serializer is a small fixture adapter; no native registry, DB, model or network.
"""
import ast, hashlib, json, os, sys, types
from typing import Any, Optional

PINS=("f82b0dafcfdf3a80fa512bf848e2dd0c2a46ade4","6e94f8d3a931863cfaaba7c9a2e422630ef6345a")

def git_blob(data):
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()

def need(value,label):
    if not value: raise AssertionError(label)

def main():
    source,delegation=json.load(sys.stdin)
    for data,pin in zip((source,delegation),PINS):
        need(git_blob(data.encode())==pin,"SOURCE_PIN")
        print("SOURCE_BLOB",pin,flush=True)
    # This is the exact native context module; the stub package is only an import carrier.
    mod=types.ModuleType("agent.delegation_context")
    agent=types.ModuleType("agent")
    agent.delegation_context=mod
    sys.modules["agent"]=agent
    sys.modules["agent.delegation_context"]=mod
    exec(compile(delegation,"pinned-delegation-context","exec"),mod.__dict__)
    names={"_Reject","_check","_delegation_ctx","_is_delegated_child_context","_is_dispatcher_owned_worker","_reject_delegated_child_mutation","_default_task_id","_require_task_id","_own_task_env","_worker_run_id","_reject_inherited_task_mutation","_enforce_worker_task_ownership","_worker_guard"}
    body=[]
    for node in ast.parse(source).body:
        if isinstance(node,(ast.FunctionDef,ast.ClassDef)) and node.name in names:
            body.append(node)
        elif isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="_RUN_LIFECYCLE_TOOLS" for t in node.targets):
            body.append(node)
    need(len(body)==len(names)+1,"AST_SELECTION")
    ns={"os":os,"Any":Any,"Optional":Optional,"owned_kanban_task":mod.owned_kanban_task,"tool_error":lambda message:json.dumps({"error":message})}
    exec(compile(ast.fix_missing_locations(ast.Module(body=body,type_ignores=[])),"pinned-native-worker-guard","exec"),ns)
    task="t_11111111"
    other="t_22222222"
    os.environ["HERMES_KANBAN_TASK"]=task
    os.environ["HERMES_KANBAN_RUN_ID"]="7"
    guard=ns["_worker_guard"]
    def reject(label,args,fragment):
        try:guard("kanban_complete",args)
        except ns["_Reject"] as exc:
            need(fragment in json.loads(str(exc))["error"],label)
            print("REFUSED",label,flush=True)
        else:raise AssertionError(label+" was accepted")
    need(guard("kanban_complete",{})==task and ns["_worker_run_id"](task)==7,"BOUND_WORKER")
    print("PASS_BOUND_WORKER",flush=True)
    del os.environ["HERMES_KANBAN_RUN_ID"]
    reject("missing_run",{},"cannot resolve")
    os.environ["HERMES_KANBAN_RUN_ID"]="invalid"
    reject("malformed_run",{},"cannot resolve")
    os.environ["HERMES_KANBAN_RUN_ID"]="7"
    reject("sibling_task",{"task_id":other},"scoped to task")
    os.environ[mod.DELEGATED_CHILD_ENV_MARKER]="1"
    reject("delegated_process",{"task_id":task},"not Kanban run owners")
    del os.environ[mod.DELEGATED_CHILD_ENV_MARKER]
    with mod.non_dispatcher_owned_context():
        reject("inherited_task",{"task_id":task},"does not own it")
        need(guard("kanban_complete",{"task_id":other})==other and ns["_worker_run_id"](other) is None,"OTHER_ORCHESTRATOR_PATH_CHANGED")
        print("OBSERVED_NONOWNER_OTHER_CARD_ORCHESTRATOR_PATH",flush=True)
    need(guard("kanban_complete",{})==task,"CONTEXT_NOT_RESTORED")
    del os.environ["HERMES_KANBAN_TASK"]
    del os.environ["HERMES_KANBAN_RUN_ID"]
    need(guard("kanban_complete",{"task_id":task})==task and ns["_worker_run_id"](task) is None,"MANUAL_PATH_CHANGED")
    print("OBSERVED_ENVLESS_MANUAL_PATH",flush=True)
    print("PASS_SCOPE_M03_NATIVE_WORKER_GUARD_COMPONENT_9_OF_9",flush=True)
if __name__=="__main__":
    main()
