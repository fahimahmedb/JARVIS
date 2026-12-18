"""Offline diagnostic only. Never opens a route and never runs Tailscale.

Inputs are separately acquired official v1.106.5 JSON snapshots. Output is
a fixed set of labels; raw tailnet/device IDs, addresses and keys never leave.
The grant equality and opening decisions belong to the existing M05 guard.
"""
import datetime as dt
import ipaddress
import json
from pathlib import Path
import sys


def obj(x):
    return x if type(x) is dict else {}


def text_id(x):
    return x if type(x) is str and 0<len(x)<=256 and not any(ord(c)<33 or ord(c)>126 for c in x) else None


def compare_ids(a,b):
    if a is None or b is None:
        return "UNKNOWN"
    return "MATCH" if a==b else "MISMATCH"


def address_set(values):
    if type(values) is not list or len(values)!=2:
        return None
    try:
        result=frozenset(ipaddress.ip_address(x) for x in values if type(x) is str and "%" not in x)
    except ValueError:
        return None
    return result if {i.version for i in result}=={4,6} and len(result)==2 else None


def phone_from(original):
    self_view=obj(original.get("Self"))
    subject=self_view.get("UserID")
    if type(subject) is not int or subject<=0:
        return {}
    matches=[p for p in obj(original.get("Peer")).values() if type(p) is dict and p.get("OS")=="iOS"
             and type(p.get("UserID")) is int and p.get("UserID")==subject]
    if len(matches)!=1:
        return {}
    out=matches[0]
    return out if text_id(out.get("ID")) and address_set(out.get("TailscaleIPs")) else {}


def utc(s):
    if type(s) is not str or len(s)>40:
        return None
    try:
        r=dt.datetime.fromisoformat(s)
        return r.astimezone(dt.timezone.utc) if r.tzinfo is not None else None
    except (ValueError,OverflowError):
        return None


def expiry(phone,at):
    if not phone:
        return "UNKNOWN"
    if phone.get("Expired") is True:
        return "EXPIRED_REPORTED"
    e,now=utc(phone.get("KeyExpiry")),utc(at)
    if e is None or now is None:
        return "UNKNOWN"
    return "EXPIRED_AT_CAPTURE" if e<=now else "FUTURE_AT_CAPTURE"


def machine(candidate,view):
    raw=view.get("MachineAuthorized")
    state=candidate.get("BackendState")
    if state=="NeedsMachineAuth":
        return "INCONSISTENT_APPROVAL_SNAPSHOT" if raw is True else "NEEDS_MACHINE_APPROVAL"
    if state=="Running" and raw is False:
        return "INCONSISTENT_APPROVAL_SNAPSHOT"
    if raw is True:
        return "APPROVED_IN_MAP"
    if state=="Running":
        # In this pinned client the state machine requires authorization
        # before reaching Running. This alone does not authenticate a peer.
        return "RUNNING_IMPLIES_CANDIDATE_APPROVAL"
    return "UNKNOWN"


def lock_marker(view,active_phone,candidate_self,control_lock):
    # LocalAPI names the stable field StableID (ID there is numeric).
    # CLI lock status schema 1 projects that stable value into string ID.
    if "SchemaVersion" in view and view["SchemaVersion"]!="1":
        return "LOCK_VIEW_SCHEMA_UNKNOWN"
    id_field="ID" if view.get("SchemaVersion")=="1" else "StableID"
    if ((view.get("Enabled") is True and control_lock is False) or
        (view.get("Enabled") is False and control_lock is True)):
        return "LOCK_STATE_CONFLICT_ACROSS_SNAPSHOTS"
    enabled=view.get("Enabled")
    if type(enabled) is not bool:
        return "UNKNOWN"
    if type(control_lock) is not bool:
        return "LOCK_CONTROL_STATE_NOT_ATTESTED" if enabled else "UNKNOWN"
    scope=compare_ids(text_id(view.get("NodeKey")),text_id(candidate_self.get("PublicKey")))
    if scope!="MATCH":
        return "LOCK_VIEW_NOT_BOUND_TO_CANDIDATE"
    if not enabled:
        return "DISABLED_IN_CANDIDATE_VIEWS"
    filtered=view.get("FilteredPeers")
    if type(filtered) is not list or not active_phone:
        # A nil list is never promoted into evidence of the other cause.
        return "NO_EXACT_PHONE_FILTER_EVIDENCE"
    match=[x for x in filtered if type(x) is dict and x.get(id_field)==active_phone.get("ID")]
    if len(match)==1 and address_set(match[0].get("TailscaleIPs"))==address_set(active_phone.get("TailscaleIPs")):
        return "EXACT_PHONE_IN_LOCAL_LOCK_FILTER"
    if match:
        return "FILTER_IDENTITY_OR_ADDRESS_MISMATCH"
    return "NO_EXACT_PHONE_FILTER_EVIDENCE"


def classify(original,candidate,mapped,lock_view,captured_utc):
    original,candidate,mapped,lock_view=map(obj,(original,candidate,mapped,lock_view))
    old_net=obj(original.get("CurrentTailnet")); new_net=obj(candidate.get("CurrentTailnet"))
    comparison=compare_ids(text_id(old_net.get("StableID")),text_id(new_net.get("StableID")))
    local=obj(candidate.get("Self")); self_node=obj(mapped.get("SelfNode"))
    self_id=compare_ids(text_id(local.get("ID")),text_id(self_node.get("StableID")))
    current_key=compare_ids(text_id(local.get("PublicKey")),text_id(self_node.get("Key")))
    same_node=("MISMATCH" if "MISMATCH" in (self_id,current_key) else
               "MATCH" if (self_id,current_key)==("MATCH","MATCH") else "UNKNOWN")
    phone=phone_from(original)
    peers=mapped.get("Peers")
    phone_map="UNKNOWN"
    if phone and type(peers) is list:
        if any(type(p) is not dict or text_id(p.get("StableID")) is None for p in peers):
            phone_map="UNRECOGNIZED"
        else:
            phone_map="PRESENT" if any(p.get("StableID")==phone["ID"] for p in peers) else "ABSENT"
    # This JSON value is the control plane's desired lock state, not itself
    # a proof that this client's lock authority processed the peer.
    lock_view_status=(lock_marker(lock_view,phone,local,mapped.get("TKAEnabled"))
                      if same_node=="MATCH" and comparison=="MATCH" else "LOCK_SCOPE_NOT_ATTESTED")
    approval=machine(candidate,self_node) if same_node=="MATCH" else "UNKNOWN"
    if comparison=="MISMATCH":
        why="WRONG_TAILNET_FOR_THE_OBSERVED_PAIR"
    elif same_node=="MISMATCH":
        why="STATUS_AND_NETMAP_DIFFERENT_NODE_OR_KEY"
    elif comparison!="MATCH":
        why="SAME_TAILNET_NOT_ESTABLISHED"
    elif same_node!="MATCH":
        why="NETMAP_NOT_BOUND_TO_CANDIDATE"
    elif approval in {"NEEDS_MACHINE_APPROVAL","INCONSISTENT_APPROVAL_SNAPSHOT"}:
        why=approval
    elif approval=="UNKNOWN":
        why="CANDIDATE_APPROVAL_NOT_ESTABLISHED"
    elif lock_view_status=="EXACT_PHONE_IN_LOCAL_LOCK_FILTER":
        why=("LOCAL_TAILNET_LOCK_REMOVAL_OF_EXPECTED_PHONE_SUPPORTED"
             if phone_map=="ABSENT" else "LOCK_AND_MAP_OBSERVATIONS_INCONSISTENT")
    elif phone_map=="ABSENT":
        why="PHONE_ABSENT_FROM_CLIENT_MAP_ORIGIN_UNPROVEN"
    else:
        why="NO_CAUSE_ESTABLISHED"
    return {"tailnet_identity":comparison,"candidate_snapshot":same_node,"candidate_approval":approval,
            "original_phone_key":expiry(phone,captured_utc),"netmap_phone":phone_map,
            "candidate_lock_observation":lock_view_status,"diagnosis":why,"may_open_route":False}


def bounded(path):
    def pairs(xs):
        a={}
        for k,v in xs:
            if k in a:
                raise ValueError("DUPLICATE_FIELD")
            a[k]=v
        return a
    with Path(path).open("rb") as f:
        data=f.read(65537)
    if not 0<len(data)<=65536:
        raise ValueError("INPUT_BOUND_EXCEEDED")
    return json.loads(data,object_pairs_hook=pairs)


if __name__=="__main__":
    try:
        if len(sys.argv)!=6:
            raise ValueError("USAGE")
        outcome=classify(*(bounded(p) for p in sys.argv[1:5]),captured_utc=sys.argv[5])
        print(json.dumps(outcome,sort_keys=True))
    except (ValueError,OSError,RecursionError):
        print(json.dumps({"diagnosis":"UNREADABLE_OR_UNSUPPORTED_OFFLINE_INPUT","may_open_route":False}))
        raise SystemExit(2)
