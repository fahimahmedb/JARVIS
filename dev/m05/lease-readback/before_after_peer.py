"""M05 v1.106.5 no-route witness. Dry-run only: no CLI, login or network code."""
import os
import re
import select
import stat
import time

from candidate_peer_observer import TAG, summary
from wire_peer_observer import LIMIT, WirePeerObservation, host_pair


MAX_STREAM = 16 * 1024 * 1024
KEY = re.compile(r"nodekey:[0-9a-f]{64}")
APPROVED = {"APPROVED_IN_MAP", "RUNNING_IMPLIES_CANDIDATE_APPROVAL"}


def obj(value):
    return value if type(value) is dict else {}


def stable(value):
    return type(value) is str and 0 < len(value) <= 256 and all(32 < ord(c) < 127 for c in value)


def key(value):
    return type(value) is str and KEY.fullmatch(value) is not None


def positive(value):
    return type(value) is int and value > 0


def status_addresses(peer):
    addrs = peer.get("TailscaleIPs")
    if type(addrs) is not list or any(type(a) is not str or "/" in a or "%" in a for a in addrs):
        return None
    return host_pair([a + ("/128" if ":" in a else "/32") for a in addrs])


def iphone_reference(legacy):
    owner = obj(obj(legacy).get("Self")).get("UserID")
    ph = [(k, v) for k, v in obj(obj(legacy).get("Peer")).items()
          if type(v) is dict and v.get("OS") == "iOS" and positive(owner)
          and type(v.get("UserID")) is int and v["UserID"] == owner]
    if len(ph) != 1:
        return None
    pub, peer = ph[0]
    sid, pair = peer.get("ID"), status_addresses(peer)
    if not (key(pub) and peer.get("PublicKey") == pub and stable(sid) and pair
            and peer.get("Online") is True and peer.get("Expired") is not True):
        return None
    return sid, pub, pair


class BeforeApply(WirePeerObservation):
    def __init__(self, phone):
        sid, _pub, pair = phone
        # The old framing helper requires a numeric ID. Its matching method is
        # entirely overridden; 1 is not consulted as an identity.
        super().__init__(stable_id=sid, node_id=1,
                         addresses=[f"{a}/{a.max_prefixlen}" for a in pair])
        self.phone = phone
        self.wire_self = None
        self.wire_filter = False
        self.phone_id = None
        self.last = "UNSEEN"
        self.bad_self = False

    def _find(self, peers):
        if peers is None:
            return False
        if type(peers) is not list:
            self.diagnostic_shapes_not_understood += 1
            return False
        sid, pub, pair = self.phone
        found = False
        for item in peers:
            if type(item) is not dict:
                self.diagnostic_shapes_not_understood += 1
                continue
            nid = item.get("ID")
            exact_sid = item.get("StableID") == sid
            exact_key = item.get("Key") == pub
            exact_ips = host_pair(item.get("Addresses")) == pair
            if (exact_sid and exact_key and exact_ips and positive(nid)
                    and self.phone_id in (None, nid) and not found):
                self.phone_id, found = nid, True
            elif exact_sid or exact_key or exact_ips or (self.phone_id is not None and nid == self.phone_id):
                self.identity_conflicts += 1
        return found

    def _receive_frame(self, value):
        if type(value) is not dict or ("KeepAlive" in value and type(value["KeepAlive"]) is not bool):
            self.damaged += 1
            return
        if value.get("KeepAlive"):
            return  # v1.106.5 ignores map content on keepalives.
        self.complete += 1
        if value.get("Node") is not None:
            node = obj(value["Node"])
            ids = node.get("StableID"), node.get("Key"), node.get("ID")
            if not (stable(ids[0]) and key(ids[1]) and positive(ids[2]) and node.get("Tags") == [TAG]):
                self.bad_self = True
            elif self.wire_self is not None and self.wire_self != ids:
                self.bad_self = True
            else:
                self.wire_self = ids
        changes = ("PacketFilter", "PacketFilters", "Peers", "PeersChanged", "PeersRemoved", "PeersChangedPatch")
        if self.wire_self is None and any(value.get(name) is not None for name in changes):
            self.bad_self = True
        if self.wire_self and (type(value.get("PacketFilter")) is list or type(value.get("PacketFilters")) is dict):
            self.wire_filter = True
        full = value.get("Peers")
        if type(full) is list and full:
            if self._find(full):
                self.full_matches += 1
                self.last = "PRESENT"
            elif self.last == "PRESENT":
                self.last = "REMOVED"
        else:
            if full is not None and type(full) is not list:
                self.diagnostic_shapes_not_understood += 1
            gone = value.get("PeersRemoved")
            if gone is not None:
                if type(gone) is not list or any(not positive(n) for n in gone):
                    self.diagnostic_shapes_not_understood += 1
                elif self.phone_id is not None and self.phone_id in gone:
                    self.removals += 1
                    self.last = "REMOVED"
            if self._find(value.get("PeersChanged")):
                self.delta_matches += 1
                self.last = "PRESENT"
        patches = value.get("PeersChangedPatch")
        if patches is not None:
            if type(patches) is not list or any(type(x) is not dict or not positive(x.get("NodeID")) for x in patches):
                self.diagnostic_shapes_not_understood += 1
            elif any(x["NodeID"] == self.phone_id and x.get("Key") not in (None, self.phone[1]) for x in patches):
                self.identity_conflicts += 1

    def read_private_pipe(self, fd, *, timeout_s=10):
        """Anonymous FIFO only. No raw output or exception; bounded time and memory."""
        try:
            if (not stat.S_ISFIFO(os.fstat(fd).st_mode)
                    or not re.fullmatch(r"pipe:\[\d+\]", os.readlink(f"/proc/self/fd/{fd}"))):
                raise ValueError("not a private pipe")
            line, overlong, total = bytearray(), False, 0
            if type(timeout_s) not in (int, float) or not 0 < timeout_s <= 10:
                raise ValueError("unsupported fixture capture window")
            deadline = time.monotonic() + timeout_s  # Fixture only, not a live wait policy.
            while total < MAX_STREAM:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not select.select([fd], [], [], remaining)[0]:
                    self.damaged += 1
                    break
                data = os.read(fd, min(8192, MAX_STREAM - total))
                if not data:
                    self.damaged += bool(line or overlong)
                    break
                total += len(data)
                while data:
                    part, sep, data = data.partition(b"\n")
                    if not overlong:
                        if len(line) + len(part) >= LIMIT:
                            self.damaged += 1
                            overlong = True
                            line.clear()
                            self._drop()
                        else:
                            line.extend(part)
                    if sep:
                        if not overlong:
                            self.feed_line(bytes(line) + b"\n")
                        overlong = False
                        line.clear()
            else:
                self.damaged += 1
        except (OSError, ValueError, RecursionError):
            self.damaged += 1
        finally:
            self.finish()


def close_witness():
    return {"schema": "JARVIS-M05-BEFORE-AFTER-PEER-OBSERVATION/1",
            "identity": "UNPROVEN", "wire": "NOT_ESTABLISHED", "after": "NOT_ESTABLISHED",
            "finding": "INCONCLUSIVE", "opened_route": False,
            "network_configuration_changed": False, "may_open_route": False}


def compare_dry(fd, *, original, original_prefs, candidate, candidate_prefs, netmap, serve,
                funnel, lock_view, captured_utc, classify_identity, timeout_s=10):
    """Fixture supplies EOF, two local views and the independent pinned M01 classifier."""
    out = close_witness()
    if (obj(original_prefs).get("ShieldsUp") is not True
            or obj(candidate_prefs).get("ShieldsUp") is not True or serve != {} or funnel != {}):
        out["finding"] = "REFUSED_UNSHIELDED_OR_OPEN_STATE"
        return out
    ref = iphone_reference(original)
    if ref is None:
        out["finding"] = "ORIGINAL_PHONE_REFERENCE_NOT_VERIFIED"
        return out
    try:
        wire = BeforeApply(ref)
        wire.read_private_pipe(fd, timeout_s=timeout_s)
        local = summary(original, original_prefs, candidate, candidate_prefs, netmap, serve, funnel)
        authority = classify_identity(original, candidate, netmap, lock_view, captured_utc)
        cand_self, net_self = obj(candidate.get("Self")), obj(netmap.get("SelfNode"))
        current = cand_self.get("ID"), cand_self.get("PublicKey"), net_self.get("ID")
        old_tail = obj(original.get("CurrentTailnet")).get("StableID")
        new_tail = obj(candidate.get("CurrentTailnet")).get("StableID")
        if authority.get("tailnet_identity") == "MISMATCH":
            out["finding"] = "DIFFERENT_TAILNET"
            return out
        if not (stable(old_tail) and old_tail == new_tail
                and authority.get("tailnet_identity") == "MATCH"
                and authority.get("candidate_snapshot") == "MATCH"
                and authority.get("candidate_approval") in APPROVED
                and authority.get("original_phone_key") == "FUTURE_AT_CAPTURE"
                and candidate.get("BackendState") == "Running"
                and current[0] == net_self.get("StableID") and current[1] == net_self.get("Key")
                and wire.wire_self == current and not wire.bad_self):
            out["finding"] = "WIRE_AND_CLIENT_CANDIDATE_NOT_BOUND"
            return out
        out["identity"] = "SAME_APPROVED_CANDIDATE"
        if local.get("compiled_tcp443") != "EXACT_PHONE_TCP443" or local.get("control_tcp443") != "EXACT_PHONE_TCP443":
            out["finding"] = "EXACT_FILTER_NOT_ESTABLISHED"
            return out
        if wire.damaged or wire.diagnostic_shapes_not_understood or wire.identity_conflicts or not wire.wire_filter:
            out["finding"] = "INCONCLUSIVE_WIRE_CAPTURE"
            return out
        raw = wire.last
        out["wire"] = {"UNSEEN": "PHONE_NOT_IN_OBSERVED_CONTROL_RESPONSES",
                       "PRESENT": "EXACT_PHONE_FROM_CONTROL",
                       "REMOVED": "CONTROL_ADDED_THEN_REMOVED_PHONE"}[raw]
        if local.get("netmap_phone") == "ABSENT" and local.get("status_phone") in {"ABSENT", "NOT_DELIVERED"}:
            out["after"] = "PHONE_MISSING_FROM_CLIENT"
        elif local.get("netmap_phone") == "EXACT" and local.get("status_phone") == "EXACT":
            sid, pub, _pair = ref
            mapped = [p for p in (netmap.get("Peers") or []) if obj(p).get("StableID") == sid]
            shown = [p for p in obj(candidate.get("Peer")).values() if obj(p).get("ID") == sid]
            if (len(mapped) == len(shown) == 1 and mapped[0].get("Key") == pub
                    and shown[0].get("PublicKey") == pub and mapped[0].get("ID") == wire.phone_id):
                out["after"] = "EXACT_PHONE_IN_BOTH_LOCAL_VIEWS"
        pair = raw, out["after"]
        if pair == ("UNSEEN", "PHONE_MISSING_FROM_CLIENT"):
            out["finding"] = "CONTROL_DID_NOT_DELIVER_PHONE_DURING_OBSERVED_WINDOW"
        elif pair == ("PRESENT", "PHONE_MISSING_FROM_CLIENT"):
            out["finding"] = ("EXACT_LOCAL_TAILNET_LOCK_FILTER_SUPPORTED"
                              if authority.get("candidate_lock_observation") == "EXACT_PHONE_IN_LOCAL_LOCK_FILTER"
                              and netmap.get("TKAEnabled") is True
                              else "DELIVERED_BY_CONTROL_BUT_MISSING_AFTER_CLIENT")
        elif pair == ("REMOVED", "PHONE_MISSING_FROM_CLIENT"):
            out["finding"] = "CONTROL_REMOVAL_EXPLAINS_FINAL_ABSENCE"
        elif pair == ("PRESENT", "EXACT_PHONE_IN_BOTH_LOCAL_VIEWS"):
            out["finding"] = "DELTA_OR_MAP_DELIVERED_AND_APPLIED"
        else:
            out["finding"] = "LOCAL_VIEWS_INCONSISTENT"
    except (ValueError, KeyError, TypeError, AttributeError, OSError, RecursionError):
        out = close_witness()
    return out
