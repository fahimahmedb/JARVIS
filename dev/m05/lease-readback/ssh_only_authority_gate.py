"""M05 dry SSH authorization predicate: no network or activation API.

Proves only the shape of one inbound grant delivered to an already-verified,
separate, closed embedded node. It can never make a route or start a listener.
"""
import ipaddress

from before_after_peer import obj, positive
from ssh_pair_flow_gate import Scope, addresses, endpoint


def host(value):
    if type(value) is not str or "/" not in value or "%" in value:
        raise ValueError("expected an exact host prefix")
    n=ipaddress.ip_network(value,strict=True)
    if n.num_addresses!=1:
        raise ValueError("expanded source or destination prefix")
    return n.network_address


def exact_one_ssh(rows, source, destination, sfield, dfield, addrfield):
    if type(rows) is not list or len(rows)!=1 or type(rows[0]) is not dict:
        return False
    r=rows[0]
    if set(r)-{sfield,dfield,"IPProto"} and any(r[x] for x in set(r)-{sfield,dfield,"IPProto"}):
        return False
    if r.get("IPProto")!=[6] or type(r["IPProto"][0]) is not int:
        return False
    src,dst=r.get(sfield),r.get(dfield)
    ports={"First":22,"Last":22}
    if type(src) is not list or type(dst) is not list or len(src)!=2 or len(dst)!=2:
        return False
    try:
        if frozenset(map(host,src))!=source:
            return False
        return (all(type(row) is dict and set(row)=={addrfield,"Ports"} and type(row["Ports"]) is dict
                    and row["Ports"]==ports and all(type(p) is int for p in row["Ports"].values())
                    for row in dst)
                and frozenset(host(row[addrfield]) for row in dst)==destination)
    except (ValueError,TypeError,KeyError):
        return False


def dry_ssh_grant(scope, *, original, old_prefs, new_status, candidate_prefs, candidate_netmap,
                  candidate_serve, candidate_funnel, local_listeners):
    """Inputs acquired locally against the exact runtime by a separate verifier.

    Before opening still require real closed-runtime proof, the unchanged old
    node, a grant issued for this identity, one key and an absolute release
    window. This comparison alone is intentionally non-operative.
    """
    def end(label):
        return {"decision":label,"may_open_route":False,"opened_route":False}
    try:
        orig=original["Self"]
        site=obj(original.get("CurrentTailnet"))
        np=obj(new_status.get("Self"))
        origin=addresses(orig.get("TailscaleIPs"))
        ph, local=addresses(scope.phone_addresses),addresses(scope.endpoint_addresses)
        if not (type(scope) is Scope and origin and ph and local and not (origin&(ph|local) or ph&local)
                and orig.get("ID") not in (None,scope.endpoint_stable_id,scope.phone_stable_id)
                and orig.get("PublicKey") not in (None,scope.endpoint_key,scope.phone_node_key)
                and site.get("StableID")==scope.tailnet and endpoint(new_status,scope)
                and np.get("Tags") in (None,[]) and positive(np.get("UserID")) and np["UserID"]==scope.phone_owner
                and orig.get("UserID")==scope.phone_owner):
            return end("TARGET_NOT_DISTINCT_CONFIRMED_SAME_OWNER_NODE")
        if (obj(old_prefs).get("ShieldsUp") is not True or obj(candidate_prefs).get("RunSSH") is not False
                or candidate_serve!={} or candidate_funnel!={} or local_listeners!=[]):
            return end("ORIGINAL_PROTECTION_OR_NEW_CLOSED_RUNTIME_NOT_ESTABLISHED")
        if any(candidate_prefs.get(k) for k in ("AdvertiseRoutes","ExitNodeID","AdvertiseExitNode",
                                               "IngressEnabled","AdvertiseServices","RunWebClient",
                                               "RunSSH","AcceptDNS","RouteAll")):
            return end("UNNEEDED_NETWORK_CAPABILITY_PRESENT")
        n=obj(candidate_netmap.get("SelfNode"))
        if (n.get("StableID")!=scope.endpoint_stable_id or n.get("Key")!=scope.endpoint_key
                or n.get("User")!=scope.phone_owner or n.get("MachineAuthorized") is not True):
            return end("UNBOUND_EFFECTIVE_FILTER")
        if not exact_one_ssh(candidate_netmap.get("PacketFilter"),ph,local,"Srcs","Dsts","Net"):
            return end("COMPILED_FILTER_IS_NOT_ONLY_IPHONE_TO_SSH22")
        if not exact_one_ssh(candidate_netmap.get("PacketFilterRules"),ph,local,"SrcIPs","DstPorts","IP"):
            return end("CONTROL_FILTER_IS_NOT_ONLY_IPHONE_TO_SSH22")
        return end("SSH22_SOURCE_AND_DESTINATION_EXACT_FIXTURE")
    except (KeyError,AttributeError,TypeError,ValueError):
        return end("INCOMPLETE_PROTECTION_SNAPSHOT")
