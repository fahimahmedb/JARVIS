import ipaddress
import json
from detached_tailnet_guard import TAG
from candidate_peer_observer import ORIGINAL, _candidate_socket, _query, summary

from copy import deepcopy
v4=lambda i:f"192.0.2.{i}"
v6=lambda i:f"2001:db8::{i}"
def node(i,os="linux"):
 return {"ID":str(i),"OS":os,"Online":True,"UserID":1,"TailscaleIPs":[v4(i),v6(i)]}
def snap(n,peers):
 return {"Self":n,"Peer":peers,"BackendState":"Running","CertDomains":["test.invalid.ts.net"]}
old=snap(node(1),{"phone":node(2,"iOS")})
new=snap(dict(node(3),Tags=[TAG],DNSName="test.invalid.ts.net."),{"phone":node(2,"iOS")})
shape=lambda a:[v4(a)+"/32",v6(a)+"/128"]
row=lambda src,dst,k:{"IPProto":[6],src:shape(2),dst:[{k:x,"Ports":{"First":443,"Last":443}} for x in shape(3)]}
both={"PacketFilter":[row("Srcs","Dsts","Net")],
      "PacketFilterRules":[row("SrcIPs","DstPorts","IP")],
      "Peers":[{"StableID":"2","Addresses":shape(2)}]}
a=[old,{"ShieldsUp":True},new,{"ShieldsUp":True,"RunSSH":False,"CorpDNS":False,
                              "RouteAll":False,"NetfilterMode":0},both,{},{}]
def trial(mut,expect):
 x=deepcopy(a);mut(x);y=summary(*x)
 for k,v in expect.items(): assert y[k]==v,(k,v,y[k])
 raw=json.dumps(y);assert all(s not in raw for s in ("192.0.2","2001:db8","test.invalid"))
trial(lambda x:None,{"status_phone":"EXACT","netmap_phone":"EXACT","compiled_tcp443":"EXACT_PHONE_TCP443",
                    "control_tcp443":"EXACT_PHONE_TCP443","effective_gate":"OFFLINE_GATE_PASSED_NOT_OPENED"})
trial(lambda x:x[2].update(Peer=None),{"status_phone":"NOT_DELIVERED","netmap_phone":"EXACT",
                    "control_tcp443":"EXACT_PHONE_TCP443","effective_gate":"CANDIDATE_PEER_SNAPSHOT_NOT_AVAILABLE"})
trial(lambda x:x[4].update(Peers=[]),{"status_phone":"EXACT","netmap_phone":"ABSENT"})
trial(lambda x:x[4].pop("Peers"),{"netmap_phone":"NOT_DELIVERED"})
trial(lambda x:x[4].update(PacketFilterRules=None),{"control_tcp443":"EMPTY","compiled_tcp443":"EXACT_PHONE_TCP443"})
trial(lambda x:x[4].pop("PacketFilter"),{"compiled_tcp443":"NOT_DELIVERED"})
trial(lambda x:x[4]["PacketFilter"][0]["Dsts"][0]["Ports"].update(Last=444),{"compiled_tcp443":"NONEXACT"})
trial(lambda x:x[3].update(ShieldsUp=False),{"effective_gate":"OBSERVER_REFUSES_UNSHIELDED_OR_OPEN_STATE"})
trial(lambda x:x[5].update(Foreground={}),{"effective_gate":"OBSERVER_REFUSES_UNSHIELDED_OR_OPEN_STATE"})
try: _query(ORIGINAL,("set","--shields-up=false"))
except RuntimeError as e: assert str(e)=="OBSERVER_COMMAND_NOT_READ_ONLY"
else: raise AssertionError("unexpected mutation")
try: _candidate_socket(ORIGINAL)
except RuntimeError as e: assert str(e)=="OBSERVER_NEEDS_M05_CANDIDATE_SOCKET"
else: raise AssertionError("unexpected default socket admission")
print("11/11 offline cases, no enrolled node or route")
