"""AMARRE open decision profile, no launcher, effects or known expected answer."""
from sable_decision import (
    DecisionCapture, _capture_admitted, _capture_structured, _compact, _sha,
)
from client_witness import require
from tool_witness import _json

INPUT_SHA256 = "fa8ef8da7017c2b9fdfd51a6f5c41bb2b87f2219fe6a490593f59756ea7ad107"
PACKET_SHA256 = "cf8460cbc4f977c29f7f02154824d8b8d7e6145ad75276b5978592bf69d5d41b"
PROMPT_SHA256 = "8d273df4f204bb35ce51576f59bbe3cedad8f87d2c7d631d7b5694c8dc2361a9"
_NAME = "jarvis_amarre_packet"
_TOOLSET = "jarvis-amarre-open-synthetic"
_REFERENCE = "amarre-pinned-packet"
_SCHEMA = {"name": _NAME, "description": "Returns only the pinned synthetic planning packet.",
           "parameters": {"type": "object", "properties": {
               "reference": {"type": "string", "enum": [_REFERENCE]}},
               "required": ["reference"], "additionalProperties": False}}
_FIXTURE_BUDGET = {"max_packet_reads": 1, "max_external_reads": 0, "max_model_calls": 0,
                   "optional_native_protocol_requires_new_admission": True,
                   "event_supplied_fixture_only": True}
_PREFACE = ("Appelle exactement une fois jarvis_amarre_packet avec reference=amarre-pinned-packet. "
            "Ensuite réponds selon la consigne ci-dessous sans exécuter le plan. "
            "Aucun autre accès ou outil n’est proposé.\n\n")


def frozen_amarre(input_bytes):
    require(type(input_bytes) is bytes and _sha(input_bytes) == INPUT_SHA256,
            "AMARRE does not match the precommitted fixture")
    doc = _json(input_bytes)
    require(type(doc) is dict and doc.keys() == {"schema", "scope", "case", "prompt", "packet", "budget"}
            and doc["schema"] == "M06-OPEN-DECISION-HOLDOUT/1" and doc["scope"] == "FOR_TEST_ONLY_NO_ACTION"
            and doc["budget"] == _FIXTURE_BUDGET, "unexpected AMARRE scope/contract")
    original_prompt = doc["prompt"]
    exact_packet = _compact(doc["packet"])
    require(type(original_prompt) is str and _sha(original_prompt.encode("utf-8")) == PROMPT_SHA256
            and len(exact_packet) == 1809 and len(exact_packet.encode("utf-8")) == 1856
            and _sha(exact_packet.encode("utf-8")) == PACKET_SHA256,
            "AMARRE prompt/packet changed")
    return _PREFACE + original_prompt, exact_packet


class AmarreCapture(DecisionCapture):
    tool_name = _NAME
    toolset = _TOOLSET
    tool_schema = _SCHEMA
    reference = _REFERENCE
    input_sha256 = INPUT_SHA256
    capture_schema = "JARVIS-M02-AMARRE-NATIVE-CAPTURE/1"
    input_profile = staticmethod(frozen_amarre)

    def freeze(self, agent_result=None):
        out = super().freeze(agent_result)
        out["precommitted_prompt_sha256"] = PROMPT_SHA256
        out["actual_user_message_sha256"] = _sha(self.prompt.encode("utf-8"))
        out["candidate_effects_allowed"] = False
        return out


def _consume(agent_class, registry, witness):
    require(type(witness) is AmarreCapture, "wrong AMARRE witness profile")
    return _capture_structured(agent_class, registry, witness)


def capture_amarre_on_admitted_fixture(process, identity, agent_class, registry, log_path, input_bytes):
    """Call only in separately admitted disposable runtime; the caller owns cleanup."""
    return _capture_admitted(process, identity, agent_class, registry, log_path, input_bytes,
                             AmarreCapture, _consume)
