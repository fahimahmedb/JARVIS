"""Evaluator only. Distinguish a pinned package, content, rendering and actual reuse."""
from dataclasses import dataclass
from hashlib import sha256
import json
import unicodedata

from astra2.protocol import first_body
from astra2.strategy import require, label


def pin(data):
    return sha256(data).hexdigest()


def encode(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":")).encode()


def parse(raw):
    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs))
        return obj
    require(type(raw) is bytes and 0 < len(raw) <= 2**20)
    value = json.loads(raw.decode("utf8"), object_pairs_hook=unique)
    require(type(value) is dict and len(encode(value)) <= 2**20)
    return value


def normalized(text):
    return unicodedata.normalize("NFC", text.replace("\r\n","\n").replace("\r","\n"))


def absent(tree, payload):
    """Bounded leakage test, including keys and up to two layers of quoted JSON."""
    plain = normalized(payload.strip())
    require(plain)
    needles = {plain}
    for _ in range(2):
        needles |= {json.dumps(t, ensure_ascii=a)[1:-1] for t in needles for a in (True,False)}
    stack = [tree]
    while stack:
        item = stack.pop()
        if type(item) is str:
            clean = normalized(item)
            require(not any(s in clean for s in needles), "payload outside treatment")
        elif type(item) is dict:
            stack.extend(item.keys())
            stack.extend(item.values())
        elif type(item) is list:
            stack.extend(item)


def result(status, budget="UNKNOWN"):
    return dict(status=status, budget=budget, used="UNKNOWN", learned="UNKNOWN",
                promotion=False, execution_authorized=False)


def profile(raw, m01, expected_wire, budget, prompt, model, tools, pristine, payload):
    require(first_body(raw, expected_wire, pristine=pristine, expected_tools=tools,
                       dispatched=0) == "FIRST_BODY_ONLY")
    body = parse(raw)
    # Use the existing M01 alias and profile checks. Never infer tokens from bytes.
    m01._chat_body(body, prompt=prompt, expected_model=model, output_budget=budget,
                   tool_value=payload)
    return body


def preamble(frames, *, r08, m01, package, section_pin, payload, payload_pin,
             output_budget, prompt, model, expected_body, tools, prefix, suffix, section):
    """B/F29/B only. Caller supplies independently measured and expected identities."""
    try:
        require(type(payload) is bytes and 0 < len(payload) <= 65536 and pin(payload) == payload_pin)
        text = payload.decode().strip()
        require(text and len(section) <= 2**20 and section.count(text) == 1)
        # Exclude duplicate payloads in the wrapper itself.
        absent(section.replace(text, "", 1), text)
        bind, evaluate = r08
        check = bind(frames, package_sha256=package, section_sha256=section_pin,
                     evaluate=evaluate, residual_payload=text, expected_body=expected_body,
                     tools=tools, prefix=prefix, suffix=suffix, section=section)
        if check["status"] != "EXPOSURE_ONLY":
            return result(check["status"])
        for i, (_, _, _, pristine, raw) in enumerate(frames):
            body = parse(raw)
            body["messages"][0]["content"] = prefix + suffix
            absent(body, text)
            # M01 checks a normalized copy with the treatment removed. The wire
            # identity was checked above by the unmodified R08 binder.
            m01._chat_body(body, prompt=prompt, expected_model=model,
                           output_budget=output_budget, tool_value=text)
        return result("EXPOSURE_ONLY")
    except (ValueError, KeyError, TypeError, RecursionError, AttributeError, IndexError, OverflowError):
        return result("INCOMPARABLE")


@dataclass(frozen=True)
class Witness:
    session: str
    call: str
    skill: str
    package: str
    payload: str
    initial: str
    assistant: str
    receipt: str
    continuation: str


def retained(expected, observed, *, m01, first, assistant, tool, next_body,
             model, prompt, tools, initial_budget, final_budget, current, pristine,
             replaced, dispatched, counts, slot, guard):
    """A single later skill_view turn. This is not a B/F29 comparison.
    counts contains stored M01 canonical-body hashes and measured counts, in order.
    current checks the authoritative session/grant and receipt before and after.
    """
    try:
        require(type(expected) is Witness and type(observed) is Witness and observed == expected)
        require(all(label(x) for x in vars(expected).values()))
        require(all(len(x)==64 and not set(x)-set("0123456789abcdef")
                    for x in (expected.package, expected.payload)))
        require(current(expected) is True and replaced is False and pristine is True)
        require(type(dispatched) is int and dispatched==1)
        require(tuple(map(pin, (first, assistant, tool, next_body))) == (
            expected.initial, expected.assistant, expected.receipt, expected.continuation))
        receipt = parse(tool)
        text = receipt["content"]
        require(receipt.get("success") is True and receipt.get("name") == expected.skill
                and receipt.get("setup_needed") is False and receipt.get("dedup", False) is False
                and receipt.get("content_returned", True) is True and type(text) is str
                and 0 < len(text.encode()) <= 65536 and pin(text.encode()) == expected.payload)
        initial = profile(first, m01, expected.initial, initial_budget, prompt,
                          model, tools, pristine, text.strip())
        follow = parse(next_body)
        reply = parse(assistant)
        require(encode(follow["messages"][-2])==encode(reply))
        call, = reply["tool_calls"]
        require(call["id"] == expected.call and set(call)=={"id","function","type"})
        fn = call["function"]
        require(set(fn)=={"name","arguments"} and fn["name"]=="skill_view")
        require(parse(fn["arguments"].encode())=={"name": expected.skill})
        require(follow["messages"][-1]["content"] == tool.decode())
        # Check *all* other material, including receipt metadata and arguments.
        hidden = parse(next_body)
        del hidden["messages"][-1]["content"]
        absent([initial, hidden, {k:v for k,v in receipt.items() if k != "content"}], text)
        require(type(counts) is tuple and len(counts)==2)
        counter = iter(counts)
        def recorded(path, body):
            require(path == m01.COUNT_PATH)
            wanted, tokens = next(counter)
            require(pin(encode(body))==wanted)
            return {"object":"response.input_tokens","input_tokens":tokens}
        report = m01.check_tool_turn_budget(
            recorded, initial, follow, prompt=prompt, expected_model=model, tool_name="skill_view",
            tool_value=tool.decode(), slot=slot, initial_output_budget=initial_budget,
            final_output_budget=final_budget, guard=guard)
        require(current(expected) is True)
        return result("RETAINED_ONLY", report["status"])
    except (ValueError, TypeError, KeyError, RecursionError, AttributeError, IndexError,
            OverflowError, RuntimeError, StopIteration, OSError):
        return result("UNCONFIRMED")
