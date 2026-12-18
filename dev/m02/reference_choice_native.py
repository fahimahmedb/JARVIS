"""Optional native profile for narrowly selecting one fictional reference.

Keep the proven supervisor, private transport, native tool registry, process
pin, request count and watchdog unchanged. A future admitted fresh fixture
can stage this module as open_retest_decision.py and the old exact profile
as open_retest_support.py. Nothing is launched or authorized here.
"""
from client_witness import require
from evidence_choice_profile import prepare
from open_retest_support import PublicPins, public_pins
from sable_decision import DecisionCapture, _capture_admitted, _capture_structured, _sha

_NAME="jarvis_reference_catalogue"
_TOOLSET="jarvis-reference-choice-synthetic"
_REFERENCE="reference-choice-fiction"
_SCHEMA={"name":_NAME,"description":"Return the exact fictional reference catalogue in memory.",
         "parameters":{"type":"object","properties":{"reference":{"type":"string","enum":[_REFERENCE]}},
                       "required":["reference"],"additionalProperties":False}}

def _projection(raw,sha):
    prepared=prepare(raw,expected_sha256=sha)
    packet=prepared["content"]
    instruction=(f"Appelle exactement une fois {_NAME} avec reference={_REFERENCE}. "+
                 prepared["instruction"])
    require(len(instruction) <= 1350 and len(packet) <= 1850, "selection profile exceeds the static envelope")
    return instruction, packet


def derive_public_pins(raw,expected_input_sha256):
    message, payload=_projection(raw,expected_input_sha256)
    body=payload.decode("utf-8")
    return {"input_sha256":expected_input_sha256,"prompt_sha256":_sha(message.encode("utf-8")),
            "packet_sha256":_sha(payload),"packet_chars":len(body),"packet_bytes":len(payload)}


def frozen_open(raw,pins):
    require(type(pins) is PublicPins, "missing reference choice public pins")
    message,payload=_projection(raw,pins.input_sha256)
    body=payload.decode("utf-8")
    # Pin the entire effective user message, not just its unprefixed tail.
    require(_sha(message.encode("utf-8"))==pins.prompt_sha256 and _sha(payload)==pins.packet_sha256
            and len(body)==pins.packet_chars and len(payload)==pins.packet_bytes,
            "reference choice packet or message changed")
    return message,body


class ReferenceChoiceCapture(DecisionCapture):
    tool_name=_NAME
    toolset=_TOOLSET
    tool_schema=_SCHEMA
    reference=_REFERENCE
    capture_schema="JARVIS-M02-REFERENCE-CHOICE-NATIVE-CAPTURE/1"

    def __init__(self,transport,raw,pins):
        require(type(pins) is PublicPins,"expected public choice pins")
        self.pins=pins
        self.input_profile=lambda data:frozen_open(data,pins)
        self.input_sha256=pins.input_sha256
        super().__init__(transport,raw)

    def freeze(self,agent_result=None):
        state=super().freeze(agent_result)
        state["actual_user_message_sha256"]=_sha(self.prompt.encode("utf-8"))
        state["candidate_effects_allowed"]=False
        return state


def _consume(agent_class,registry,witness):
    require(type(witness) is ReferenceChoiceCapture, "wrong in-memory reference witness")
    return _capture_structured(agent_class,registry,witness)


def capture_open_retest(process,identity,agent_class,registry,log_path,input_bytes,pins):
    return _capture_admitted(process,identity,agent_class,registry,log_path,input_bytes,
                             lambda transport,raw:ReferenceChoiceCapture(transport,raw,pins),_consume)
