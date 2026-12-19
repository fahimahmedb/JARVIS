"""Offline parser for exact v1.106.5 MapResponse log framing.

Keep it on the private pipe of a future isolated diagnostic, not system logs.
Does not read keys, run daemons, change prefs, open sockets, or grant access.
Raw JSON is bounded and transient; only fixed labels and counters leave it.
"""
import ipaddress
import json
import re


FRAME=re.compile(r"^(?:(?:\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2})(?:\.\d+)?\s+)?MapResponse:\s*(\{.*)?$")
LIMIT=262144


def host_pair(values):
    if type(values) is not list:
        return None
    try:
        nets=[ipaddress.ip_network(s,strict=True) for s in values]
    except (ValueError,TypeError):
        return None
    if len(nets)!=2 or {n.version for n in nets}!={4,6} or any(n.num_addresses!=1 for n in nets):
        return None
    return frozenset(n.network_address for n in nets)


def _object(pairs):
    out={}
    for name,value in pairs:
        if name in out:
            raise ValueError("duplicate JSON field")
        out[name]=value
    return out


class WirePeerObservation:
    def __init__(self, *, stable_id, node_id, addresses):
        if not isinstance(stable_id,str) or not stable_id or type(node_id) is not int or node_id<=0:
            raise ValueError("observer needs a previously verified peer identity")
        self._identity=stable_id
        self._numeric=node_id
        self._net=host_pair(addresses)
        if self._net is None:
            raise ValueError("observer needs exactly the two verified addresses")
        self._buffer=None
        self._length=0
        self._closed=False
        self.complete=0
        self.damaged=0
        self.full_matches=0
        self.delta_matches=0
        self.identity_conflicts=0
        self.removals=0
        self.diagnostic_shapes_not_understood=0

    def _drop(self):
        self._buffer=None
        self._length=0

    def _receive_frame(self,value):
        if type(value) is not dict:
            self.damaged+=1
            return
        self.complete+=1
        for key in ("Peers","PeersChanged"):
            peers=value.get(key)
            if peers is None:
                continue
            if type(peers) is not list:
                self.diagnostic_shapes_not_understood+=1
                continue
            for peer in peers:
                if type(peer) is not dict:
                    self.diagnostic_shapes_not_understood+=1
                    continue
                sid=peer.get("StableID")
                nid=peer.get("ID")
                ips=host_pair(peer.get("Addresses"))
                same_stable=sid==self._identity
                same_number=type(nid) is int and nid==self._numeric
                if same_stable and same_number and ips==self._net:
                    if key=="Peers":
                        self.full_matches+=1
                    else:
                        self.delta_matches+=1
                elif same_stable or same_number or ips==self._net:
                    self.identity_conflicts+=1
        gone=value.get("PeersRemoved")
        if gone is not None:
            if type(gone) is not list or any(type(v) is not int for v in gone):
                self.diagnostic_shapes_not_understood+=1
            elif self._numeric in gone:
                self.removals+=1

    def feed_line(self, line):
        if self._closed:
            raise ValueError("observation already closed")
        if type(line) is not bytes:
            raise TypeError("expect a private byte line")
        if len(line)>LIMIT:
            self.damaged+=1
            self._drop()
            return
        try:
            s=line.decode("utf-8").rstrip("\r\n")
        except UnicodeDecodeError:
            self.damaged+=1
            self._drop()
            return
        match=FRAME.fullmatch(s)
        if match:
            if self._buffer is not None:
                self.damaged+=1
            start=match[1]
            if not start:
                self.damaged+=1
                self._drop()
                return
            self._buffer=[start]
            self._length=len(start)
        elif self._buffer is not None:
            self._length+=len(s)+1
            if self._length>LIMIT:
                self.damaged+=1
                self._drop()
                return
            self._buffer.append(s)
        else:
            return

        # json.Indent in v1.106.5 emits a single-line object for short empty
        # messages, or a root closing brace on its own unindented line.
        # Do not dump a parse error or the buffered string.
        end=(match and s.rstrip().endswith("}")) or (not match and s=="}")
        if end:
            try:
                self._receive_frame(json.loads("\n".join(self._buffer),object_pairs_hook=_object))
            except (ValueError,TypeError,RecursionError):
                self.damaged+=1
            finally:
                self._drop()

    def finish(self):
        if not self._closed and self._buffer is not None:
            self.damaged+=1
            self._drop()
        self._closed=True
        if self.full_matches or self.delta_matches:
            result="VERIFIED_PEER_PRESENT_IN_CONTROL_RESPONSE"
        elif not self.complete or self.damaged or self.diagnostic_shapes_not_understood or self.identity_conflicts:
            result="CONTROL_OBSERVATION_INCONCLUSIVE"
        else:
            result="VERIFIED_PEER_NOT_SEEN_IN_OBSERVED_CONTROL_RESPONSES"
        return {"result":result,"complete_control_responses":self.complete,
                "incomplete_or_unparseable_responses":self.damaged,
                "unrecognized_control_shapes":self.diagnostic_shapes_not_understood,
                "exact_full_peer_entries":self.full_matches,"exact_delta_entries":self.delta_matches,
                "peer_identity_conflicts":self.identity_conflicts,"target_removals":self.removals,
                "opened_route":False}
