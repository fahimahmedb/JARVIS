#!/usr/bin/env python3
"""L10 candidate: left/right lexical context of one exact one-line quote.

Geometry mirrors the versioned ``tools.m06_l10_receipt_dev.quote_context``
for the fields it already exposes (line number and full line context): same
one-line validation, same single exact occurrence rule, same line bounds and
same 4096 char / 4096 byte limits. This candidate adds the verified position
of the occurrence and two *distinct* lexical contexts, the left one strictly
before the occurrence and the right one strictly after it, both carved out of
the very same line.

Refusals, never inference:
  ONE_LINE_QUOTE_REQUIRED      quote/text not a single non-empty line
  QUOTE_NOT_EXACT_OR_AMBIGUOUS literal occurrence absent, several literal
                                occurrences, or identity only after
                                destructive normalisation
  QUOTE_CONTEXT_NOT_BOUNDED    enclosing line exceeds the versioned bounds

The search is always a literal ``str.find`` on the untouched text. No
normalisation, folding, decoding change, network call, external proof or
authority to infer factual truth from a quote. Local DEV candidate only.
"""
from __future__ import annotations

import unicodedata

__all__ = [
    "MAX_CONTEXT",
    "quote_neighbours",
    "normalization_only_match",
]

MAX_CONTEXT = 4096


def quote_neighbours(text, quote, refusal=ValueError):
    """Locate a unique one-line quote and return its verified neighbours.

    Returns a dict with the verified ``offset`` (0-based index in *text*),
    ``line`` and ``column`` (1-based), ``length``, the whole enclosing
    ``line_context``, and the two distinct contexts ``left`` (strictly before
    the occurrence, inside the same line) and ``right`` (strictly after it),
    plus their lexical token lists.

    Raises ``refusal`` with the versioned reasons; ambiguity and absence are
    refused instead of resolved, and a quote that would only match after a
    destructive normalisation is refused too.
    """
    if (type(text) is not str or type(quote) is not str or not quote
            or "\n" in quote or "\r" in quote or len(quote.splitlines()) != 1
            or quote != quote.splitlines()[0]):
        raise refusal("ONE_LINE_QUOTE_REQUIRED")
    start = text.find(quote)
    if start < 0 or text.find(quote, start + 1) != -1:
        # Absent, several literal occurrences, or identity only after
        # destructive normalisation: all refused, never normalised into a hit.
        raise refusal("QUOTE_NOT_EXACT_OR_AMBIGUOUS")
    end = start + len(quote)
    lo = text.rfind("\n", 0, start) + 1
    line_end = text.find("\n", start)
    hi = len(text) if line_end < 0 else line_end - int(
        line_end > 0 and text[line_end - 1] == "\r")
    if hi - lo > MAX_CONTEXT:
        raise refusal("QUOTE_CONTEXT_NOT_BOUNDED")
    line_context = text[lo:hi]
    if len(line_context.encode("utf-8")) > MAX_CONTEXT:
        raise refusal("QUOTE_CONTEXT_NOT_BOUNDED")
    left = text[lo:start]
    right = text[end:hi]
    # Position verified against the untouched bytes, not assumed.
    if not (lo <= start < end <= hi) or text[start:end] != quote:
        raise refusal("QUOTE_NOT_EXACT_OR_AMBIGUOUS")
    if left + quote + right != line_context:
        raise refusal("QUOTE_NOT_EXACT_OR_AMBIGUOUS")
    return {
        "quote": quote,
        "offset": start,
        "end": end,
        "length": len(quote),
        "line": text.count("\n", 0, start) + 1,
        "column": start - lo + 1,
        "byte_column": len(left.encode("utf-8")) + 1,
        "line_context": line_context,
        "left": left,
        "right": right,
        "left_tokens": left.split(),
        "right_tokens": right.split(),
        "line_bounds": (lo, hi),
    }


def _destructive(value: str) -> str:
    """Destructive normalisation: NFKC, newline and whitespace folding, case.

    Diagnostic only. ``quote_neighbours`` never uses it, so a quote that
    matches here but not literally is refused rather than accepted.
    """
    folded = unicodedata.normalize("NFKC", value)
    folded = folded.replace("\r\n", "\n").replace("\r", "\n")
    folded = " ".join(folded.split())
    return folded.casefold()


def normalization_only_match(text, quote) -> bool:
    """True when a destructive normalisation would create a hit we refuse.

    Exists so a test can prove the refusal is meaningful: the fixture really
    would match after normalisation, yet the literal search still refuses it.
    """
    if type(text) is not str or type(quote) is not str or not quote:
        return False
    if text.find(quote) != -1:
        return False
    return _destructive(quote) in _destructive(text)


if __name__ == "__main__":  # local self-check, no network, no file access
    demo_text = "receipt line alpha\nTARGET token omega\ntrailing line\n"
    payload = quote_neighbours(demo_text, "TARGET", AssertionError)
    assert payload["line"] == 2 and payload["left"] == ""
    assert payload["right"] == " token omega"
    try:
        quote_neighbours(demo_text, "TARG_ET", AssertionError)
    except AssertionError:
        pass
    else:
        raise SystemExit("absent quote must be refused")
    print("candidate ok", payload["line"], payload["column"])
