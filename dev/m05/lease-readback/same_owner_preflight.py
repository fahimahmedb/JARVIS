"""M05 DEV: evaluate the *shape* of a same-owner replacement; cannot enroll/open."""
from before_after_peer import iphone_reference, key, obj, stable, status_addresses
from detached_tailnet_guard import TAG, diagnose
from wire_peer_observer import host_pair


def witness(original, original_prefs, candidate, candidate_prefs, netmap, serve, funnel):
    """Reuse the closed guard after replacing only the candidate identity proof.

    No CLI, authorization reader, fallback on tag failure, or effect. A success
    is explicitly non-operative. The already staged tagged launcher is unchanged.
    """
    def end(label):
        return {"finding": label, "route_opened": False, "may_open_route": False,
                "enrollment_performed": False, "policy_modified": False}
    try:
        # Use the same immutable identities as the documented historic channel.
        if (obj(original_prefs).get("ShieldsUp") is not True
                or obj(candidate_prefs).get("ShieldsUp") is not True
                or type(serve) is not dict or serve or type(funnel) is not dict or funnel):
            return end("NOT_SHIELDED_AND_CLOSED")
        expected = iphone_reference(original)
        if expected is None:
            return end("OWNER_IPHONE_NOT_VERIFIED")
        sid, phonekey, addrs = expected
        old, new = obj(original.get("Self")), obj(candidate.get("Self"))
        owner = old.get("UserID")
        tail = obj(original.get("CurrentTailnet")).get("StableID")
        if not stable(tail) or obj(candidate.get("CurrentTailnet")).get("StableID") != tail:
            return end("SAME_TAILNET_NOT_ESTABLISHED")
        if (new.get("Tags") not in (None, []) or not stable(new.get("ID"))
                or type(new.get("UserID")) is not int or new["UserID"] != owner
                or new["ID"] in {old.get("ID"), sid} or not key(new.get("PublicKey"))
                or new.get("PublicKey") in {old.get("PublicKey"), phonekey}):
            return end("DISTINCT_UNTAGGED_SAME_OWNER_NODE_NOT_ESTABLISHED")
        ns = obj(netmap.get("SelfNode"))
        npair = status_addresses(new)
        if (not npair or ns.get("StableID") != new["ID"] or ns.get("Key") != new["PublicKey"]
                or ns.get("Tags") not in (None, []) or ns.get("MachineAuthorized") is not True
                or host_pair(ns.get("Addresses")) != npair):
            return end("CANDIDATE_CLOSED_SNAPSHOT_NOT_BOUND")
        # No routing or relay feature, including features added after the old
        # broad check. Access tests are on the two exact device identities only.
        if (candidate.get("BackendState") != "Running"
                or any(candidate_prefs.get(k) for k in ("AdvertiseRoutes", "ExitNodeID", "AdvertiseExitNode",
                                                       "IngressEnabled", "AdvertiseServices", "RunWebClient",
                                                       "AutoExitNode", "RunSSH"))
                or candidate.get("TailscaleSSHEnabled") is True
                or candidate["Self"].get("PrimaryRoutes")):
            return end("OTHER_INGRESS_OR_FORWARDING_PRESENT")
        shown = [(k, p) for k,p in obj(candidate.get("Peer")).items() if obj(p).get("ID") == sid]
        mapped = [p for p in (netmap.get("Peers") or []) if obj(p).get("StableID") == sid]
        if (len(shown) != 1 or len(mapped) != 1 or shown[0][0] != phonekey
                or shown[0][1].get("PublicKey") != phonekey or mapped[0].get("Key") != phonekey
                or host_pair(mapped[0].get("Addresses")) != addrs
                or shown[0][1].get("Online") is not True or shown[0][1].get("Expired") is True):
            return end("EXACT_PHONE_NOT_IN_BOTH_LOCAL_VIEWS")
        # The existing guard expects a tagged candidate. This tag is only a
        # local adapter in a pure function. The *input* is checked untagged,
        # and both ACL representations, HTTPS origin, IPs, privacy preferences
        # and all other original guard checks remain unchanged. No status is written.
        guarded_candidate = dict(candidate, Self=dict(new, Tags=[TAG]))
        prev = diagnose(original, original_prefs, guarded_candidate, candidate_prefs, netmap, serve, funnel)
        if prev != "OFFLINE_GATE_PASSED_NOT_OPENED":
            return end(prev)
        return end("SAME_OWNER_EXACT_PRIVATE_HTTPS_SHAPE_ONLY")
    except (ValueError, KeyError, TypeError, AttributeError, IndexError):
        return end("INCOMPLETE_OR_UNRECOGNIZED_CLOSED_SNAPSHOT")
