"""Read-only evidence from an already-enrolled, shielded M05 candidate.

This observer cannot start/enrol/reconnect the node, create a certificate,
publish Serve, alter a policy or disclose raw addresses/keys. The caller owns
the temporary node lifecycle and must dispose of it in all cases.
"""
import ipaddress
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import time

from detached_tailnet_guard import TAG, _node_addresses, _one_tcp443_only, diagnose

ORIGINAL=Path("/run/tailscale/tailscaled.sock")
TAILSCALE="/usr/bin/tailscale"
ALLOWED={("status","--json","--peers=true"),("debug","prefs"),("debug","netmap"),
         ("serve","status","--json"),("funnel","status","--json")}
AFTER=(0,1.5,4,8,12)


def require(ok,label):
    if not ok:
        raise RuntimeError(label)


def _query(sock,args):
    require(args in ALLOWED and (sock!=ORIGINAL or args in
            {("status","--json","--peers=true"),("debug","prefs")}),
            "OBSERVER_COMMAND_NOT_READ_ONLY")
    try:
        p=subprocess.run([TAILSCALE,"--socket",str(sock),*args],capture_output=True,timeout=2,
                         check=True,stdin=subprocess.DEVNULL)
        return json.loads(p.stdout)
    except (subprocess.SubprocessError,OSError,TypeError,ValueError):
        return None


def _candidate_socket(sock):
    p=Path(sock)
    require(p.parent.parent==Path("/tmp") and p.name=="new.sock"
            and bool(re.fullmatch(r"m05-ephemeral-[a-zA-Z0-9_]{8,32}",p.parent.name))
            and p.resolve()==p and p!=ORIGINAL,"OBSERVER_NEEDS_M05_CANDIDATE_SOCKET")
    dr=p.parent.lstat()
    sk=p.lstat()
    require(stat.S_ISDIR(dr.st_mode) and not dr.st_mode&0o077 and stat.S_ISSOCK(sk.st_mode)
            and dr.st_uid==sk.st_uid==os.geteuid(),"OBSERVER_CANDIDATE_OWNERSHIP_NOT_EXACT")
    return p


def _ips_of_view(p):
    addresses=p.get("Addresses")
    if type(addresses) is not list:
        return None
    try:
        n=[ipaddress.ip_network(x,strict=True) for x in addresses]
        if len(n)!=2 or {x.version for x in n}!={4,6} or any(x.num_addresses!=1 for x in n):
            return None
        return frozenset(x.network_address for x in n)
    except (ValueError,TypeError):
        return None


def _rule_state(doc,key,source,dest,*fields):
    if not isinstance(doc,dict) or key not in doc: return "NOT_DELIVERED"
    rules=doc[key]
    if rules is None or rules==[]: return "EMPTY"
    try:
        good=_one_tcp443_only(rules,source,dest,src_field=fields[0],dst_field=fields[1],addr_field=fields[2])
    except (ValueError,KeyError,AttributeError,TypeError,IndexError):
        return "UNRECOGNIZED"
    return "EXACT_PHONE_TCP443" if good else "NONEXACT"


def summary(legacy,legacy_prefs,current,current_prefs,mapping,serve,funnel):
    out={"status_phone":"NOT_DELIVERED","netmap_phone":"NOT_DELIVERED",
         "compiled_tcp443":"UNRESOLVED","control_tcp443":"UNRESOLVED",
         "effective_gate":"IDENTITIES_NOT_READY"}
    if (not isinstance(legacy_prefs,dict) or legacy_prefs.get("ShieldsUp") is not True
       or not isinstance(current_prefs,dict) or current_prefs.get("ShieldsUp") is not True
       or serve!={} or funnel!={}):
        out["effective_gate"]="OBSERVER_REFUSES_UNSHIELDED_OR_OPEN_STATE"
        return out
    try:
        old=legacy["Self"]; now=current["Self"]
        one=[p for p in (legacy.get("Peer") or {}).values() if p.get("OS")=="iOS"
             and old.get("UserID") is not None and old.get("UserID")==p.get("UserID")]
        if len(one)!=1 or not one[0].get("ID") or not old.get("ID") or not now.get("ID"):
            return out
        phone=one[0]; src=_node_addresses(phone); dst=_node_addresses(now)
        if now.get("Tags")!=[TAG] or now["ID"] in {old["ID"],phone["ID"]} or dst & (_node_addresses(old) | src):
            out["effective_gate"]="CANDIDATE_IS_NOT_DISTINCT"
            return out
    except (AttributeError,KeyError,TypeError,ValueError):
        return out

    peer=current.get("Peer")
    if isinstance(peer,dict):
        out["status_phone"]="ABSENT"
        for p in peer.values():
            if isinstance(p,dict) and p.get("ID")==phone["ID"]:
                try:
                    out["status_phone"]="EXACT" if p.get("OS")=="iOS" and _node_addresses(p)==src else "MISMATCH"
                except (KeyError,TypeError,ValueError):
                    out["status_phone"]="MISMATCH"
                break
    if isinstance(mapping,dict) and type(mapping.get("Peers")) is list:
        out["netmap_phone"]="ABSENT"
        for p in mapping["Peers"]:
            if isinstance(p,dict) and p.get("StableID")==phone["ID"]:
                out["netmap_phone"]="EXACT" if (_ips_of_view(p)==src) else "MISMATCH"
                break

    out["compiled_tcp443"]=_rule_state(mapping,"PacketFilter",src,dst,"Srcs","Dsts","Net")
    out["control_tcp443"]=_rule_state(mapping,"PacketFilterRules",src,dst,"SrcIPs","DstPorts","IP")
    out["effective_gate"]=diagnose(legacy,legacy_prefs,current,current_prefs,mapping,serve,funnel)
    return out


def sample_existing(sock):
    """Sample one existing candidate. No registration, write, certificate or listener."""
    path=_candidate_socket(sock)
    time0=time.monotonic()
    samples=[]
    for offset in AFTER:
        time.sleep(max(0,time0+offset-time.monotonic()))
        old=_query(ORIGINAL,("status","--json","--peers=true"))
        oldpref=_query(ORIGINAL,("debug","prefs"))
        p=_query(path,("debug","prefs"))
        serve=_query(path,("serve","status","--json"))
        funnel=_query(path,("funnel","status","--json"))
        if (not isinstance(oldpref,dict) or oldpref.get("ShieldsUp") is not True
           or not isinstance(p,dict) or p.get("ShieldsUp") is not True or serve!={} or funnel!={}):
            samples.append({"at_or_after_s":offset,"effective_gate":"OBSERVER_REFUSES_UNSHIELDED_OR_OPEN_STATE"})
            break
        candidate=_query(path,("status","--json","--peers=true"))
        netmap=_query(path,("debug","netmap"))
        samples.append(dict(at_or_after_s=offset,**summary(old,oldpref,candidate,p,netmap,serve,funnel)))
    return {"schema":"JARVIS-M05-CANDIDATE-PEER-FILTER-OBSERVATION/1","samples":samples,
            "network_configuration_changed":False,"opened_route":False}
