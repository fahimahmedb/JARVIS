"""Only synthetic JSON; does not execute tailscaled or a production command."""
import json
from wire_peer_observer import LIMIT, WirePeerObservation
src=["100.64.0.2/32","fd7a:115c:a1e0::2/128"]
target={"ID":42,"StableID":"synthetic-phone","Addresses":src,
        "Key":"nodekey:must-not-be-emitted"}
redacted="must-not-be-emitted"
def test(*frames, extra=()):
    obs=WirePeerObservation(stable_id="synthetic-phone",node_id=42,addresses=src)
    for x in extra: obs.feed_line(x)
    for frame in frames:
        payload=("2026/12/17 18:02:52 MapResponse: "+json.dumps(frame,indent=4)+"\n").encode()
        for line in payload.splitlines(keepends=True): obs.feed_line(line)
    out=obs.finish()
    data=json.dumps(out)
    assert all(s not in data for s in (redacted,"synthetic-phone","100.64.","fd7a:", "nodekey:"))
    return out

dont=[{"PacketFilter":[{"SrcIPs":src}]} for _ in range(5)]
a=test(*dont)
assert a["complete_control_responses"]==5 and a["result"]=="VERIFIED_PEER_NOT_SEEN_IN_OBSERVED_CONTROL_RESPONSES"
b=test(*dont,{"PeersChanged":[target]},{"KeepAlive":True})
assert b["exact_delta_entries"]==1 and b["result"]=="VERIFIED_PEER_PRESENT_IN_CONTROL_RESPONSE"
full=test({"Peers":[target]},{"PeersRemoved":[42]})
assert full["exact_full_peer_entries"]==1 and full["target_removals"]==1
assert test({"Peers":[dict(target,StableID="synthetic-other")]})["result"]=="CONTROL_OBSERVATION_INCONCLUSIVE"
assert test({"PeersChanged":[dict(target,Addresses=[src[0]])]})["peer_identity_conflicts"]==1
assert test({"Peers":[dict(target,ID="42")]})["peer_identity_conflicts"]==1
assert test({"PeersChanged":{"unexpected":1}})["unrecognized_control_shapes"]==1
assert test({},extra=[b'MapRequest: {"test":"SECRET"}\n'])["complete_control_responses"]==1
assert test({},extra=[b'MapResponse: {\n',b' "unfinished":true\n'])["incomplete_or_unparseable_responses"]==1
assert test({},extra=[b"x"*(LIMIT+1)])["result"]=="CONTROL_OBSERVATION_INCONCLUSIVE"
assert test()["result"]=="CONTROL_OBSERVATION_INCONCLUSIVE"
assert test({},extra=[b'MapResponse: {"KeepAlive":true}\n'])["complete_control_responses"]==2
print("12/12 contrôle local : filtre seul / fiche dans la carte / delta / retrait / entrées incomplètes ; aucun secret émis")
