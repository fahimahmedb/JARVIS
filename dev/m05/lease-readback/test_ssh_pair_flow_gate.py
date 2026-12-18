"""No network; replay exact redacted v1.106.5 shapes with fictional identities."""
from copy import deepcopy
from dataclasses import replace
import datetime as dt
import json
import unittest

from ssh_pair_flow_gate import Scope, decide

SCOPE=Scope("synthetic-control","synthetic-endpoint","nodekey:"+"c"*64,
            ("100.64.0.3","fd7a:115c:a1e0::3"),"synthetic-phone",49,"nodekey:"+"b"*64,
            1,("100.64.0.2","fd7a:115c:a1e0::2"),500)
LOCAL={"BackendState":"Running","CurrentTailnet":{"StableID":SCOPE.tailnet},
       "Self":{"ID":SCOPE.endpoint_stable_id,"PublicKey":SCOPE.endpoint_key,
               "TailscaleIPs":list(SCOPE.endpoint_addresses)}}
WHO={"Node":{"ID":49,"StableID":SCOPE.phone_stable_id,"Key":SCOPE.phone_node_key,"User":1,
             "Hostinfo":{"OS":"iOS"},"Addresses":[SCOPE.phone_addresses[0]+"/32",SCOPE.phone_addresses[1]+"/128"],
             "KeyExpiry":"2030-01-01T00:00:00Z"},
     "UserProfile":{"ID":1,"LoginName":"SYNTHETIC-PRIVATE-LOGIN"}}
NOW=dt.datetime(2026,12,18,tzinfo=dt.timezone.utc)
GOOD="EXACT_IPHONE_IDENTITY_IN_LOCALAPI_FIXTURE"
BAD="WRONG_OR_STALE_WIRE_PEER"


def run(*, scope=SCOPE, family=0, src=None, dst=None, port=22, who=WHO, local=LOCAL,
        lo_after=None, timer=100, provider=None):
    seen=[]
    def status():
        seen.append("status")
        return deepcopy(local if seen.count("status")==1 or lo_after is None else lo_after)
    def lookup(addr):
        seen.append("lookup")
        assert addr==scope.phone_addresses[family], "lookup must only receive allowed flow IP"
        return deepcopy(who) if provider is None else provider()
    clock=iter([timer]*8) if type(timer) is int else iter(timer)
    out=decide(scope,scope.phone_addresses[family] if src is None else src,
               scope.endpoint_addresses[family] if dst is None else dst,port,
               embedded_status=status,embedded_whois=lookup,monotonic_ns=lambda:next(clock),
               utcnow=lambda:NOW)
    assert not any(out[k] for k in ("may_open_route","opened_route"))
    assert not any(w in json.dumps(out) for w in ("synthetic-","SYNTHETIC-PRIVATE","nodekey:","100.64","fd7a:"))
    return out["decision"],seen


class Cases(unittest.TestCase):
    def test_exact_v4_and_v6(self):
        for f in (0,1):
            self.assertEqual(run(family=f),(GOOD,["status","lookup","status"]))

    def test_sources_public_mapped_other_and_cross_family_never_lookup(self):
        for s in ("203.0.113.5","::ffff:100.64.0.2","100.64.0.99",SCOPE.phone_addresses[1]):
            self.assertEqual(run(src=s),("WRONG_DEVICE_ADDRESS_OR_PORT",[]))

    def test_mac_or_https_destination_never_lookup_even_same_owner(self):
        for dst,port in (("100.64.0.1",22),(None,443)):
            self.assertEqual(run(dst=dst,port=port),("WRONG_DEVICE_ADDRESS_OR_PORT",[]))

    def test_original_or_different_tailnet_no_lookup(self):
        wrong_id=dict(LOCAL,Self=dict(LOCAL["Self"],ID="synthetic-original"))
        wrong_tail=dict(LOCAL,CurrentTailnet={"StableID":"synthetic-wrong"})
        for not_ours in (wrong_id,wrong_tail):
            self.assertEqual(run(local=not_ours),("WRONG_LOCAL_NODE_OR_TAILNET",["status"]))

    def test_ipv4_match_someone_elses_key_not_enough(self):
        for delta in ({"Key":"nodekey:"+"a"*64},{"ID":50},{"StableID":"synthetic-other-owner-phone"}):
            self.assertEqual(run(who=dict(WHO,Node=dict(WHO["Node"],**delta)))[0],BAD)

    def test_same_user_alone_is_not_authority(self):
        for delta in ({"Tags":["tag:something"]},{"Sharer":2},{"Hostinfo":{"OS":"macOS"}},
                      {"Addresses":[SCOPE.phone_addresses[0]+"/32"]}):
            self.assertEqual(run(who=dict(WHO,Node=dict(WHO["Node"],**delta)))[0],BAD)

    def test_expired_key_or_live_phone_with_old_whois_is_refused(self):
        self.assertEqual(run(who=dict(WHO,Node=dict(WHO["Node"],KeyExpiry="2001-01-01T00:00:00Z")))[0],BAD)
        self.assertEqual(run(who={})[0],BAD)

    def test_no_lookup_if_elapsed_and_no_accept_if_expired_during_lookup(self):
        self.assertEqual(run(timer=500),("WINDOW_CLOSED",[]))
        self.assertEqual(run(timer=(100,100,500)),("WINDOW_CLOSED",["status","lookup","status"]))

    def test_destination_identity_rotation_during_lookup_rejected(self):
        changed=dict(LOCAL,Self=dict(LOCAL["Self"],PublicKey="nodekey:"+"d"*64))
        self.assertEqual(run(lo_after=changed)[0],"WRONG_LOCAL_NODE_OR_TAILNET")

    def test_provider_error_not_public(self):
        def refusal():
            raise OSError("SYNTHETIC-PRIVATE-LOGIN")
        self.assertEqual(run(provider=refusal)[0],"IDENTITY_CANNOT_BE_VERIFIED")


if __name__=="__main__":
    unittest.main()
