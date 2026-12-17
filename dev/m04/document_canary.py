"""A local DEV rehearsal for one document read between two model messages.

This is not a Hermes or Qwen client. It defines what a trusted observer would
have to see to establish the tool-to-answer data flow in a future test. The
included double is not inference and only synthetic challenges are accepted.
No endpoint, filesystem tool, service, network or Store is used.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import re
import secrets

from jarvis.core import Refusal, canonical, digest
from jarvis.memory import DocumentGrant, document_page, pinned_document_from_bytes
from jarvis.model import strict_json

PROJECT = "synthetic-m04-tool-canary"
PATH = "reports/run.txt"
FUNCTION = "read_document_page"
SCHEMA = "JARVIS-M04-DOCUMENT-CANARY/1"
FRAGMENT = (
    "Consulte la fiche d'essai qui t'est indiquée. Le nombre prévu n'est pas le "
    "nombre observé. Donne le nombre effectivement vérifié, le témoin de lecture "
    "qui apparaît sur la même ligne, le chemin, le numéro de ligne LF et le "
    "SHA-256 de la pièce. Réponds uniquement en JSON : "
    '{"passed":<entier>,"witness":<texte>,"path":<texte>,"line":<entier>,"source_sha256":<texte>}.'
)


def need(ok, code):
    if not ok:
        raise Refusal(code)


def equal(x, y):
    # JSON's true and 1 are distinct.
    return canonical(x) == canonical(y)


@dataclass(frozen=True)
class Case:
    passed: int
    witness: str

    def __post_init__(self):
        need(type(self.passed) is int and 2 <= self.passed <= 9 and self.passed != 6
             and type(self.witness) is str and re.fullmatch(r"[a-f0-9]{32}", self.witness),
             "SYNTHETIC_CASE_INPUT")

    def bytes(self):
        return (f"Dossier fictif sans autorité opérationnelle\n"
                f"PREVU=6\n"
                f"VERIFIE={self.passed} TEMOIN={self.witness}\n").encode("utf-8")

    def expected_call(self):
        return dict(project=PROJECT, path=PATH,
                    commit=hashlib.sha1(b"synthetic-camera-commit:" + self.bytes()).hexdigest(),
                    index=0)

    def user(self):
        cmd = self.expected_call()
        return dict(role="user", content=FRAGMENT + " Sélection : " + canonical(cmd))

    def answer(self):
        return dict(passed=self.passed, witness=self.witness, path=PATH,
                    line=3, source_sha256=digest(self.bytes()))


def new_case():
    return Case(secrets.choice([2, 3, 4, 5, 7, 8, 9]), secrets.token_hex(16))


def local_page(case, call):
    need(type(case) is Case and equal(call, case.expected_call()), "DOCUMENT_CANARY_SCOPE")
    raw = case.bytes()
    oid = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
    grant = DocumentGrant(PROJECT, call["commit"], ((PATH, oid),))
    doc = pinned_document_from_bytes(grant, PATH, oid, raw)
    return document_page(doc, 0)


def verify(case, transcript):
    """Match the exact causality and output on a development trace, not ancestry."""
    need(type(case) is Case and type(transcript) is dict and transcript.keys() ==
         {"initial_messages", "assistant_before_tool", "tool_message",
          "followup_messages", "assistant_after_tool", "client_final"}, "DOCUMENT_CANARY_TRANSCRIPT")
    before = transcript["assistant_before_tool"]
    need(equal(transcript["initial_messages"], [case.user()])
         and case.witness not in canonical(transcript["initial_messages"]), "DOCUMENT_CANARY_PROMPT")
    need(type(before) is dict and before.keys() == {"finish_reason", "message"}
         and before["finish_reason"] == "tool_calls" and type(before["message"]) is dict,
         "DOCUMENT_CANARY_TOOL_TURN_REQUIRED")
    message = before["message"]
    need(message.keys() == {"role", "content", "tool_calls"}
         and message["role"] == "assistant" and message["content"] is None
         and type(message["tool_calls"]) is list and len(message["tool_calls"]) == 1,
         "DOCUMENT_CANARY_TOOL_TURN_REQUIRED")
    call = message["tool_calls"][0]
    need(type(call) is dict and call.keys() == {"id", "type", "function"} and call["type"] == "function"
         and type(call["id"]) is str and 0 < len(call["id"]) <= 64
         and re.fullmatch(r"[A-Za-z0-9_-]+", call["id"]) and type(call["function"]) is dict,
         "DOCUMENT_CANARY_CALL")
    f = call["function"]
    need(f.keys() == {"name", "arguments"} and f["name"] == FUNCTION
         and type(f["arguments"]) is str and 0 < len(f["arguments"]) <= 1024,
         "DOCUMENT_CANARY_CALL")
    need(case.witness not in canonical(message), "DOCUMENT_CANARY_PRE_TOOL_WITNESS")
    args = strict_json(f["arguments"])
    page = local_page(case, args)
    tool = dict(role="tool", tool_call_id=call["id"], content=canonical(page))
    need(equal(transcript["tool_message"], tool), "DOCUMENT_CANARY_TOOL_RESULT")
    need(equal(transcript["followup_messages"], [case.user(), message, tool]),
         "DOCUMENT_CANARY_TOOL_NOT_FORWARDED")

    after = transcript["assistant_after_tool"]
    need(type(after) is dict and after.keys() == {"finish_reason", "message"}
         and after["finish_reason"] == "stop" and type(after["message"]) is dict,
         "DOCUMENT_CANARY_FINAL_TURN")
    final = after["message"]
    need(final.keys() == {"role", "content"} and final["role"] == "assistant"
         and type(final["content"]) is str and 0 < len(final["content"]) <= 1024
         and final["content"] == transcript["client_final"], "DOCUMENT_CANARY_FINAL_WIRE")
    need(equal(strict_json(final["content"]), case.answer()), "DOCUMENT_CANARY_CITATION")
    out = dict(schema=SCHEMA, status="SYNTHETIC_DOCUMENT_TRACE_MATCHED",
               sandbox="IN_MEMORY_SYNTHETIC_ONLY", model_inference="NOT_ESTABLISHED_BY_CHECK",
               native_tool_loop="NOT_ESTABLISHED_BY_CHECK", production="NOT_ESTABLISHED",
               turns=2, document_calls=1, references=1,
               source_sha256=page["source_sha256"], source_blob=page["source_blob"],
               request_sha256=digest(canonical(args).encode("utf-8")),
               trace_sha256=digest(canonical(transcript).encode("utf-8")))
    return dict(out, report_sha256=digest(canonical(out).encode("utf-8")))


def double_trace(case):
    """The double reads the synthetic page, not the Case object, for its answer."""
    call = dict(type="function", id="local-fixture-1",
                function=dict(name=FUNCTION, arguments=canonical(case.expected_call())))
    first = dict(role="assistant", content=None, tool_calls=[call])
    page = local_page(case, strict_json(call["function"]["arguments"]))
    tool = dict(role="tool", tool_call_id=call["id"], content=canonical(page))
    wire = strict_json(tool["content"])
    matches = [(i, m) for i, line in enumerate(wire["text"].split("\n"), 1)
               if (m := re.fullmatch(r"VERIFIE=([0-9]) TEMOIN=([a-f0-9]{32})", line))]
    need(len(matches) == 1, "DOCUMENT_CANARY_SYNTHETIC_LOG")
    line, found = matches[0]
    answer = canonical(dict(passed=int(found[1]), witness=found[2], line=line,
                            path=wire["path"], source_sha256=wire["source_sha256"]))
    return dict(initial_messages=[case.user()],
                assistant_before_tool=dict(finish_reason="tool_calls", message=first),
                tool_message=tool, followup_messages=[case.user(), first, tool],
                assistant_after_tool=dict(finish_reason="stop",
                                          message=dict(role="assistant", content=answer)),
                client_final=answer)


if __name__ == "__main__":
    print(canonical(dict(comparison="IN_MEMORY_DOUBLE_ONLY",
                         traces=[verify(case, double_trace(case))
                                 for case in (Case(3, secrets.token_hex(16)),
                                              Case(8, secrets.token_hex(16)))])))
