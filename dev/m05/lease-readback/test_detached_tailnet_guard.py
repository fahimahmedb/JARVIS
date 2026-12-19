import ipaddress
from detached_tailnet_guard import TAG, diagnose, evaluate

# Synthetic snapshots, no shell, network, existing address or owner data.
from copy import deepcopy
def node(id,ip4,ip6,os="linux",user=42):
    return {"ID":id,"TailscaleIPs":[ip4,ip6],"OS":os,"Online":True,"UserID":user}
p=node("previous","192.0.2.1","2001:db8::1")
a=node("only-phone","192.0.2.2","2001:db8::2",os="iOS")
c=node("new","192.0.2.3","2001:db8::3",user=4)
c.update(Tags=[TAG],DNSName="fixture.invalid.ts.net.")
src=[str(ipaddress.ip_network(v)) for v in a["TailscaleIPs"]]
dst=[str(ipaddress.ip_network(v)) for v in c["TailscaleIPs"]]
d={ "PacketFilter":[{"IPProto":[6],"Srcs":src,"Dsts":[{"Net":v,"Ports":{"First":443,"Last":443}} for v in dst]}],
   "PacketFilterRules":[{"IPProto":[6],"SrcIPs":src,"DstPorts":[{"IP":v,"Ports":{"First":443,"Last":443}} for v in dst]}]}
args=[{"BackendState":"Running","Self":p,"Peer":{"phone":a}},{"ShieldsUp":True},
       {"BackendState":"Running","Self":c,"Peer":{"phone":a},"CertDomains":["fixture.invalid.ts.net"]},
       {"ShieldsUp":True,"RunSSH":False,"CorpDNS":False,"RouteAll":False,"NetfilterMode":0,"AppConnector":{"Advertise":False}},d,{},{}]
assert evaluate(*args)=="OFFLINE_GATE_PASSED_NOT_OPENED"
points=[]
def case(f,expected):
    copy=deepcopy(args);f(copy);r=evaluate(*copy);assert r==expected,r;points.append(r)
case(lambda x:x[1].update(ShieldsUp=False),"LEGACY_BASELINE_NOT_CONFIRMED")
case(lambda x:x[0]["Peer"].update(mac=p),"OWNER_IPHONE_NOT_UNIQUE")
case(lambda x:x[2]["Self"].update(ID="previous"),"CANDIDATE_IS_NOT_DISTINCT")
case(lambda x:x[2]["Self"].update(TailscaleIPs=p["TailscaleIPs"]),"CANDIDATE_IS_NOT_DISTINCT")
case(lambda x:x[2]["Self"].update(Tags=[]),"CANDIDATE_IS_NOT_DISTINCT")
case(lambda x:x[2].update(Peer={}),"OWNER_IPHONE_NOT_UNIQUE")
case(lambda x:x[2].update(CertDomains=[]),"CANDIDATE_HTTPS_DOMAIN_UNVERIFIED")
case(lambda x:x[3].update(RunSSH=True),"CANDIDATE_PREFS_UNVERIFIED")
case(lambda x:x[3].update(AppConnector={"Advertise":True}),"CANDIDATE_PREFS_UNVERIFIED")
case(lambda x:x[4]["PacketFilterRules"].append({}),"EFFECTIVE_POLICY_NOT_EXACT")
case(lambda x:x[4]["PacketFilter"][0].update(IPProto=[6,17]),"EFFECTIVE_POLICY_NOT_EXACT")
case(lambda x:x[4]["PacketFilterRules"][0]["DstPorts"][0]["Ports"].update(Last=444),"EFFECTIVE_POLICY_NOT_EXACT")
case(lambda x:x[4]["PacketFilterRules"][0].update(SrcIPs=["0.0.0.0/0","::/0"]),"EFFECTIVE_SNAPSHOT_INCOMPLETE")
case(lambda x:x[4].pop("PacketFilterRules"),"EFFECTIVE_SNAPSHOT_INCOMPLETE")
case(lambda x:x[5].update(Web={}),"CANDIDATE_NOT_CLOSED_BEFORE_OPEN")
case(lambda x:x[6].update(AllowFunnel={}),"CANDIDATE_NOT_CLOSED_BEFORE_OPEN")
print(f"{1+len(points)} synthetic guard checks passed; no enrollment, port, network or protection change")

def detail(change,want):
    copy=deepcopy(args)
    change(copy)
    assert evaluate(*copy)!="OFFLINE_GATE_PASSED_NOT_OPENED"
    actual=diagnose(*copy)
    assert actual==want,(want,actual)

assert diagnose(*args)==evaluate(*args)
detail(lambda x:x[2]["Self"].update(TailscaleIPs=["192.0.2.3"]),"CANDIDATE_DUAL_STACK_SNAPSHOT_INCOMPLETE")
detail(lambda x:x[2].update(Peer=None),"CANDIDATE_PEER_SNAPSHOT_NOT_AVAILABLE")
detail(lambda x:x.__setitem__(4,None),"EFFECTIVE_TAILNET_FILTER_NOT_AVAILABLE")
detail(lambda x:x[4].pop("PacketFilter"),"EFFECTIVE_COMPILED_FILTER_FIELD_MISSING")
detail(lambda x:x[4].pop("PacketFilterRules"),"EFFECTIVE_CONTROL_FILTER_FIELD_MISSING")
detail(lambda x:x[4].update(PacketFilter=[],PacketFilterRules=[]),"EFFECTIVE_TAILNET_RULES_EMPTY")
detail(lambda x:x[4]["PacketFilter"][0].pop("IPProto"),"EFFECTIVE_FILTER_TCP_NOT_EXPLICIT")
detail(lambda x:x[4]["PacketFilterRules"][0].update(SrcIPs=["0.0.0.0/0","::/0"]),"EFFECTIVE_FILTER_CONTAINS_A_RANGE")
detail(lambda x:x[4]["PacketFilterRules"][0]["DstPorts"][0]["Ports"].update(Last=444),"EFFECTIVE_POLICY_NOT_EXACT")
print("10 redacted diagnostics checked including exact nominal; no broader policy accepted")
