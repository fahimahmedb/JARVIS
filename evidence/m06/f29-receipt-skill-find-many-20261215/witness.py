from dataclasses import dataclass
import hashlib
import platform
import sys

SOURCE_MAIN = "6401e2fc21c891c00f7c2be44063d488699550e6"
SOURCE_BLOB = "74fe8113f3512d58450d3342d33ed8cdaebd8d56"

class Refusal(Exception):
    pass

@dataclass(frozen=True)
class TextSegment:
    start: int
    end: int
    text: str

@dataclass(frozen=True)
class PinnedDocument:
    project: str
    commit: str
    path: str
    blob: str
    sha256: str
    size: int
    segments: tuple[TextSegment, ...]

def valid_document_query(query):
    return (isinstance(query,str) and 1 <= len(query) <= 128
            and not any(ord(c)<32 or ord(c)==127 for c in query)
            and not any(0xd800<=ord(c)<=0xdfff for c in query))

# Verbatim function fragment from jarvis/memory.py at SOURCE_MAIN / SOURCE_BLOB.
def document_matches(doc: PinnedDocument, query: str, limit: int = 3) -> dict:
    """Literal search of a verified document; one match per line, bounded excerpts."""
    if (type(doc) is not PinnedDocument or not valid_document_query(query)
            or type(limit) is not int or not 1<=limit<=20):
        raise Refusal("DOCUMENT_SEARCH_INVALID")
    hits, count, offset = [], 0, 0
    for number,line in enumerate("".join(s.text for s in doc.segments).split("\n"),1):
        col=line.find(query)
        if col>=0:
            count+=1
            hits.append((number,line,col,offset))
            if len(hits)>limit:
                hits.pop(0)
        offset+=len(line.encode("utf-8"))+1
    selected=hits
    hits=[]
    for number,line,col,offset in selected:
        start=max(0,col-60)
        end=min(len(line),start+240)
        begin_byte=offset+len(line[:start].encode("utf-8"))
        end_byte=begin_byte+len(line[start:end].encode("utf-8"))
        pages=[i for i,seg in enumerate(doc.segments)
               if seg.start<end_byte and seg.end>begin_byte]
        hits.append({"line":number,"column":col+1,
                     "excerpt_start_column":start+1,
                     "excerpt":line[start:end],
                     "excerpt_truncated":start>0 or end<len(line),
                     "start_byte":begin_byte,"end_byte":end_byte,
                     "pages":pages})
    return {"query":query,"matching_lines":count,"shown":len(hits),
            "omitted":count-len(hits),
            "selection":"LAST_MATCHING_LINES_IN_FILE_ORDER",
            "matches":hits}

def make_doc(text):
    raw = text.encode("utf-8")
    seg = TextSegment(0, len(raw), text)
    return PinnedDocument("scratch", "0"*40, "fixture.txt", "1"*40,
                          hashlib.sha256(raw).hexdigest(), len(raw), (seg,))

# 1) Last-three selection, omitted count, first occurrence only on a duplicate line.
text1 = "\n".join([
    "header",
    "old NEEDLE",
    "old2 NEEDLE",
    "dup NEEDLE and NEEDLE",
    "tail NEEDLE",
    "tail2 NEEDLE",
])
doc1 = make_doc(text1)
r1 = document_matches(doc1, "NEEDLE", 3)
assert r1["matching_lines"] == 5
assert r1["shown"] == 3 and r1["omitted"] == 2
assert r1["selection"] == "LAST_MATCHING_LINES_IN_FILE_ORDER"
assert [m["line"] for m in r1["matches"]] == [4, 5, 6]
line4 = text1.split("\n")[3]
assert r1["matches"][0]["column"] == line4.find("NEEDLE") + 1
assert line4.find("NEEDLE", line4.find("NEEDLE")+1) > r1["matches"][0]["column"] - 1
assert r1["matches"][0]["excerpt"] == line4
assert r1["matches"][0]["excerpt_truncated"] is False
assert r1["matches"][0]["pages"] == [0]

# 2) UTF-8 byte coordinates describe the excerpt start, not the match column.
text2 = "préface é NEEDLE"
doc2 = make_doc(text2)
m2 = document_matches(doc2, "NEEDLE", 3)["matches"][0]
prefix = text2[:text2.find("NEEDLE")]
assert m2["column"] == len(prefix) + 1
assert m2["excerpt_start_column"] == 1
assert m2["start_byte"] == 0
assert m2["end_byte"] == len(text2.encode("utf-8"))
assert m2["end_byte"] - m2["start_byte"] == len(m2["excerpt"].encode("utf-8"))
assert m2["pages"] == [0]

# 3) Long multibyte line: excerpt begins 60 code points before the match.
longline = "é"*80 + "TOKEN" + "b"*300
m3 = document_matches(make_doc(longline), "TOKEN", 3)["matches"][0]
assert len(m3["excerpt"]) == 240
assert m3["excerpt_truncated"] is True
assert (m3["column"], m3["excerpt_start_column"]) == (81, 21)
assert m3["start_byte"] == len(("é"*20).encode("utf-8")) == 40
assert m3["end_byte"] - m3["start_byte"] == len(m3["excerpt"].encode("utf-8"))
assert m3["excerpt"][m3["column"]-m3["excerpt_start_column"]:][:5] == "TOKEN"
assert m3["pages"] == [0]

# 4) The per-query function preserves query identity for an ordered batch.
queries = ["NEEDLE", "dup", "tail2", "absent"]
batch = [document_matches(doc1, q, 3) for q in queries]
assert [x["query"] for x in batch] == queries
assert [x["matching_lines"] for x in batch] == [5, 1, 1, 0]
assert all(x["shown"] == len(x["matches"]) for x in batch)

# 5) Invalid query and limit are refused.
for q, limit in [("", 3), ("NEEDLE", 0), ("NEEDLE", True)]:
    try:
        document_matches(doc1, q, limit)
    except Refusal:
        pass
    else:
        raise AssertionError((q, limit, "expected refusal"))

print(f"PYTHON={sys.version.split()[0]}")
print(f"PLATFORM={platform.platform()}")
print("RESULT=PASS")
print("CASES=5")
print("ASSERTIONS=25")
print("REFUSAL_CASES=3")
print("CHECKS_TOTAL=28")
print("LAST_THREE=PASS")
print("FIRST_OCCURRENCE_PER_LINE=PASS")
print("OMITTED_COUNT=PASS")
print("UTF8_EXCERPT_BYTE_OFFSETS=PASS")
print("BOUNDED_EXCERPT=PASS")
print("ORDERED_QUERY_IDENTITY=PASS")
print("INVALID_QUERY_LIMIT_REFUSAL=PASS")
