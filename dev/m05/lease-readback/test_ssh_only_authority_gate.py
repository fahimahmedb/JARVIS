"""Only JSON fixtures; no route, no CLI or behavior change for HTTPS."""
from copy import deepcopy
import unittest

from ssh_only_authority_gate import dry_ssh_grant
from test_ssh_pair_flow_gate import SCOPE, LOCAL


def pred(edit=None):
    origin={"Self":{"ID":"synthetic-original","UserID":1,"PublicKey":"nodekey:"+"a"*64,
                    "TailscaleIPs":["100.64.0.1","fd7a:115c:a1e0::1"]},
            "CurrentTailnet":{"StableID":SCOPE.tailnet}}
    now=deepcopy(LOCAL)
    now["Self"].update(UserID=1,Tags=[])
    src=[SCOPE.phone_addresses[0]+"/32",SCOPE.phone_addresses[1]+"/128"]
    dst=[SCOPE.endpoint_addresses[0]+"/32",SCOPE.endpoint_addresses[1]+"/128"]
    TCP22={"First":22,"Last":22}
    mp={"SelfNode":{"StableID":SCOPE.endpoint_stable_id,"Key":SCOPE.endpoint_key,"MachineAuthorized":True,"User":1},
        "PacketFilter":[{"IPProto":[6],"Srcs":src,"Dsts":[{"Net":a,"Ports":TCP22} for a in dst]}],
        "PacketFilterRules":[{"IPProto":[6],"SrcIPs":src,"DstPorts":[{"IP":a,"Ports":TCP22} for a in dst]}]}
    data=dict(original=origin, old_prefs={"ShieldsUp":True}, new_status=now,
               candidate_prefs={"RunSSH":False},candidate_netmap=mp, candidate_serve={},
               candidate_funnel={},local_listeners=[])
    if edit:
        edit(data)
    cert=dry_ssh_grant(SCOPE,**data)
    assert not cert["may_open_route"] and not cert["opened_route"]
    return cert["decision"]


OK="SSH22_SOURCE_AND_DESTINATION_EXACT_FIXTURE"
SOURCE="TARGET_NOT_DISTINCT_CONFIRMED_SAME_OWNER_NODE"
SHIELD="ORIGINAL_PROTECTION_OR_NEW_CLOSED_RUNTIME_NOT_ESTABLISHED"
RAW="CONTROL_FILTER_IS_NOT_ONLY_IPHONE_TO_SSH22"
COMPILED="COMPILED_FILTER_IS_NOT_ONLY_IPHONE_TO_SSH22"


class Cases(unittest.TestCase):
    def test_exact_v6_v4_ssh(self):
        self.assertEqual(pred(),OK)

    def test_443_is_not_22_and_same_old_policy_refused(self):
        def old_https(d):
            for row in d["candidate_netmap"]["PacketFilterRules"][0]["DstPorts"]:
                row["Ports"]={"First":443,"Last":443}
        self.assertEqual(pred(old_https),RAW)

    def test_broader_source_explicit_range_refused(self):
        def broaden(d):
            d["candidate_netmap"]["PacketFilter"][0]["Srcs"]=["100.64.0.0/24","fd7a:115c:a1e0::/64"]
        self.assertEqual(pred(broaden),COMPILED)

    def test_broader_destination_or_second_rule_refused(self):
        def widen(d):
            d["candidate_netmap"]["PacketFilterRules"][0]["DstPorts"][0]["IP"]="100.64.0.0/24"
        self.assertEqual(pred(widen),RAW)
        def also(d):
            d["candidate_netmap"]["PacketFilterRules"].append({"IPProto":[17]})
        self.assertEqual(pred(also),RAW)

    def test_diffusion_or_old_shield_change_refused(self):
        self.assertEqual(pred(lambda d:d["old_prefs"].update(ShieldsUp=False)),SHIELD)
        self.assertEqual(pred(lambda d:d["candidate_funnel"].update(active=True)),SHIELD)
        self.assertEqual(pred(lambda d:d["candidate_prefs"].update(RunSSH=True)),SHIELD)

    def test_new_listener_or_relay_preexisting_refused(self):
        self.assertEqual(pred(lambda d:d["local_listeners"].append(22)),SHIELD)
        self.assertEqual(pred(lambda d:d["candidate_prefs"].update(AdvertiseRoutes=["0.0.0.0/0"])),
                         "UNNEEDED_NETWORK_CAPABILITY_PRESENT")

    def test_same_mac_user_never_licenses_using_old_endpoint(self):
        def historical(d):
            d["new_status"]["Self"]["ID"]=d["original"]["Self"]["ID"]
        self.assertEqual(pred(historical),SOURCE)

    def test_wire_proof_for_other_node_rejected_even_with_exact_acl(self):
        def unrelated(d):
            d["candidate_netmap"]["SelfNode"]["Key"]="nodekey:"+"e"*64
        self.assertEqual(pred(unrelated),"UNBOUND_EFFECTIVE_FILTER")


if __name__=="__main__":
    unittest.main()
