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


def quote_context(text, quote, refusal=ValueError):
    if (type(text) is not str or type(quote) is not str or not quote
            or "\n" in quote or "\r" in quote or len(quote.splitlines()) != 1
            or quote != quote.splitlines()[0]):
        raise refusal("ONE_LINE_QUOTE_REQUIRED")
    start = text.find(quote)
    if start < 0 or text.find(quote, start + 1) != -1:
        raise refusal("QUOTE_NOT_EXACT_OR_AMBIGUOUS")
    lo = text.rfind("\n", 0, start) + 1
    end = text.find("\n", start)
    hi = len(text) if end < 0 else end - int(end > 0 and text[end - 1] == "\r")
    if hi - lo > 4096:
        raise refusal("QUOTE_CONTEXT_NOT_BOUNDED")
    context = text[lo:hi]
    if len(context.encode("utf-8")) > 4096:
        raise refusal("QUOTE_CONTEXT_NOT_BOUNDED")
    return text.count("\n", 0, start) + 1, context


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
    number, context = quote_context(text, quote, Refusal)
    memory.assert_current(doc)
    return {
        **bound, "project": doc.project, "commit": doc.commit, "path": doc.path,
        "blob": doc.blob, "line": number, "context": context,
        "claim_status": "UNKNOWN", "authority_granted": False,
    }
