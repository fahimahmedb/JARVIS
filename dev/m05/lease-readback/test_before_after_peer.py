"""Dry A/B only: real anonymous pipe, fictional maps and no Tailscale process."""
from copy import deepcopy
import json
import os
import threading
import unittest

from before_after_peer import BeforeApply, compare_dry, iphone_reference
from detached_tailnet_guard import TAG
from peer_identity_admission_evidence import classify
from wire_peer_observer import LIMIT


PHONE_KEY = "nodekey:" + "2" * 64
DEST_KEY = "nodekey:" + "3" * 64
PH = ["100.64.0.2/32", "fd7a:115c:a1e0::2/128"]
DST = ["100.64.0.3/32", "fd7a:115c:a1e0::3/128"]
TOKEN = "SYNTHETIC-CREDENTIAL-MUST-NEVER-LEAVE-PIPE"
TAIL = {"StableID": "PRIVATE-SYNTHETIC-TAILNET"}
PHONE = {"ID": "synthetic-iphone", "PublicKey": PHONE_KEY, "OS": "iOS", "UserID": 1,
         "TailscaleIPs": [a.split("/")[0] for a in PH], "KeyExpiry": "2030-01-01T00:00:00+00:00",
         "Online": True, "Expired": False}
PHONE_WIRE = {"ID": 42, "StableID": PHONE["ID"], "Key": PHONE_KEY, "Addresses": PH}
DEST_WIRE = {"ID": 59, "StableID": "synthetic-candidate", "Key": DEST_KEY, "Tags": [TAG],
             "MachineAuthorized": True, "Addresses": DST}
ORIG = {"BackendState": "Running", "CurrentTailnet": TAIL,
        "Self": {"ID": "synthetic-historical", "UserID": 1, "Online": True,
                 "TailscaleIPs": ["100.64.0.1", "fd7a:115c:a1e0::1"]},
        "Peer": {PHONE_KEY: PHONE}}
CAND = {"BackendState": "Running", "CurrentTailnet": TAIL, "Peer": None,
        "Self": {"ID": DEST_WIRE["StableID"], "PublicKey": DEST_KEY, "Online": True, "Tags": [TAG],
                 "TailscaleIPs": [a.split("/")[0] for a in DST]}}
START = {"Node": DEST_WIRE, "PacketFilter": [{"SrcIPs": PH, "DstPorts":
         [{"IP": addr, "Ports": {"First": 443, "Last": 443}} for addr in DST], "IPProto": [6]}]}
DELTA = {"PeersChanged": [PHONE_WIRE]}
AFTER = {"SelfNode": DEST_WIRE, "Peers": [], "TKAEnabled": False,
         "PacketFilterRules": START["PacketFilter"],
         "PacketFilter": [{"Srcs": PH, "Dsts": [{"Net": a, "Ports": {"First": 443, "Last": 443}}
                                               for a in DST], "IPProto": [6]}]}


def frame(value):
    return ("2026/12/18 19:42:00 MapResponse: " + json.dumps(value, indent=4) + "\n").encode()


def dry(frames, *, installed=False, **overrides):
    args = deepcopy(dict(original=ORIG, original_prefs={"ShieldsUp": True},
                         candidate=CAND, candidate_prefs={"ShieldsUp": True}, netmap=AFTER,
                         serve={}, funnel={}, lock_view={"Enabled": False},
                         captured_utc="2026-12-18T19:42:00+00:00", classify_identity=classify))
    if installed:
        args["candidate"]["Peer"] = {PHONE_KEY: PHONE}
        args["netmap"]["Peers"] = [PHONE_WIRE]
    args.update(overrides)
    private = ('2026/12/18 19:42:00 MapRequest: {"token":"' + TOKEN + '"}\n').encode()
    chunks = [private] + [fr if type(fr) is bytes else frame(fr) for fr in frames]
    rfd,wfd = os.pipe()
    def writer():
        try:
            for data in chunks:
                for start in range(0, len(data), 31):
                    os.write(wfd, data[start:start+31])
        except BrokenPipeError:
            pass
        finally:
            os.close(wfd)
    write = threading.Thread(target=writer)
    write.start()
    try:
        witness = compare_dry(rfd, **args)
    finally:
        os.close(rfd)
        write.join(timeout=3)
    assert not write.is_alive()
    serial = json.dumps(witness)
    assert not any(s in serial for s in (TOKEN, "synthetic-", "100.64.", "fd7a:", "nodekey:", "PRIVATE-"))
    assert not any(witness[k] for k in ("opened_route", "network_configuration_changed", "may_open_route"))
    return witness["finding"]


class Cases(unittest.TestCase):
    def test_non_pipe_handle_cannot_supply_wire_proof(self):
        fd = os.open("/dev/null", os.O_RDONLY)
        try:
            wire = BeforeApply(iphone_reference(ORIG))
            wire.read_private_pipe(fd)
        finally:
            os.close(fd)
        self.assertEqual(wire.finish()["result"], "CONTROL_OBSERVATION_INCONCLUSIVE")

    def test_A_grant_only(self):
        self.assertEqual(dry([START]), "CONTROL_DID_NOT_DELIVER_PHONE_DURING_OBSERVED_WINDOW")

    def test_B_only_delta_differs_and_applies(self):
        self.assertEqual(dry([START, DELTA], installed=True), "DELTA_OR_MAP_DELIVERED_AND_APPLIED")

    def test_B_received_missing_after(self):
        self.assertEqual(dry([START, DELTA]), "DELIVERED_BY_CONTROL_BUT_MISSING_AFTER_CLIENT")

    def test_B_exact_tka(self):
        lock = {"SchemaVersion": "1", "Enabled": True, "NodeKey": DEST_KEY,
                "FilteredPeers": [{"ID": PHONE["ID"], "TailscaleIPs": PHONE["TailscaleIPs"]}]}
        nmap = dict(AFTER, TKAEnabled=True)
        self.assertEqual(dry([START, DELTA], lock_view=lock, netmap=nmap),
                         "EXACT_LOCAL_TAILNET_LOCK_FILTER_SUPPORTED")

    def test_B_tka_wrong_scope_never_explains(self):
        lock = {"SchemaVersion": "1", "Enabled": True, "NodeKey": PHONE_KEY,
                "FilteredPeers": [{"ID": PHONE["ID"], "TailscaleIPs": PHONE["TailscaleIPs"]}]}
        self.assertEqual(dry([START, DELTA], lock_view=lock, netmap=dict(AFTER, TKAEnabled=True)),
                         "DELIVERED_BY_CONTROL_BUT_MISSING_AFTER_CLIENT")

    def test_control_removes_after_delivery(self):
        self.assertEqual(dry([START, DELTA, {"PeersRemoved": [42]}]), "CONTROL_REMOVAL_EXPLAINS_FINAL_ABSENCE")

    def test_empty_peer_array_does_not_remove(self):
        self.assertEqual(dry([START, DELTA, {"Peers": []}], installed=True),
                         "DELTA_OR_MAP_DELIVERED_AND_APPLIED")

    def test_nonempty_full_map_replaces_prior_peer(self):
        other = {"ID": 44, "StableID": "synthetic-other", "Key": "nodekey:" + "4" * 64,
                 "Addresses": ["100.64.0.4/32", "fd7a:115c:a1e0::4/128"]}
        self.assertEqual(dry([START, DELTA, {"Peers": [other]}]), "CONTROL_REMOVAL_EXPLAINS_FINAL_ABSENCE")

    def test_heartbeat_cannot_supply_phone(self):
        self.assertEqual(dry([START, {"KeepAlive": True, **DELTA}]),
                         "CONTROL_DID_NOT_DELIVER_PHONE_DURING_OBSERVED_WINDOW")

    def test_heartbeat_only_cannot_prove_absence(self):
        self.assertEqual(dry([{"KeepAlive": True, **START}]), "WIRE_AND_CLIENT_CANDIDATE_NOT_BOUND")

    def test_duplicate_keys_do_not_supply_absence(self):
        self.assertEqual(dry([START, b'MapResponse: {"Peers": [], "Peers": []}\n']), "INCONCLUSIVE_WIRE_CAPTURE")

    def test_truncated_frame_never_proves_absence(self):
        self.assertEqual(dry([START, b'MapResponse: {\n', b"lack-of-closing-brace"]), "INCONCLUSIVE_WIRE_CAPTURE")

    def test_oversize_never_proves_absence(self):
        self.assertEqual(dry([START, b"x" * (LIMIT+1) + b"\n"]), "INCONCLUSIVE_WIRE_CAPTURE")

    def test_wrong_public_key_or_key_patch_does_not_count(self):
        self.assertEqual(dry([START, {"PeersChanged": [dict(PHONE_WIRE, Key=DEST_KEY)]}]),
                         "INCONCLUSIVE_WIRE_CAPTURE")
        self.assertEqual(dry([START, DELTA, {"PeersChangedPatch": [{"NodeID": 42, "Key": DEST_KEY}]}]),
                         "INCONCLUSIVE_WIRE_CAPTURE")

    def test_wrong_candidate_or_network_never_locates_fault(self):
        self.assertEqual(dry([START], candidate=dict(CAND, CurrentTailnet={"StableID": "synthetic-other"})),
                         "DIFFERENT_TAILNET")
        self.assertEqual(dry([START, {"Node": dict(DEST_WIRE, ID=60)}]),
                         "WIRE_AND_CLIENT_CANDIDATE_NOT_BOUND")

    def test_required_iphone_reference_is_from_status(self):
        bad_phone = dict(PHONE, PublicKey=DEST_KEY)
        self.assertEqual(dry([START], original=dict(ORIG, Peer={PHONE_KEY: bad_phone})),
                         "ORIGINAL_PHONE_REFERENCE_NOT_VERIFIED")

    def test_local_views_skew_is_inconclusive(self):
        self.assertEqual(dry([START, DELTA], netmap=dict(AFTER, Peers=[PHONE_WIRE])),
                         "LOCAL_VIEWS_INCONSISTENT")

    def test_effective_filter_or_protection_drift_refused(self):
        self.assertEqual(dry([START], netmap=dict(AFTER, PacketFilterRules=[])),
                         "EXACT_FILTER_NOT_ESTABLISHED")
        self.assertEqual(dry([START], candidate_prefs={"ShieldsUp": False}),
                         "REFUSED_UNSHIELDED_OR_OPEN_STATE")
        self.assertEqual(dry([START], serve={"synthetic-name": {"TCP": True}}),
                         "REFUSED_UNSHIELDED_OR_OPEN_STATE")


if __name__ == "__main__":
    unittest.main()
