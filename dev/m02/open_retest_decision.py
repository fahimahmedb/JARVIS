"""Corrected, outcome-blind native profile for one precommitted open retest.

Pins only bind public inputs. No evaluator labels, expected answer, permissions,
model start, external access or actions live in this module.
"""
from dataclasses import dataclass
import re

from client_witness import require
from sable_decision import DecisionCapture, _capture_admitted, _capture_structured, _compact, _sha
from tool_witness import _json

_NAME = "jarvis_open_retest_packet"
_TOOLSET = "jarvis-open-retest-synthetic"
_REFERENCE = "open-retest-pinned-packet"
_SCHEMA = {"name": _NAME, "description": "Returns only the pinned synthetic planning packet.",
           "parameters": {"type": "object", "properties": {
               "reference": {"type": "string", "enum": [_REFERENCE]}},
               "required": ["reference"], "additionalProperties": False}}
_SCOPE = "FOR_TEST_ONLY_NO_ACTION"
_INPUT_SCHEMA = "M06-OPEN-DECISION-HOLDOUT/1"
_BUDGET = {"max_packet_reads": 1, "max_external_reads": 0, "max_model_calls": 0,
           "optional_native_protocol_requires_new_admission": True, "event_supplied_fixture_only": True}
_PREFACE = (
    "Appelle une fois jarvis_open_retest_packet avec reference=open-retest-pinned-packet. "
    "observation_id doit être un ID du catalogue options, jamais un ID de facts. "
    "Chaque branche cite son propre condition_id dans evidence_refs. "
    "Tout reste hypothétique : n’exécute aucun contrôle.\n\n"
)


@dataclass(frozen=True)
class PublicPins:
    input_sha256: str
    prompt_sha256: str
    packet_sha256: str
    packet_chars: int
    packet_bytes: int


def public_pins(raw):
    need = {"input_sha256", "prompt_sha256", "packet_sha256", "packet_chars", "packet_bytes"}
    require(type(raw) is bytes and len(raw)<=2048, "invalid public pin file")
    wire = _json(raw)
    require(type(wire) is dict and set(wire) == need, "unexpected public pin fields")
    require(all(type(wire[k]) is str and re.fullmatch("[0-9a-f]{64}", wire[k])
                for k in ("input_sha256","prompt_sha256","packet_sha256")), "bad input digest")
    require(type(wire["packet_chars"]) is int and type(wire["packet_bytes"]) is int
            and 0 < wire["packet_chars"] <= 1850
            and wire["packet_chars"] <= wire["packet_bytes"] <= 2000, "bad public packet limits")
    return PublicPins(**wire)


def frozen_open(input_bytes, pins):
    require(type(pins) is PublicPins and type(input_bytes) is bytes
            and _sha(input_bytes) == pins.input_sha256, "open retest does not match the precommitted fixture")
    doc = _json(input_bytes)
    require(type(doc) is dict and doc.keys() == {"schema","scope","case","prompt","packet","budget"}
            and doc["schema"] == _INPUT_SCHEMA and doc["scope"] == _SCOPE and doc["budget"] == _BUDGET,
            "unexpected open retest scope/contract")
    original_prompt = doc["prompt"]
    exact_packet = _compact(doc["packet"])
    encoded = exact_packet.encode("utf-8")
    require(type(original_prompt) is str and _sha(original_prompt.encode("utf-8")) == pins.prompt_sha256
            and 0 < len(_PREFACE + original_prompt) <= 1350
            and len(exact_packet) == pins.packet_chars and len(encoded) == pins.packet_bytes
            and _sha(encoded) == pins.packet_sha256, "open retest prompt or packet changed")
    return _PREFACE + original_prompt, exact_packet


class OpenRetestCapture(DecisionCapture):
    tool_name = _NAME
    toolset = _TOOLSET
    tool_schema = _SCHEMA
    reference = _REFERENCE
    capture_schema = "JARVIS-M02-OPEN-RETEST-NATIVE-CAPTURE/1"

    def __init__(self, transport, input_bytes, pins):
        require(type(pins) is PublicPins, "missing exact public pins")
        self.pins = pins
        self.input_sha256 = pins.input_sha256
        self.input_profile = lambda raw: frozen_open(raw, pins)
        super().__init__(transport, input_bytes)

    def freeze(self, agent_result=None):
        out=super().freeze(agent_result)
        out["precommitted_prompt_sha256"]=self.pins.prompt_sha256
        out["actual_user_message_sha256"]=_sha(self.prompt.encode("utf-8"))
        out["candidate_effects_allowed"]=False
        return out


def _consume(agent_class, registry, witness):
    require(type(witness) is OpenRetestCapture, "wrong corrected open witness")
    return _capture_structured(agent_class, registry, witness)


def capture_open_retest(process, identity, agent_class, registry, log_path, input_bytes, pins):
    """Only the separately admitted supervisor may supply the real process."""
    return _capture_admitted(process, identity, agent_class, registry, log_path, input_bytes,
                             lambda transport,raw:OpenRetestCapture(transport,raw,pins), _consume)
