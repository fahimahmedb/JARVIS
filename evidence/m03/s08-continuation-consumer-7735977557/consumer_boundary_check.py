import ast, hashlib, sys
from pathlib import Path

def blob_sha(data):
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()

candidate=Path(sys.argv[1]).read_bytes()
adapter=Path(sys.argv[2]).read_bytes()
assert blob_sha(candidate)=="704aace5ec42e290f47d6919a81938ffa947d08d"
assert blob_sha(adapter)=="5df7a56c295822879563129b1e7dee3b43048c2c"
ct=ast.parse(candidate); at=ast.parse(adapter)

def fn(tree,name):
    return next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name==name)
def call_names(node):
    return [x.func.id if isinstance(x.func,ast.Name) else x.func.attr
            for x in ast.walk(node) if isinstance(x,ast.Call)]
def returned_dict_keys(node,status):
    for x in ast.walk(node):
        if isinstance(x,ast.Return) and isinstance(x.value,ast.Call) and isinstance(x.value.func,ast.Name) and x.value.func.id=="dict":
            if any(k.arg=="status" and isinstance(k.value,ast.Constant) and k.value.value==status for k in x.value.keywords):
                return {k.arg for k in x.value.keywords}
    raise AssertionError("return shape missing: "+status)

receipt=next(x for x in ct.body if isinstance(x,ast.ClassDef) and x.name=="Receipt")
receipt_fields=[x.target.id for x in receipt.body if isinstance(x,ast.AnnAssign) and isinstance(x.target,ast.Name)]
resume=fn(ct,"resume_probe"); compare=fn(at,"compare_recourse")
resume_kw={x.arg for x in resume.args.kwonlyargs}
compare_kw={x.arg for x in compare.args.kwonlyargs}
cont_keys=returned_dict_keys(resume,"DEV_CONTINUATION")
adapter_keys=returned_dict_keys(compare,"DEV_ADVICE")
assert receipt_fields==["scope","probe","signature","bit","spent","after","fee"]
assert call_names(resume).count("allocate")==2
assert not any(x in call_names(resume) for x in ("compare_recourse","recourse_fn","open","connect","execute"))
assert {"left","reserve","seen","depth","expected_scope","receipt"} <= resume_kw
assert {"utilities","switch_costs","signal_id","signal","objective_version","snapshot_id","recourse_fn"} <= compare_kw
assert {"future_guarantee","net_from_before","prior_floor_preserved","advice","worlds","left","reserve","seen","depth"} <= cont_keys
assert "by_commitment" not in cont_keys and "utilities" not in cont_keys and "switch_costs" not in cont_keys
assert "by_commitment" in adapter_keys
assert not ({"utilities","switch_costs","signal_id","objective_version","snapshot_id"} <= cont_keys)
assert not ({"receipt_id","nonce","idempotency_key","consumed_at","snapshot_id"} & set(receipt_fields))
assert "caller attests source and current scope" in candidate.decode()
assert "same origin" in adapter.decode()
assert b"execution_authorized=True" not in candidate and b"execution_authorized=True" not in adapter
assert not any(isinstance(x,(ast.Import,ast.ImportFrom)) and any(
    a.name.split(".")[0] in {"os","socket","subprocess","sqlite3","requests","urllib","http","time","uuid"}
    for a in x.names) for x in ct.body+at.body)
print("PASS_EXACT_SOURCE_PINS",blob_sha(candidate),blob_sha(adapter))
print("PASS_RECEIPT_FIELDS",",".join(receipt_fields))
print("PASS_CONTINUATION_ALLOCATE_CALLS",call_names(resume).count("allocate"))
print("PASS_S08_RECOURSE_INPUTS",",".join(sorted(compare_kw)))
print("PASS_NO_DIRECT_ADAPTER","aggregate continuation scalar != keyed utility/switch-cost matrix")
print("PASS_NO_REPLAY_OR_AUTHORITY","caller-attested; pure projection; execution_authorized=false")
print("DECISION=CONNECT_AT_CALLER_BOUNDARY_ONLY; NO_CHANGE_REQUIRED_IN_S08_ADAPTER; PARK_ADOPTION")
