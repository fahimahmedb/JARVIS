"""All inputs invented for this study. Not a qualification corpus."""
import re
from itertools import product

def literal_oracle(text, q):
    # Independent reference, regex lookahead includes overlapping starts.
    offsets = [m.start() for m in re.finditer("(?="+re.escape(q)+")", text)]
    if not q or any(c in q for c in "\r\n\v\f\x1c\x1d\x1e\x85\u2028\u2029") or len(offsets) != 1:
        return None
    lines = text.split("\n")
    for i, line in enumerate(lines, 1):
        if i < len(lines) and line.endswith("\r"):
            line = line[:-1]
        if q in line:
            return (i, line) if len(line.encode()) <= 4096 else None
    return None

def receipts():
    q = "release is approved"
    yield "positive", q, q
    yield "negative", "not "+q, q
    yield "overlap", "go no go no go", "go no go"
    yield "double", q+" "+q, q
    yield "absent", "release was cancelled", q
    yield "markdown_only", "**release** is approved", q
    yield "crlf", "ok\r\nnot "+q+"\r\n", q
    yield "bare_cr", "A\rB\r"+q, q
    yield "earlier_separator", "A\u2028B\nnot "+q, q
    for ch in "\v\f\x1c\x1d\x1e\x85\u2028\u2029":
        yield "separator_"+hex(ord(ch)), "NOT"+ch+q, q
    yield "quote_multiline_unicode", "never\u2028"+q, "never\u2028"+q
    yield "near_cap", "x"*(4096-len(q))+q, q
    yield "over_cap", "x"*(4097-len(q))+q, q
    yield "over_cap_utf8", "é"*2040+q, q
    yield "line_cap_bypass", "x"*4096+"\u2028"+q, q
    yield "page_boundary", "é"*8191+"\n"+q+"\n", q
    yield "same_page_omitted", ("not "+q+"\n")*5, q
    yield "distant_duplicate", q+"\n"+"é"*8900+"\n"+q, q
    yield "unicode", "prévu\npas de mise en service", "mise en service"
    yield "natural_paragraph", "fin du reçu\u2029"+q, q

def tiny_literals():
    for length in range(1,7):
        for words in product(("a","b"), repeat=length):
            for q in product(("a","b"), repeat=3):
                yield " ".join(words), " ".join(q)

def info_examples():
    # Utility vectors are explicit fictional preferences, not estimates.
    yield "synergy", ((10,0,0,10),(0,10,10,0),(4,4,4,4)), (
        ((0,0,1,1),1), ((0,1,0,1),1)), 2, 0
    yield "synergy_short", ((10,0,0,10),(0,10,10,0),(4,4,4,4)), (
        ((0,0,1,1),1), ((0,1,0,1),1)), 1, 0
    yield "unresolved", ((10,0,0),(0,10,10),(4,4,4)), (((0,0,1),1),), 2, 0
    yield "perfect_too_expensive", ((10,0),(0,10),(4,4)), (((0,1),7),), 7, 0
    yield "equal", ((10,0),(0,10),(4,4)), (((0,1),6),), 6, 0
    yield "reserve", ((10,0),(0,10),(4,4)), (((0,1),2),), 2, 1
    yield "adaptive", ((9,0,0,0),(0,9,0,0),(0,0,9,0),(0,0,0,9),(4,4,4,4)), (
        ((0,0,1,1),1), ((0,1,0,0),1), ((0,0,0,1),1)), 2, 0
    yield "perfect_assumed", ((10,0),(0,10),(4,4)), (((0,1),1),), 1, 0
    yield "ambiguous", ((10,0),(0,10),(4,4)), (((0,"?"),1),), 1, 0
