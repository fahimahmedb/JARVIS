"""Fixture-only counterexamples for the same-owner private HTTPS proposal."""
from copy import deepcopy
import unittest

from same_owner_preflight import witness
from test_before_after_peer import ORIG, CAND, AFTER, PHONE_KEY, PHONE, PHONE_WIRE


def sample(edit=None):
    original, candidate, netmap = map(deepcopy, (ORIG, CAND, AFTER))
    candidate["Self"].update(UserID=original["Self"]["UserID"],
                             Tags=[], DNSName="synthetic-candidate.synthetic-tailnet.ts.net.")
    candidate.update(Peer={PHONE_KEY: PHONE},
                     CertDomains=["synthetic-candidate.synthetic-tailnet.ts.net"])
    netmap["SelfNode"]["Tags"] = []
    netmap["Peers"] = [PHONE_WIRE]
    pref = {"ShieldsUp": True, "RunSSH": False, "CorpDNS": False, "RouteAll": False, "NetfilterMode": 0}
    args = [original, {"ShieldsUp": True}, candidate, pref, netmap, {}, {}]
    if edit:
        edit(args)
    out = witness(*args)
    assert not any(out[k] for k in ("route_opened", "may_open_route", "enrollment_performed", "policy_modified"))
    return out["finding"]


class Cases(unittest.TestCase):
    def test_strict_same_owner_shape(self):
        self.assertEqual(sample(), "SAME_OWNER_EXACT_PRIVATE_HTTPS_SHAPE_ONLY")

    def test_exact_phone_under_nonexact_filter_cannot_open(self):
        def change(a):
            a[4]["PacketFilter"][0]["Srcs"] = ["100.64.0.0/24", "fd7a:115c:a1e0::/64"]
            a[4]["PacketFilterRules"][0]["SrcIPs"] = ["100.64.0.0/24", "fd7a:115c:a1e0::/64"]
        self.assertEqual(sample(change), "EFFECTIVE_FILTER_CONTAINS_A_RANGE")

    def test_ssh_22_never_admitted(self):
        def change(a):
            for row in a[4]["PacketFilter"][0]["Dsts"]:
                row["Ports"] = {"First": 22, "Last": 22}
        self.assertEqual(sample(change), "EFFECTIVE_POLICY_NOT_EXACT")
        self.assertEqual(sample(lambda a: a[3].update(RunSSH=True)), "OTHER_INGRESS_OR_FORWARDING_PRESENT")

    def test_sibling_owner_device_is_not_iphone(self):
        self.assertEqual(sample(lambda a: a[4].update(Peers=[])), "EXACT_PHONE_NOT_IN_BOTH_LOCAL_VIEWS")

    def test_other_current_tailnet_refused(self):
        self.assertEqual(sample(lambda a: a[2].update(CurrentTailnet={"StableID": "alternate"})),
                         "SAME_TAILNET_NOT_ESTABLISHED")

    def test_other_owner_cannot_be_substituted(self):
        self.assertEqual(sample(lambda a: a[2]["Self"].update(UserID=2)),
                         "DISTINCT_UNTAGGED_SAME_OWNER_NODE_NOT_ESTABLISHED")

    def test_original_node_itself_never_reused(self):
        self.assertEqual(sample(lambda a: a[2]["Self"].update(ID=a[0]["Self"]["ID"])),
                         "DISTINCT_UNTAGGED_SAME_OWNER_NODE_NOT_ESTABLISHED")

    def test_node_must_be_untagged(self):
        self.assertEqual(sample(lambda a: a[2]["Self"].update(Tags=["tag:unrelated"])),
                         "DISTINCT_UNTAGGED_SAME_OWNER_NODE_NOT_ESTABLISHED")

    def test_mixed_snapshot_refused(self):
        self.assertEqual(sample(lambda a: a[4]["SelfNode"].update(Key=PHONE_KEY)),
                         "CANDIDATE_CLOSED_SNAPSHOT_NOT_BOUND")

    def test_funnel_and_unshielded_refused(self):
        self.assertEqual(sample(lambda a: a[6].update(active=True)), "NOT_SHIELDED_AND_CLOSED")
        self.assertEqual(sample(lambda a: a[3].update(ShieldsUp=False)), "NOT_SHIELDED_AND_CLOSED")

    def test_other_ingress_refused(self):
        self.assertEqual(sample(lambda a: a[3].update(AdvertiseServices=["svc:outside"])),
                         "OTHER_INGRESS_OR_FORWARDING_PRESENT")

    def test_wrong_public_key_refused_even_on_correct_address(self):
        def change(a):
            a[4]["Peers"] = [dict(PHONE_WIRE, Key=a[2]["Self"]["PublicKey"])]
        self.assertEqual(sample(change), "EXACT_PHONE_NOT_IN_BOTH_LOCAL_VIEWS")


if __name__ == "__main__":
    unittest.main()
