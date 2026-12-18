"""Synthetic states only; no client socket or coordination service."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path

p=Path(__file__).resolve().with_name("peer_identity_admission_evidence.py")
s=importlib.util.spec_from_file_location("peer",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)

old=dict(Self=dict(ID="old",UserID=47),CurrentTailnet=dict(StableID="sample-same",MagicDNSSuffix="ignored.invalid"),
         Peer={"key-not-a-real-phone":{"ID":"fixture-ios","UserID":47,"OS":"iOS",
                    "KeyExpiry":"2027-01-02T00:00:00Z","TailscaleIPs":["192.0.2.3","2001:db8::3"]}})
candidate=dict(BackendState="Running",Self=dict(ID="trial",PublicKey="fiction-trial-key"),
               CurrentTailnet=dict(StableID="sample-same",MagicDNSSuffix="ignored.invalid"),Peer=None)
mapped=dict(SelfNode=dict(StableID="trial",Key="fiction-trial-key",MachineAuthorized=True),
            Peers=[],TKAEnabled=False,PacketFilter=[{"opaque":"fixture"}],PacketFilterRules=[{"opaque":"fixture"}])
local=dict(Enabled=False,NodeKey="fiction-trial-key")
t="2026-12-17T19:30:00Z"
count=0

def check(label,*,o=old,c=candidate,n=mapped,l=local,extra=None):
    global count
    r=m.classify(o,c,n,l,t)
    assert r["diagnosis"]==label,(label,r)
    assert r["may_open_route"] is False
    if extra:assert all(r[k]==v for k,v in extra.items())
    # No value from the input identity or addresses is printed.
    assert not any(v in json.dumps(r) for v in ("sample-same","fixture-ios","key-not-a-real-phone","192.0.2.3","fiction-trial-key"))
    count+=1
    return r

check("PHONE_ABSENT_FROM_CLIENT_MAP_ORIGIN_UNPROVEN",
        extra=dict(candidate_lock_observation="DISABLED_IN_CANDIDATE_VIEWS",original_phone_key="FUTURE_AT_CAPTURE"))
x=deepcopy(candidate);x["CurrentTailnet"]["StableID"]="another-realm"
check("WRONG_TAILNET_FOR_THE_OBSERVED_PAIR",c=x)
x=deepcopy(candidate);del x["CurrentTailnet"]["StableID"]
check("SAME_TAILNET_NOT_ESTABLISHED",c=x)
x=deepcopy(candidate);x["CurrentTailnet"]["MagicDNSSuffix"]="different.invalid"
check("PHONE_ABSENT_FROM_CLIENT_MAP_ORIGIN_UNPROVEN",c=x)
x=deepcopy(mapped);x["SelfNode"]["StableID"]="stale"
check("STATUS_AND_NETMAP_DIFFERENT_NODE_OR_KEY",n=x)
x=deepcopy(mapped);x["SelfNode"]["Key"]="rotated-fake"
check("STATUS_AND_NETMAP_DIFFERENT_NODE_OR_KEY",n=x)
x=deepcopy(mapped);del x["SelfNode"]["MachineAuthorized"]
check("PHONE_ABSENT_FROM_CLIENT_MAP_ORIGIN_UNPROVEN",n=x,extra=dict(candidate_approval="RUNNING_IMPLIES_CANDIDATE_APPROVAL"))
x=deepcopy(mapped);x["SelfNode"]["MachineAuthorized"]=False
check("INCONSISTENT_APPROVAL_SNAPSHOT",n=x)
y=deepcopy(candidate);y["BackendState"]="NeedsMachineAuth"
check("NEEDS_MACHINE_APPROVAL",n=x,c=y)
l=dict(Enabled=True,NodeKey="fiction-trial-key",FilteredPeers=[dict(StableID="fixture-ios",TailscaleIPs=["192.0.2.3","2001:db8::3"])])
x=deepcopy(mapped);x["TKAEnabled"]=True
check("LOCAL_TAILNET_LOCK_REMOVAL_OF_EXPECTED_PHONE_SUPPORTED",n=x,l=l)
cli=deepcopy(l);cli["SchemaVersion"]="1"
cli["FilteredPeers"][0]["ID"]=cli["FilteredPeers"][0].pop("StableID")
check("LOCAL_TAILNET_LOCK_REMOVAL_OF_EXPECTED_PHONE_SUPPORTED",n=x,l=cli)
unsupported=dict(cli,SchemaVersion="2")
check("PHONE_ABSENT_FROM_CLIENT_MAP_ORIGIN_UNPROVEN",n=x,l=unsupported,extra=dict(candidate_lock_observation="LOCK_VIEW_SCHEMA_UNKNOWN"))
wrong_format=deepcopy(cli);del wrong_format["SchemaVersion"]
check("PHONE_ABSENT_FROM_CLIENT_MAP_ORIGIN_UNPROVEN",n=x,l=wrong_format,extra=dict(candidate_lock_observation="NO_EXACT_PHONE_FILTER_EVIDENCE"))
wrong_id=deepcopy(l);wrong_id["FilteredPeers"][0]["ID"]="fixture-ios";wrong_id["FilteredPeers"][0]["StableID"]="different"
check("PHONE_ABSENT_FROM_CLIENT_MAP_ORIGIN_UNPROVEN",n=x,l=wrong_id,extra=dict(candidate_lock_observation="NO_EXACT_PHONE_FILTER_EVIDENCE"))
y=deepcopy(l);y["NodeKey"]="another-node-key"
check("PHONE_ABSENT_FROM_CLIENT_MAP_ORIGIN_UNPROVEN",n=x,l=y,extra=dict(candidate_lock_observation="LOCK_VIEW_NOT_BOUND_TO_CANDIDATE"))
y=deepcopy(l);y["FilteredPeers"][0]["TailscaleIPs"][0]="192.0.2.4"
check("PHONE_ABSENT_FROM_CLIENT_MAP_ORIGIN_UNPROVEN",n=x,l=y,extra=dict(candidate_lock_observation="FILTER_IDENTITY_OR_ADDRESS_MISMATCH"))
y=deepcopy(l);y["FilteredPeers"]=None
check("PHONE_ABSENT_FROM_CLIENT_MAP_ORIGIN_UNPROVEN",n=x,l=y,extra=dict(candidate_lock_observation="NO_EXACT_PHONE_FILTER_EVIDENCE"))
y=deepcopy(x);y["Peers"]=[dict(StableID="fixture-ios")]
check("LOCK_AND_MAP_OBSERVATIONS_INCONSISTENT",n=y,l=l)
z=deepcopy(old);z["Peer"]["key-not-a-real-phone"]["Expired"]=True
check("PHONE_ABSENT_FROM_CLIENT_MAP_ORIGIN_UNPROVEN",o=z,extra=dict(original_phone_key="EXPIRED_REPORTED"))
y=deepcopy(mapped);del y["TKAEnabled"]
check("PHONE_ABSENT_FROM_CLIENT_MAP_ORIGIN_UNPROVEN",n=y,extra=dict(candidate_lock_observation="UNKNOWN"))
y=deepcopy(mapped);y["Peers"]=None
check("NO_CAUSE_ESTABLISHED",n=y,extra=dict(netmap_phone="UNKNOWN"))
check("PHONE_ABSENT_FROM_CLIENT_MAP_ORIGIN_UNPROVEN",n=mapped,l=l,
      extra=dict(candidate_lock_observation="LOCK_STATE_CONFLICT_ACROSS_SNAPSHOTS"))
y=deepcopy(mapped);y["Peers"]=[dict(NodeID=15)]
check("NO_CAUSE_ESTABLISHED",n=y,extra=dict(netmap_phone="UNRECOGNIZED"))
# A partial match never positively credits local Tailnet Lock.
y=deepcopy(x);del y["SelfNode"]["Key"]
check("NETMAP_NOT_BOUND_TO_CANDIDATE",n=y,l=l,extra=dict(candidate_lock_observation="LOCK_SCOPE_NOT_ATTESTED"))
y=deepcopy(x);del y["TKAEnabled"]
check("PHONE_ABSENT_FROM_CLIENT_MAP_ORIGIN_UNPROVEN",n=y,l=l,extra=dict(candidate_lock_observation="LOCK_CONTROL_STATE_NOT_ATTESTED"))
y=deepcopy(candidate);y["CurrentTailnet"]["StableID"]="other-realm"
check("WRONG_TAILNET_FOR_THE_OBSERVED_PAIR",n=x,l=l,c=y,extra=dict(candidate_lock_observation="LOCK_SCOPE_NOT_ATTESTED"))
y=deepcopy(local);del y["NodeKey"]
check("PHONE_ABSENT_FROM_CLIENT_MAP_ORIGIN_UNPROVEN",l=y,extra=dict(candidate_lock_observation="LOCK_VIEW_NOT_BOUND_TO_CANDIDATE"))
print(json.dumps(dict(assertions=count,oracle_or_tailnet=False,real_registration=False,real_acl_mutation=False),sort_keys=True))
