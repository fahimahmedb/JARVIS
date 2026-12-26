"""Grounded multi-tool project brief from admitted mission evidence objects (DEV).

Combine several authorized tool sources (F03/F09/F10/F11/F12/F15) into one
deterministic project brief: every claim keeps its citation and receipt SHA,
coverage stays partial and explicit, and each gap carries a question and an
action proposal. Revoked, contradictory or unknown/unsupported claims are
refused and retained as explicit gaps instead of being smoothed away.

No model generation and no tool call: the caller supplies structured evidence
objects in memory and nothing else is read or invoked. On purpose this is not
B79 (artifact metadata) nor B81 (extraction): the module never opens an
artifact, never computes artifact digests and never extracts text; it only pins
the quote each source itself declares.

Scope: isolated DEV candidate component (candidate_next/m04), consumer R07/M02,
independent check M06. No production, native qualification or external effect.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys

REQUEST = "JARVIS-M04-GROUNDED-MULTITOOL-BRIEF/1"
OUTPUT = "JARVIS-M04-GROUNDED-BRIEF/1"
TOOLS = {"F03", "F09", "F10", "F11", "F12", "F15"}
BASIS = {"EXPLICIT", "INFERRED", "UNKNOWN"}
STATUS = {"ADMITTED", "REVOKED"}
COVERED = "COVERED_EXPLICIT"
PARTIAL = "PARTIAL"
ABSENT = "ABSENT"
MAX_SOURCES = 12
MAX_CLAIMS = 32
MAX_TOPICS = 16
MAX_ENVELOPE = 262144
TOKEN = re.compile(r"[a-z][a-z0-9_]{0,31}")
MISSION = re.compile(r"[a-z][a-z0-9-]{0,31}")
SOURCE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,31}")
HEX64 = re.compile(r"[0-9a-f]{64}")

# Fixed templates only: no generated wording, no invented probability or delay.
GAP_ACTIONS = {
    "CONTRADICTORY": "RECONCILE_CONTRADICTORY_SOURCES_BEFORE_ANY_DECISION",
    "REVOKED": "OBTAIN_A_NON_REVOKED_CITED_SOURCE",
    "UNKNOWN_BASIS": "OBTAIN_AN_EXPLICIT_CITED_CLAIM",
    "UNSUPPORTED": "OBTAIN_AN_EXPLICIT_CITED_CLAIM",
    "ONLY_INFERRED": "CONFIRM_WITH_AN_ADDITIONAL_EXPLICIT_SOURCE",
    "BELOW_EXPLICIT_THRESHOLD": "CONFIRM_WITH_AN_ADDITIONAL_EXPLICIT_SOURCE",
    "NO_EVIDENCE": "ASK_THE_DECLARED_QUESTION_TO_THE_REQUEST_OWNER",
}
GAP_PRIORITY = ("CONTRADICTORY", "REVOKED", "UNKNOWN_BASIS", "UNSUPPORTED",
                "ONLY_INFERRED", "BELOW_EXPLICIT_THRESHOLD", "NO_EVIDENCE")
OPTIONS = ["ASK_TARGETED_QUESTION", "REDUCE_SCOPE", "ABANDON_POINT"]
LIMITS = [
    "NO_MODEL_GENERATION: statements and questions come verbatim from the admitted objects or from fixed templates.",
    "NO_TOOL_CALL: the supplied evidence objects are the only input; nothing else was read, crawled or invoked.",
    "CITATIONS_ARE_DECLARED_COORDINATES: quote_sha256 pins the declared quote; no artifact metadata is computed and no text is extracted here.",
    "GAPS_STAY_EXPLICIT: absence of a mention is not evidence, and refused or contradictory claims are never silently dropped.",
]


class Refusal(Exception):
    """Fail closed: no brief is emitted for malformed or unadmitted input."""


def need(truth, code="BRIEF_INPUT"):
    if not truth:
        raise Refusal(code)
    return True


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def text(value, low, high):
    return (type(value) is str and low <= len(value) <= high and value == value.strip()
            and all(ord(c) >= 32 for c in value) and "<" not in value and ">" not in value)


def token(value):
    return type(value) is str and TOKEN.fullmatch(value) is not None


def typed_value(value):
    # Bool and int are distinct fact types: True must never equal 1 silently.
    if type(value) is bool:
        return ("bool", value)
    if type(value) is int:
        need(-(2 ** 31) <= value < 2 ** 31)
        return ("int", value)
    need(text(value, 1, 200))
    return ("str", value)


def parse_request(request):
    need(type(request) is dict and request.keys() == {"schema", "mission", "topics", "threshold"})
    need(request["schema"] == REQUEST)
    need(type(request["mission"]) is str and MISSION.fullmatch(request["mission"]))
    rows = request["topics"]
    need(type(rows) is list and 1 <= len(rows) <= MAX_TOPICS)
    topics, seen = [], set()
    for row in rows:
        need(type(row) is dict and row.keys() == {"topic", "question", "decision_critical"})
        need(token(row["topic"]) and row["topic"] not in seen)
        seen.add(row["topic"])
        need(text(row["question"], 1, 240))
        need(type(row["decision_critical"]) is bool)
        topics.append((row["topic"], row["question"], row["decision_critical"]))
    threshold = request["threshold"]
    need(type(threshold) is dict
         and threshold.keys() == {"min_explicit_sources_per_topic", "all_topics_required"})
    need(type(threshold["min_explicit_sources_per_topic"]) is int
         and 1 <= threshold["min_explicit_sources_per_topic"] <= 3)
    need(type(threshold["all_topics_required"]) is bool)
    return topics, threshold


def parse_evidence(evidence):
    need(type(evidence) is list and len(evidence) <= MAX_SOURCES)
    sources, names, receipts = [], set(), set()
    for obj in evidence:
        need(type(obj) is dict
             and obj.keys() == {"source", "tool", "receipt_sha256", "status", "claims"})
        name = obj["source"]
        need(type(name) is str and SOURCE_ID.fullmatch(name), "SOURCE_NOT_DISTINCT")
        need(name not in names, "SOURCE_NOT_DISTINCT")
        names.add(name)
        need(obj["tool"] in TOOLS, "TOOL_NOT_ADMITTED")
        receipt = obj["receipt_sha256"]
        need(type(receipt) is str and HEX64.fullmatch(receipt), "SOURCE_NOT_DISTINCT")
        need(receipt not in receipts, "SOURCE_NOT_DISTINCT")
        receipts.add(receipt)
        need(obj["status"] in STATUS)
        rows = obj["claims"]
        need(type(rows) is list and len(rows) <= MAX_CLAIMS)
        claims = []
        for row in rows:
            need(type(row) is dict
                 and row.keys() == {"topic", "statement", "basis", "value", "status", "citation"})
            need(token(row["topic"]))
            need(text(row["statement"], 1, 300))
            need(row["basis"] in BASIS and row["status"] in STATUS)
            typed_value(row["value"])
            citation = row["citation"]
            if citation is not None:
                need(type(citation) is dict and citation.keys() == {"path", "line", "quote"})
                need(text(citation["path"], 1, 160))
                need(type(citation["line"]) is int and 1 <= citation["line"] <= 10 ** 6)
                need(text(citation["quote"], 1, 400))
            claims.append(row)
        sources.append({"source": name, "tool": obj["tool"], "receipt_sha256": receipt,
                        "status": obj["status"], "claims": claims})
    return sources


def first_pass(source, claim, requested):
    """Claim-level refusals: revoked, unsupported or unknown claims never assert."""
    if claim["topic"] not in requested:
        return "OUT_OF_SCOPE_TOPIC"
    if source["status"] == "REVOKED":
        return "REVOKED_SOURCE"
    if claim["status"] == "REVOKED":
        return "REVOKED_CLAIM"
    citation = claim["citation"]
    if citation is None:
        return "UNSUPPORTED_NO_CITATION"
    path = citation["path"]
    if path.startswith("/") or "\\" in path or ".." in path.split("/"):
        return "CITATION_REFUSED"
    if claim["basis"] == "UNKNOWN":
        return "UNKNOWN_BASIS"
    return None


def gap_reason(reason):
    return {"REVOKED_SOURCE": "REVOKED", "REVOKED_CLAIM": "REVOKED",
            "UNSUPPORTED_NO_CITATION": "UNSUPPORTED", "CITATION_REFUSED": "UNSUPPORTED",
            "UNKNOWN_BASIS": "UNKNOWN_BASIS", "CONTRADICTORY_VALUE": "CONTRADICTORY"}.get(reason)


def select_action(reasons):
    for step in GAP_PRIORITY:
        if step in reasons:
            return GAP_ACTIONS[step]
    return GAP_ACTIONS["NO_EVIDENCE"]


def compile_brief(request, evidence):
    """Combine admitted evidence objects into one cited, gap-explicit brief."""
    topics, threshold = parse_request(request)
    sources = parse_evidence(evidence)
    requested = [name for name, _, _ in topics]
    order = {name: index for index, name in enumerate(requested)}
    refusals = []
    survivors = {name: [] for name in requested}
    mentioned = {name: 0 for name in requested}
    accepted, gap_reasons = [], {name: set() for name in requested}
    for source in sources:
        for claim in source["claims"]:
            if claim["topic"] in mentioned:
                mentioned[claim["topic"]] += 1
            reason = first_pass(source, claim, requested)
            if reason is None:
                survivors[claim["topic"]].append((source, claim))
            else:
                refusals.append({"source": source["source"], "tool": source["tool"],
                                 "topic": claim["topic"], "reason": reason})
                mapped = gap_reason(reason)
                if mapped is not None:
                    gap_reasons[claim["topic"]].add(mapped)
    seen_mentions = set()
    for name in requested:
        rows = survivors[name]
        values = {typed_value(claim["value"]) for _, claim in rows}
        if len(values) > 1:
            for source, claim in rows:
                refusals.append({"source": source["source"], "tool": source["tool"],
                                 "topic": name, "reason": "CONTRADICTORY_VALUE"})
                gap_reasons[name].add("CONTRADICTORY")
            continue
        for source, claim in rows:
            citation = claim["citation"]
            key = (name, source["receipt_sha256"], citation["path"], citation["line"])
            if key in seen_mentions:
                refusals.append({"source": source["source"], "tool": source["tool"],
                                 "topic": name, "reason": "DUPLICATE_MENTION"})
                continue
            seen_mentions.add(key)
            accepted.append((order[name], source, claim))
            if claim["basis"] == "INFERRED":
                gap_reasons[name].add("ONLY_INFERRED")
    accepted.sort(key=lambda entry: (entry[0],))
    claims = []
    for _, source, claim in accepted:
        citation = claim["citation"]
        claims.append({"topic": claim["topic"], "statement": claim["statement"],
                       "basis": claim["basis"], "value": claim["value"],
                       "citation": {"source": source["source"], "tool": source["tool"],
                                    "receipt_sha256": source["receipt_sha256"],
                                    "path": citation["path"], "line": citation["line"],
                                    "quote_sha256": digest(citation["quote"].encode("utf-8"))}})
    coverage, gaps = [], []
    for name, question, critical in topics:
        rows = [entry for entry in accepted if entry[2]["topic"] == name]
        explicit = {entry[1]["receipt_sha256"] for entry in rows if entry[2]["basis"] == "EXPLICIT"}
        inferred = sum(1 for entry in rows if entry[2]["basis"] == "INFERRED")
        minimum = threshold["min_explicit_sources_per_topic"]
        if len(explicit) >= minimum:
            state = COVERED
        elif rows:
            state = PARTIAL
            gap_reasons[name].add("BELOW_EXPLICIT_THRESHOLD" if explicit else "ONLY_INFERRED")
        else:
            state = ABSENT
            if not gap_reasons[name] and mentioned[name] == 0:
                gap_reasons[name].add("NO_EVIDENCE")
        coverage.append({"topic": name, "state": state,
                         "explicit_sources": len(explicit), "inferred_claims": inferred,
                         "accepted_claims": len(rows)})
        if state != COVERED:
            reasons = sorted(gap_reasons[name])
            gaps.append({"topic": name, "question": question, "decision_critical": critical,
                         "priority": "HIGH" if critical else "NORMAL", "reasons": reasons,
                         "action": select_action(reasons), "options": list(OPTIONS)})
    gaps.sort(key=lambda gap: (0 if gap["decision_critical"] else 1, gap["topic"]))
    minimum = threshold["min_explicit_sources_per_topic"]
    critical_ok = all(row["state"] == COVERED for row, spec in zip(coverage, topics) if spec[2])
    all_ok = all(row["state"] == COVERED for row in coverage)
    met = critical_ok and (all_ok if threshold["all_topics_required"] else True)
    return {
        "schema": OUTPUT,
        "mission": request["mission"],
        "sources": [{"source": source["source"], "tool": source["tool"],
                     "receipt_sha256": source["receipt_sha256"], "status": source["status"],
                     "claims_used": sum(1 for _, s, _ in accepted if s is source)}
                    for source in sources],
        "claims": claims,
        "coverage": coverage,
        "gaps": gaps,
        "refusals": refusals,
        "sufficiency": {"threshold": {"min_explicit_sources_per_topic": minimum,
                                     "all_topics_required": threshold["all_topics_required"]},
                        "critical_topics_covered": critical_ok,
                        "met": met,
                        "decision": "BRIEF_USABLE" if met else "QUESTIONS_REQUIRED_BEFORE_DECISION"},
        "limits": list(LIMITS),
    }


def main(argv=None, *, source=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.parse_args(argv)
    try:
        raw = (sys.stdin.buffer if source is None else source).read(MAX_ENVELOPE + 1)
        need(type(raw) is bytes and 0 < len(raw) <= MAX_ENVELOPE)
        envelope = json.loads(raw.decode("utf-8"))
        need(type(envelope) is dict and envelope.keys() == {"request", "evidence"})
        brief = compile_brief(envelope["request"], envelope["evidence"])
    except (Refusal, ValueError, UnicodeError, TypeError, KeyError, RecursionError, OSError):
        print("Brief refused: no result emitted.", file=sys.stderr)
        return 2
    print(canonical(brief))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
