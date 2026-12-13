#!/usr/bin/env python3
"""L10 DEV: connect existing M04 GitMemory to existing Hermes quote guard.

Trusted controller supplies current project grant and repository identity.
Synthetic, quiescent local Git only. No acquisition, new memory, model, or
authority to infer factual truth from a quote. Not an active skill.
"""
from urllib.parse import quote as urlquote
from jarvis.core import Refusal
from jarvis.memory import GitMemory, DocumentGrant
from tools.recovered_skill_guards import SourceEvidence, verify_bound_quote


def inspect_receipt(memory: GitMemory, grant: DocumentGrant, path: str, quote: str):
    """Return one exact contextual quotation from the granted current receipt.

    Reject ambiguity rather than infer a verdict. The caller must enforce
    current admission/revocation at use; HEAD checks alone are not authorization.
    """
    if not isinstance(quote, str) or not quote or "\n" in quote or "\r" in quote:
        raise Refusal("ONE_LINE_QUOTE_REQUIRED")
    doc = memory.read_document(grant, path)
    raw = "".join(seg.text for seg in doc.segments).encode("utf-8")
    # Synthetic URI identifies the exact object; never fetched.
    uri = "https://fixture.invalid/" + urlquote(doc.project, safe="") + "/blob/" + doc.commit + "/" + urlquote(doc.path, safe="/")
    evidence = SourceEvidence(uri, doc.sha256, raw)
    bound = verify_bound_quote(1, quote, {1: evidence}, {1: uri})
    text = raw.decode("utf-8")
    if text.count(quote) != 1:
        raise Refusal("QUOTE_NOT_EXACT_OR_AMBIGUOUS")
    lines = text.splitlines()
    matches = [(i, line) for i, line in enumerate(lines, 1) if quote in line]
    if len(matches) != 1 or len(matches[0][1].encode("utf-8")) > 4096:
        raise Refusal("QUOTE_CONTEXT_NOT_BOUNDED")
    number, context = matches[0]
    memory.assert_current(doc)
    return {
        **bound, "project": doc.project, "commit": doc.commit, "path": doc.path,
        "blob": doc.blob, "line": number, "context": context,
        "claim_status": "UNKNOWN", "authority_granted": False,
    }
