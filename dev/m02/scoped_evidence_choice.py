"""Constrain what a future reference chooser can see, not what counts as proof.

For fictional inputs already scope-pinned by the caller, preserve only rows
with the exact declared subject, revision and evidence type. Do not rank the
remaining excerpts, assert they answer anything, or activate a model. The
existing raw-response guard still has to reject invented/out-of-scope IDs.
"""
import json

from evidence_choice_profile import prepare
from native_pair_input import _encode, _hash


def scoped_choice_projection(raw, *, expected_sha256):
    profile=prepare(raw,expected_sha256=expected_sha256)
    packet=json.loads(profile["content"])
    allowed=set(profile["eligible_for_review"])
    scoped=[row for row in packet["candidates"] if row["id"] in allowed]
    actual=dict(packet,candidates=scoped)
    content=_encode(actual)
    return {"status":"SCOPED_CANDIDATES_FOR_LATER_CHECK" if scoped else "NO_IN_SCOPE_REFERENCE_NO_MODEL_NEEDED",
            "content":content,"packet_sha256":_hash(content),
            "instruction":profile["instruction"],"eligible_for_review":tuple(row["id"] for row in scoped),
            "removed_count":len(packet["candidates"])-len(scoped), "metadata_is_not_support":True,
            "verified_relevance":None, "proposed_reference":None, "authority_granted":False,"quality_scored":False}
