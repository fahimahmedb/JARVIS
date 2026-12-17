"""Read-only candidate selection matrix; no manager or account is touched."""
import importlib.util
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location("preflight",HERE/"user_service_preflight.py")
m=importlib.util.module_from_spec(s)
s.loader.exec_module(m)

ok=dict(ordinary_nonroot=True,system_manager_seen=True,current_user_socket_valid=True,
        current_user_manager_reachable=True,linger="yes",delegate="yes",controller_candidates=["cpu","memory","pids"])
known={
    "nonordinary":({"ordinary_nonroot":False},"BLOCK_NON_ADMIN_IDENTITY_REQUIRED"),
    "non_systemd":({"system_manager_seen":False},"NO_SYSTEMD_HOST_EVIDENCE"),
    "no_unit_socket":({"current_user_socket_valid":False},"BLOCK_EXISTING_USER_MANAGER_NOT_PROVEN"),
    "stale_socket":({"current_user_manager_reachable":False},"BLOCK_EXISTING_USER_MANAGER_NOT_PROVEN"),
    "linger_off":({"linger":"no"},"BLOCK_BOOT_PERSISTENCE_NOT_ENABLED"),
    "linger_unknown":({"linger":"UNKNOWN"},"BLOCK_BOOT_PERSISTENCE_UNKNOWN"),
    "no_delegate":({"delegate":"no"},"BLOCK_RESOURCE_SCOPE_CANDIDATE_NOT_PROVEN"),
    "cpu_only":({"controller_candidates":["cpu"]},"BLOCK_RESOURCE_SCOPE_CANDIDATE_NOT_PROVEN"),
    "admissible_next_fixture_only":({},"ELIGIBLE_FOR_SEPARATELY_ADMITTED_FIXTURE_START"),
}
result={}
for key,(delta,expected) in known.items():
    guess=m.select(dict(ok,**delta))
    assert guess==expected,key
    result[key]=guess
assert m.properties("Linger=yes\nLinger=no\n",{"Linger"})=={}
assert m.properties("Linger=yes\nOther=abc\n",{"Linger"})=={}
print(json.dumps({"fixture_matrix":result,"duplicate_and_unknown_properties_refused":True,"tests":11},indent=2,sort_keys=True))
