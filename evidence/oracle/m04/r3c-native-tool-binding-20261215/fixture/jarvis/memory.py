from dataclasses import dataclass
MAX_BYTES=1024*1024
DOCUMENT_SEGMENT_BYTES=16384
MAX_DOCUMENT_SEGMENTS=(MAX_BYTES+DOCUMENT_SEGMENT_BYTES-4)//(DOCUMENT_SEGMENT_BYTES-3)
@dataclass(frozen=True)
class DocumentGrant:
    project: str
    commit: str
    sources: tuple
