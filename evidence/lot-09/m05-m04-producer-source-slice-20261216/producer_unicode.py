import json
from pathlib import Path
from producer_slice import make_projection, digest, DocumentGrant, pinned_document_from_bytes

# UTF-8 boundary fixture: the first byte of é is at byte 16383,
# so M04 must back the 16 KiB page cut up to the code-point start.
line2 = "a" * 16372 + "éQUERY"
source = ("0123456789\n" + line2 + "\n").encode("utf-8")
assert len(source) == 16391, len(source)
projection, calls, oid = make_projection(source, ["éQUERY"], "unicode")
hit = projection["searches"][0]["matches"][0]
assert projection["source_bytes"] == len(source)
assert projection["segment_count"] == 2
assert hit["line"] == 2 and hit["column"] == 16373
assert hit["excerpt_start_column"] == 16313
assert hit["start_byte"] == 16323 and hit["end_byte"] == 16390
assert hit["pages"] == [0, 1]
grant = DocumentGrant("m05fixture", "a" * 40, (("fixture.md", oid),))
doc = pinned_document_from_bytes(grant, "fixture.md", oid, source)
segment_lengths = [seg.end - seg.start for seg in doc.segments]
assert segment_lengths == [16383, 8], segment_lengths
assert sum(segment_lengths) == len(source)
assert calls == 4, calls
Path("unicode-projection.json").write_text(json.dumps(projection, ensure_ascii=False), encoding="utf-8")
print(json.dumps({"result":"PASS_M04_UTF8_SOURCE_SLICE","source_bytes":len(source),"source_blob":oid,
                  "source_sha256":digest(source),"segment_lengths":segment_lengths,"hit":hit,
                  "running_checks":calls},ensure_ascii=False,indent=2))
