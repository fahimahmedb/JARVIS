"""Offline guard for an operator-supplied isolated Tailscale candidate.

The caller must collect these snapshots themselves from two different local
control sockets. Do not obtain them from a request, the browser, an arbitrary
file on another host, or the old consumed launcher. Nothing here enrolls a
node, changes permissions, serves HTTP, or writes a configuration.
"""

import ipaddress
import re


TAG = "tag:jarvis-iphone-test"


def _node_addresses(node):
    addresses = [ipaddress.ip_address(v) for v in node["TailscaleIPs"]]
    if len(addresses) != 2 or {a.version for a in addresses} != {4, 6}:
        raise ValueError("dual-stack device identity required")
    return frozenset(addresses)


def _host_address(value):
    network = ipaddress.ip_network(value, strict=True)
    if network.num_addresses != 1:
        raise ValueError("not an exact host")
    return network.network_address


def _one_tcp443_only(rules, source, destination, *, src_field, dst_field, addr_field):
    if type(rules) is not list or len(rules) != 1:
        return False
    rule = rules[0]
    src = rule[src_field]
    dst = rule[dst_field]
    return (
        rule["IPProto"] == [6]
        and not any(v for k, v in rule.items()
                    if k not in {"IPProto", src_field, dst_field})
        and len(src) == len(source)
        and frozenset(map(_host_address, src)) == source
        and len(dst) == len(destination)
        and frozenset(_host_address(x[addr_field]) for x in dst) == destination
        and all(set(x) == {addr_field, "Ports"} and x["Ports"] == {"First": 443, "Last": 443}
                for x in dst)
    )


def evaluate(original, previous_prefs, candidate, candidate_prefs, netmap, serve, funnel):
    """Return one redacted decision for this pre-open check only.

    Equality in both representations deliberately rejects extra cumulative
    grants, additional ports/sources/protocols, shared nodes or reused IPs.
    Certificate issuance, effective Serve ingress and cleanup still need their
    own outside-in validation. No network workaround is implied by failure.
    """
    try:
        if previous_prefs.get("ShieldsUp") is not True:
            return "LEGACY_BASELINE_NOT_CONFIRMED"
        previous = original["Self"]
        one = list(original["Peer"].values())
        if (original["BackendState"] != "Running" or previous.get("Online") is not True
            or len(one) != 1 or one[0].get("OS") != "iOS"
            or one[0].get("Online") is not True or not previous.get("UserID")
            or previous["UserID"] != one[0].get("UserID")):
            return "OWNER_IPHONE_NOT_UNIQUE"
        phone = one[0]
        prior = _node_addresses(previous)
        source = _node_addresses(phone)
        if source & prior or not phone.get("ID") or not previous.get("ID") or phone["ID"] == previous["ID"]:
            return "OWNER_IPHONE_NOT_UNIQUE"
        team = candidate["Self"]
        addresses = _node_addresses(team)
        if (candidate["BackendState"] != "Running" or team.get("Online") is not True
            or team.get("Tags") != [TAG] or not team.get("ID")
            or team["ID"] in {previous["ID"], phone["ID"]} or addresses & (source | prior)):
            return "CANDIDATE_IS_NOT_DISTINCT"
        known = [p for p in candidate["Peer"].values()
                 if p.get("ID") == phone.get("ID") and p.get("OS") == "iOS"]
        if len(known) != 1 or _node_addresses(known[0]) != source or known[0].get("Online") is not True:
            return "OWNER_IPHONE_NOT_UNIQUE"
        dns = team["DNSName"].rstrip(".")
        if not re.fullmatch(r"[a-z0-9][a-z0-9.-]*[.]ts[.]net", dns) or dns not in candidate.get("CertDomains", []):
            return "CANDIDATE_HTTPS_DOMAIN_UNVERIFIED"
        if (candidate_prefs.get("ShieldsUp") is not True or candidate_prefs.get("RunSSH") is not False
            or candidate_prefs.get("CorpDNS") is not False or candidate_prefs.get("RouteAll") is not False
            or type(candidate_prefs.get("NetfilterMode")) is not int
            or candidate_prefs["NetfilterMode"] != 0
            or candidate_prefs.get("AppConnector") not in (None, {"Advertise": False})
            or any(candidate_prefs.get(k) for k in ("AdvertiseRoutes","ExitNodeID","AdvertiseExitNode",
                                                     "IngressEnabled"))):
            return "CANDIDATE_PREFS_UNVERIFIED"
        if type(serve) is not dict or serve or type(funnel) is not dict or funnel:
            return "CANDIDATE_NOT_CLOSED_BEFORE_OPEN"
        raw = _one_tcp443_only(netmap["PacketFilter"], source, addresses,
                              src_field="Srcs", dst_field="Dsts", addr_field="Net")
        effective = _one_tcp443_only(netmap["PacketFilterRules"], source, addresses,
                                    src_field="SrcIPs", dst_field="DstPorts", addr_field="IP")
        if not raw or not effective:
            return "EFFECTIVE_POLICY_NOT_EXACT"
    except (AttributeError, KeyError, TypeError, ValueError, IndexError):
        return "EFFECTIVE_SNAPSHOT_INCOMPLETE"
    return "OFFLINE_GATE_PASSED_NOT_OPENED"
