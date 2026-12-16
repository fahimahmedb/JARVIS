"""Pure synthetic pagination witness; no transport, subprocess or runtime."""
from __future__ import annotations
import hashlib
import platform
import re
from dataclasses import dataclass

SOURCE = '''def _document_path(path):
    return (isinstance(path, str) and 0 < len(path) <= 512
            and all(SAFE_NAME.fullmatch(part) for part in path.split("/")))

@dataclass(frozen=True)
class DocumentGrant:
    project: str
    commit: str
    sources: tuple[tuple[str, str], ...]

    def __post_init__(self):
        if (not isinstance(self.project, str) or not SAFE_NAME.fullmatch(self.project)
                or not isinstance(self.commit, str) or not HEX40.fullmatch(self.commit)
                or type(self.sources) is not tuple or not 1 <= len(self.sources) <= 20):
            raise Refusal("INVALID_DOCUMENT_GRANT")
        seen = set()
        for item in self.sources:
            if (type(item) is not tuple or len(item) != 2 or not _document_path(item[0])
                    or not isinstance(item[1], str) or not HEX40.fullmatch(item[1])
                    or item[0] in seen):
                raise Refusal("INVALID_DOCUMENT_GRANT")
            seen.add(item[0])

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

# Consumer-side coverage proof. No assertion about live HEAD, model attention or
# tool identity follows from reconstructing a pinned Git blob.
DOCUMENT_SEGMENT_BYTES = 16384
# A UTF-8 boundary can move a cut back by at most three bytes.
MAX_DOCUMENT_SEGMENTS = (MAX_BYTES + DOCUMENT_SEGMENT_BYTES - 4) // (DOCUMENT_SEGMENT_BYTES - 3)
DOCUMENT_PAGE_FIELDS = frozenset({"commit","path","source_blob","source_sha256","source_bytes",
                                  "segment_count","index","start","end","segment_sha256","text"})

def pinned_document_from_bytes(grant: DocumentGrant, path: str, oid: str, data: bytes) -> PinnedDocument:
    """One bounded page representation for local Git and admitted object transports."""
    if (type(grant) is not DocumentGrant or not _document_path(path)
            or path not in dict(grant.sources) or dict(grant.sources)[path] != oid):
        raise Refusal("DOCUMENT_BLOB_MISMATCH")
    if type(data) is not bytes or len(data)>MAX_BYTES:
        raise Refusal("GIT_BLOB_TOO_LARGE")
    actual=hashlib.sha1(("blob "+str(len(data))+chr(0)).encode()+data).hexdigest()
    if actual!=oid:
        raise Refusal("GIT_OBJECT_IDENTITY_MISMATCH")
    try:
        data.decode("utf-8")
    except UnicodeError as exc:
        raise Refusal("DOCUMENT_NOT_UTF8") from exc
    segments=[]
    start=0
    while start<len(data):
        end=min(start+DOCUMENT_SEGMENT_BYTES,len(data))
        while end<len(data) and data[end]&0xC0==0x80:
            end-=1
        segments.append(TextSegment(start,end,data[start:end].decode("utf-8")))
        start=end
    return PinnedDocument(grant.project,grant.commit,path,oid,digest(data),
                          len(data),tuple(segments))

'''
# The source is manually transferred verbatim from lines 18-89 of the pinned
# memory.py blob. FNV-1a is a transfer check, not a cryptographic identity.
h = 14695981039346656037
for b in SOURCE.encode('ascii'):
    h = ((h ^ b) * 1099511628211) & ((1 << 64)-1)
assert len(SOURCE) == 2961 and h == 0xabd051d1b9202b7b
print('SOURCE_SLICE_TRANSFER_OK len=2961 fnv64=%016x sha256=%s' % (h, hashlib.sha256(SOURCE.encode()).hexdigest()))
# Exact constants/functions transcribed from the pinned core.py; HEX40 from memory.py.
MAX_BYTES = 1024 * 1024
SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\Z")
HEX40=re.compile(r"[0-9a-f]{40}\Z")
def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
class Refusal(RuntimeError):
    pass
exec(compile(SOURCE, 'memory.py:18-89', 'exec'))

S = DOCUMENT_SEGMENT_BYTES
# Seven existing paths, six other one-page sources, seven distinct trees;
# conditional cached GET model from the existing receipt and candidate fixture.
def predicted_get(etat_pages):
    return 7*4+7+2*((etat_pages+6)-7)

# Produce valid UTF-8 with 4-byte characters crossing every possible cut.
# Fill after the final complete emoji with ASCII to preserve exact byte length.
def adversarial_utf8(n):
    data = b'a' * min(n,S-3)
    symbol = '\U0001f600'.encode('utf-8')
    block = symbol + b'a' * (S-7)
    while n-len(data) >= len(block):
        data += block
    rem = n-len(data)
    data += (symbol + b'a'*(rem-4)) if rem >= 4 else b'a'*rem
    assert len(data)==n
    data.decode('utf-8')
    return data

LIMIT_PAGES=47
ASCII_LIMIT=LIMIT_PAGES*S
GUARANTEED_LIMIT=(LIMIT_PAGES-1)*(S-3)+S
assert ASCII_LIMIT==770048 and GUARANTEED_LIMIT==769910
cases=[
    ('ascii_at_limit', b'a'*ASCII_LIMIT,47,127),
    ('utf8_same_bytes', adversarial_utf8(ASCII_LIMIT),48,129),
    ('utf8_guaranteed_limit',adversarial_utf8(GUARANTEED_LIMIT),47,127),
    ('utf8_guaranteed_limit_plus_one',adversarial_utf8(GUARANTEED_LIMIT+1),48,129),
    ('ascii_limit_plus_one',b'a'*(ASCII_LIMIT+1),48,129),
    ('utf8_current_size_fixture',adversarial_utf8(661023),41,115),
]
print('Python',platform.python_version(),platform.system(),platform.release(),platform.machine())
for name,data,expected_pages,expected_get in cases:
    oid=hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest()
    grant=DocumentGrant('synthetic-p','a'*40,(('ETAT.md',oid),))
    doc=pinned_document_from_bytes(grant,'ETAT.md',oid,data)
    reconstructed=b''.join(s.text.encode('utf-8') for s in doc.segments)
    assert reconstructed==data and doc.sha256==digest(data) and doc.blob==oid
    assert all(0 < s.end-s.start<=S for s in doc.segments)
    assert all(s.end==t.start for s,t in zip(doc.segments,doc.segments[1:]))
    actual=len(doc.segments)
    gets=predicted_get(actual)
    assert actual==expected_pages,(name,actual,expected_pages)
    assert gets==expected_get,(name,gets,expected_get)
    print(f'PASS {name} bytes={len(data)} pages={actual} total_pages={actual+6} modeled_GET={gets} budget_ok={gets<=128} reassembly=exact')
print('PASS_SCOPE_UTF8_PAGINATION_BUDGET_BOUNDARY 6/6; modeled GET only, no transport/cache execution')
