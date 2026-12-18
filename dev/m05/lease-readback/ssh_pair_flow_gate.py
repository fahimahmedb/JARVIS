"""M05: pure decision, no sockets, shell calls or authority mutation.

Future embedded gateway inputs: remote socket address, LocalAPI bound to
that exact node, closed authority and monotonic deadline. Never call this
through HTTP parameters, a client header, a shared proxy, or the original-node
WhoIs. A positive dry result does not authorize an opening.
"""
from dataclasses import dataclass
import datetime as dt
import ipaddress

from before_after_peer import obj, positive, stable, key
from wire_peer_observer import host_pair

TAILSCALE_V4=ipaddress.ip_network('100.64.0.0/10')
TAILSCALE_V6=ipaddress.ip_network('fd7a:115c:a1e0::/48')


@dataclass(frozen=True)
class Scope:
    tailnet: str
    endpoint_stable_id: str
    endpoint_key: str
    endpoint_addresses: tuple
    phone_stable_id: str
    phone_node_id: int
    phone_node_key: str
    phone_owner: int
    phone_addresses: tuple
    deadline_ns: int


def addresses(values):
    if type(values) not in (tuple, list):
        return None
    if len(values) != 2 or any(type(a) is not str or "/" in a or "%" in a for a in values):
        return None
    pairs=host_pair([a + ("/128" if ":" in a else "/32") for a in values])
    return pairs if pairs and all(a in (TAILSCALE_V4 if a.version == 4 else TAILSCALE_V6) for a in pairs) else None


def ip(raw):
    if type(raw) is not str or "%" in raw or len(raw)>45:
        return None
    try:
        a = ipaddress.ip_address(raw)
        if isinstance(a, ipaddress.IPv6Address) and a.ipv4_mapped is not None:
            return None
        return a
    except ValueError:
        return None


def endpoint(snapshot, scope):
    if type(snapshot) is not dict:
        return False
    current = obj(snapshot.get("CurrentTailnet"))
    n = obj(snapshot.get("Self"))
    return (snapshot.get("BackendState") == "Running"
            and current.get("StableID") == scope.tailnet
            and n.get("ID") == scope.endpoint_stable_id
            and n.get("PublicKey") == scope.endpoint_key
            and addresses(n.get("TailscaleIPs")) == addresses(scope.endpoint_addresses))


def future_key(expiry, now):
    if type(expiry) is not str or not 1 <= len(expiry) <= 48:
        return False
    if not isinstance(now, dt.datetime) or now.tzinfo is None:
        return False
    d = dt.datetime.fromisoformat(expiry)
    return d.tzinfo is not None and d > now


def decide(scope, peer_addr, local_addr, port, *, embedded_status, embedded_whois, monotonic_ns, utcnow):
    """Call only within the still-sealed namespace/runtime on an identified socket.

    A test injects the methods. The real runtime must establish their provenance
    independently. It must close in-flight traffic with a timer even on a hung
    lookup. No operation here can call an application handler or originate a flow.
    """
    def result(label):
        return {"decision": label, "may_open_route": False, "opened_route": False}
    try:
        src, dst = ip(peer_addr), ip(local_addr)
        if not (scope.__class__ is Scope and stable(scope.tailnet)
                and stable(scope.endpoint_stable_id) and stable(scope.phone_stable_id)
                and scope.endpoint_stable_id != scope.phone_stable_id
                and key(scope.endpoint_key) and key(scope.phone_node_key)
                and scope.endpoint_key != scope.phone_node_key
                and positive(scope.phone_node_id) and positive(scope.phone_owner)
                and positive(scope.deadline_ns) and positive(monotonic_ns())):
            return result("MISSING_BOUND_SCOPE")
        ph, local = addresses(scope.phone_addresses), addresses(scope.endpoint_addresses)
        if not (ph and local and not ph & local and src in ph and dst in local
                and src.version == dst.version and type(port) is int and port == 22):
            return result("WRONG_DEVICE_ADDRESS_OR_PORT")
        if monotonic_ns() >= scope.deadline_ns:
            return result("WINDOW_CLOSED")
        if not endpoint(embedded_status(), scope):
            return result("WRONG_LOCAL_NODE_OR_TAILNET")
        viewed = obj(embedded_whois(str(src)))
        n, user = obj(viewed.get("Node")), obj(viewed.get("UserProfile"))
        if not (n.get("StableID") == scope.phone_stable_id and type(n.get("ID")) is int
                and n["ID"] == scope.phone_node_id and n.get("Key") == scope.phone_node_key
                and type(n.get("User")) is int and n["User"] == scope.phone_owner
                and type(user.get("ID")) is int and user["ID"] == scope.phone_owner
                and n.get("Tags") in (None, []) and n.get("Sharer") in (None, 0)
                and obj(n.get("Hostinfo")).get("OS") == "iOS"
                and n.get("Expired") is not True and host_pair(n.get("Addresses")) == ph
                and future_key(n.get("KeyExpiry"), utcnow())):
            return result("WRONG_OR_STALE_WIRE_PEER")
        if not endpoint(embedded_status(), scope):
            return result("WRONG_LOCAL_NODE_OR_TAILNET")
        if monotonic_ns() >= scope.deadline_ns:
            return result("WINDOW_CLOSED")
        if not future_key(n.get("KeyExpiry"), utcnow()):
            return result("WRONG_OR_STALE_WIRE_PEER")
        return result("EXACT_IPHONE_IDENTITY_IN_LOCALAPI_FIXTURE")
    except (OSError,ValueError,TypeError,AttributeError,KeyError,OverflowError,TimeoutError):
        return result("IDENTITY_CANNOT_BE_VERIFIED")
