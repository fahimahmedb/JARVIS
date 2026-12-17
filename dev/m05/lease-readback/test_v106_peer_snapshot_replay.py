"""Replay the redacted 1.106.5 shapes. No daemon, login, proxy, env or network."""
from copy import deepcopy
import json

from detached_tailnet_guard import TAG
from candidate_peer_observer import summary

def node(number,system="linux",user=1):
    return {"ID":f"synthetic-{number}","OS":system,"Online":True,"UserID":user,
            "TailscaleIPs":[f"100.64.0.{number}",f"fd7a:115c:a1e0::{number}"]}

phone=node(2,"iOS")
previous=node(1)
current=dict(node(3,user=99),Tags=[TAG],DNSName="fixture.invalid-example.ts.net.")
past={"BackendState":"Running","Self":previous,"Peer":{"nodekey:old-view":phone}}
this={"BackendState":"Running","Self":current,"Peer":None,
      "CertDomains":[current["DNSName"].rstrip(".")]}
pref={"ShieldsUp":True}
candidate_pref={"ShieldsUp":True,"RunSSH":False,"CorpDNS":False,
                "RouteAll":False,"NetfilterMode":0}
src=[f"100.64.0.2/32","fd7a:115c:a1e0::2/128"]
dst=[f"100.64.0.3/32","fd7a:115c:a1e0::3/128"]
def rule(s,d,k): return {"IPProto":[6],s:src,
                         d:[{k:addr,"Ports":{"First":443,"Last":443}} for addr in dst]}
both={"Peers":[],"PacketFilter":[rule("Srcs","Dsts","Net")],
      "PacketFilterRules":[rule("SrcIPs","DstPorts","IP")]}
base=[past,pref,this,candidate_pref,both,{},{}]

def check(args,**expected):
    out=summary(*args)
    assert all(out[k]==v for k,v in expected.items()),out
    # Ensure no IPs, stable IDs or hostname from the input survive the observer.
    assert "100.64." not in json.dumps(out) and "synthetic-" not in json.dumps(out)
    assert "fd7a:" not in json.dumps(out) and "fixture.invalid" not in json.dumps(out)
    return out

# Five protected local snapshots from the reported run, reconstructed only
# from their redacted values; fixture addresses do not belong to the owner.
samples=[check(deepcopy(base),status_phone="NOT_DELIVERED",netmap_phone="ABSENT",
               compiled_tcp443="EXACT_PHONE_TCP443",control_tcp443="EXACT_PHONE_TCP443",
               effective_gate="CANDIDATE_PEER_SNAPSHOT_NOT_AVAILABLE") for _ in range(5)]
assert len({json.dumps(x,sort_keys=True) for x in samples})==1

# Upstream's NodeView serializes as Node (StableID and Addresses).
# The CLI PeerStatus.ID is assigned from the same StableID.
native_node={"ID":2,"StableID":phone["ID"],"Addresses":src,
             "Hostinfo":{"OS":"iOS"},"Online":True}
with_delta=deepcopy(base)
with_delta[4]["Peers"]=[native_node]
check(with_delta,status_phone="NOT_DELIVERED",netmap_phone="EXACT",
      compiled_tcp443="EXACT_PHONE_TCP443",control_tcp443="EXACT_PHONE_TCP443",
      effective_gate="CANDIDATE_PEER_SNAPSHOT_NOT_AVAILABLE")
with_status=deepcopy(base)
with_status[2]["Peer"]={"nodekey:status-view":phone}
check(with_status,status_phone="EXACT",netmap_phone="ABSENT",
      effective_gate="OFFLINE_GATE_PASSED_NOT_OPENED")
both_views=deepcopy(with_delta)
both_views[2]["Peer"]={"nodekey:status-view":phone}
check(both_views,status_phone="EXACT",netmap_phone="EXACT",
      compiled_tcp443="EXACT_PHONE_TCP443",control_tcp443="EXACT_PHONE_TCP443",
      effective_gate="OFFLINE_GATE_PASSED_NOT_OPENED")
assert both_views[1]["ShieldsUp"] and both_views[3]["ShieldsUp"]

# Equal addresses cannot stand in for the expected peer identity.
wrong=deepcopy(base)
wrong[4]["Peers"]=[dict(native_node,StableID="synthetic-wrong")]
wrong[2]["Peer"]={"nodekey:unrelated":dict(phone,ID="synthetic-wrong")}
check(wrong,status_phone="ABSENT",netmap_phone="ABSENT",
      effective_gate="OWNER_IPHONE_NOT_UNIQUE")

# The observer remains closed if a snapshot reports a changed shield or an existing relay.
unsafe=deepcopy(both_views)
unsafe[3]["ShieldsUp"]=False
check(unsafe,effective_gate="OBSERVER_REFUSES_UNSHIELDED_OR_OPEN_STATE")
print(json.dumps({"sanitized_incident_samples_replayed":5,"additional_controls":5,
                  "stableid_encoding_mismatch_excluded_for_supported_shape":True,
                  "positive_under_shields_up_without_policy_change":True,
                  "peer_fields_same_map_per_upstream":True,"route_opened":False,
                  "real_tailscaled_executed":False,"owner_device_used":False},sort_keys=True))
