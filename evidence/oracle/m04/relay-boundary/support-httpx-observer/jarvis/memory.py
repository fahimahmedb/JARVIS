import re
from dataclasses import dataclass
from .core import SAFE_NAME, MAX_BYTES, Refusal
HEX40=re.compile(r"[0-9a-f]{40}\Z")
DOCUMENT_SEGMENT_BYTES = 16384
MAX_DOCUMENT_SEGMENTS = (MAX_BYTES + DOCUMENT_SEGMENT_BYTES - 4) // (DOCUMENT_SEGMENT_BYTES - 3)
DOCUMENT_PAGE_FIELDS = frozenset({"commit","path","source_blob","source_sha256","source_bytes",
                                  "segment_count","index","start","end","segment_sha256","text"})

def _document_path(path):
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

def valid_document_query(query):
    return (isinstance(query,str) and 1 <= len(query) <= 128
            and not any(ord(c)<32 or ord(c)==127 for c in query)
            and not any(0xd800<=ord(c)<=0xdfff for c in query))
