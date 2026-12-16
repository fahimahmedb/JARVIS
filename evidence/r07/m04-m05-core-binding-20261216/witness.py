import importlib.util
import json
import sys
import types
from dataclasses import dataclass
from pathlib import Path

D = Path(__file__).resolve().parent
EVENTS = {"transport": 0, "reader": 0, "read": 0}

class Refusal(Exception):
    pass

# Explicit test-only dependency stubs. The M04 controller source itself is pinned.
package = types.ModuleType("jarvis")
package.__path__ = []
sys.modules["jarvis"] = package

core = types.ModuleType("jarvis.core")
core.Refusal = Refusal
sys.modules["jarvis.core"] = core

memory = types.ModuleType("jarvis.memory")
@dataclass(frozen=True)
class DocumentGrant:
    project: str
memory.DocumentGrant = DocumentGrant
sys.modules["jarvis.memory"] = memory

github_document = types.ModuleType("jarvis.github_document")
github_document.EVENTS = EVENTS
class GhReadOnlyGet:
    def __init__(self, repo, gh, home, token, **kwargs):
        EVENTS["transport"] += 1
class GitHubDocumentReader:
    def __init__(self, repo, project, transport, **kwargs):
        EVENTS["reader"] += 1
    def read_document(self, *args, **kwargs):
        EVENTS["read"] += 1
        return {"fixture_read": True}
github_document.GhReadOnlyGet = GhReadOnlyGet
github_document.GitHubDocumentReader = GitHubDocumentReader
sys.modules["jarvis.github_document"] = github_document

hermes_document = types.ModuleType("jarvis.hermes_document")
FIXTURE = D / "fixture.json"
def document_result(grant, args, read_document, is_running):
    assert is_running() is True
    assert args == {"path": "fixture.md", "find_many": ["BLOCK_LATE", "PASS_FIXTURE", "ABSENT"]}
    read_document(grant, args["path"])
    return json.loads(FIXTURE.read_text())
hermes_document.document_result = document_result
sys.modules["jarvis.hermes_document"] = hermes_document

# Load the exact M04 candidate source snapshot, using only the stubs above.
spec = importlib.util.spec_from_file_location("jarvis.m04_controller", D / "m04_controller.py")
m04 = importlib.util.module_from_spec(spec)
sys.modules["jarvis.m04_controller"] = m04
spec.loader.exec_module(m04)

grant_type = DocumentGrant
fixture = json.loads(FIXTURE.read_text())
scope = ["synthetic-root", "project-1", "session-1"]
args = {"path":"fixture.md", "find_many":["BLOCK_LATE", "PASS_FIXTURE", "ABSENT"]}
base = dict(repo="fixture/repo", gh="fake-gh", home="/tmp/private", token="synthetic-only",
            max_calls=12, wall_seconds=20, timeout=4, is_running=lambda: True)

def make_payload(doc, status_scope=None):
    s = list(scope if status_scope is None else status_scope)
    return {
      "scope": list(s),
      "status": {
        "source":"PINNED_CLOSED_DEV", "scope":list(s), "source_sha256":"a"*64,
        "captured_at":1700000000000, "observed_at":1700000000001, "freshness":"UNKNOWN",
        "fleet_sentinel":"PRESENT_OBSERVED", "profile_sentinel":"ABSENT_OBSERVED",
        "raw_tasks":[], "execution":"UNKNOWN", "stop_barrier":"UNKNOWN",
        "quiescence":"UNKNOWN", "verified_completion":"UNKNOWN"
      },
      "document":doc, "document_sha256":doc["source_sha256"],
      "environment":"SYNTHETIC_DEV_ONLY", "execution":"UNKNOWN", "verified_completion":"UNKNOWÕ‚ˆB‚ˆÈKˆÜ›Û™È›Ú™Xİ\È™Y\ÙY™Y›Ü™H˜[œÜÜÛÛœİXİ[Û‹‚œİ\HXİ
U‘S•ÊBN‚ˆÚ]L™İX\™YÙØİ[Y[ØÛÛ›Û\Š
Š˜˜\ÙKÜ˜[YÜ˜[İ\Jœ›Ú™XİLˆŠKL×ÜØÛÜO\ØÛÜJN‚ˆ˜Z\ÙH\ÜÙ\[Û‘\œ›ÜŠÜ›Û™È›Ú™Xİ[™^XİYHYZ]YŠB™^Ù\™Y\Ø[\È^Î‚ˆ\ÜÙ\İŠ^ÊHOH‘ĞÕSQS•ĞÓÓ•“ÓT—Ô“Ò‘PÕÔĞÓÔH‚˜\ÜÙ\U‘S•ÈOHİ\
U‘S•Ëİ\
Bœš[
”TÔ×ÕÔ“Ó‘×Ô“Ò‘PÕÔ‘Q•TÑQĞ‘Q“Ô‘WÕS”ÔÔ•ŠB‚ˆÈ‹ˆZ\ÜÚ[™Ëİ[šÛ›İÛˆØÛÜH\È™Y\ÙY™Y›Ü™H˜[œÜÜÛÛœİXİ[Û‹‚™›Üˆ˜YÜØÛÜH[ˆ
›Û™KÈœŞ[]XË\›Ûİ—KÈœŞ[]XË\›Ûİ‹›Û™KœÙ\ÜÚ[Û‹LH—Kœ›Ú™XİLHŠN‚ˆN‚ˆÚ]L™İX\™YÙØİ[Y[ØÛÛ›Û\Š
Š˜˜\ÙKÜ˜[YÜ˜[İ\Jœ›Ú™XİLHŠKL×ÜØÛÜOX˜YÜØÛÜJN‚ˆ˜Z\ÙH\ÜÙ\[Û‘\œ›ÜŠ[šÛ›İÛˆØÛÜH[™^XİYHYZ]YŠBˆ^Ù\™Y\Ø[\È^Î‚ˆ\ÜÙ\İŠ^ÊHOH‘ĞÕSQS•ĞÓÓ•“ÓT—Ô“Ò‘PÕÔĞÓÔH‚˜\ÜÙ\U‘S•ÈOHİ\
U‘S•Ëİ\
Bœš[
”TÔ×ÕS’Ó“ÕÓ—ÔĞÓÔWÔ‘Q•TÑQĞ‘Q“Ô‘WÕS”ÔÔ•ŠB‚ˆÈËˆÛÜœ™Xİ›Ú™XİØÛÜH™XXÚ\ÈHL›Ú™Xİ[ÛˆÙX[NÈ\ØØ\YØ[˜XÚÈY\ÈÛˆÛÜÙK‚Ú]L™İX\™YÙØİ[Y[ØÛÛ›Û\Š
Š˜˜\ÙKÜ˜[YÜ˜[İ\Jœ›Ú™XİLHŠKL×ÜØÛÜO\ØÛÜJH\È
™XY[›š[™ÊN‚ˆ\ÜÙ\[›š[™Ê
H\ÈYBˆØÈH™XY
Ü˜[İ\Jœ›Ú™XİLHŠK\™ÜÊBˆ\ÜÙ\ØÈOHš^\™Bˆ\ÜÙ\U‘S•ÖÈ˜[œÜÜ—HOHİ\È˜[œÜÜ—H
ÈBˆ\ÜÙ\U‘S•ÖÈœ™XY\ˆ—HOHİ\Èœ™XY\ˆ—H
ÈBˆ\ÜÙ\U‘S•ÖÈœ™XY—HOHİ\Èœ™XY—H
ÈBˆ
È˜›İ[™\^[ØYšœÛÛˆŠKÜš]Wİ^
œÛÛ‹™[\ÊXZÙWÜ^[ØY
ØÊKÙ\\˜]ÜœÏJ‹‹ˆŠJJB˜\ÜÙ\[›š[™Ê
H\È˜[ÙBN‚ˆ™XY
Ü˜[İ\Jœ›Ú™XİLHŠK\™ÜÊBˆ˜Z\ÙH\ÜÙ\[Û‘\œ›ÜŠ™\ØØ\YØ[˜XÚÈ[™^XİYH™[XZ[™Y]™HŠB™^Ù\™Y\Ø[\È^Î‚ˆ\ÜÙ\İŠ^ÊHOH‘ĞÕSQS•Ô‘U“ÒÑQ‚˜\ÜÙ\U‘S•ÖÈœ™XY—HOHİ\Èœ™XY—H
ÈBœš[
”TÔ×Ğ“ÕS‘Ô“Ò‘PÕÕ×ÓLWÔVSĞQĞS‘ĞÓÔÑQĞĞSPÒÈŠB‚ˆÈˆ[X™\˜]H\\ÜÈÛİ[\™^[\NˆØ[H›Ú™Xİ[ÛˆÙX[HÚ]HˆÜ˜[ˆÈÚ]İ]HLÛÛ›Û\‹[ˆZ\ˆ]›Ú™Xİ[ÛˆÚ]HHLÈİ]\Ë‚ˆÈHLH[™[ÜH\È›ÈØİ[Y[Ü˜[Ü›Ú™XİšY[È[œÜXİ‚œ—ÙÜ˜[HÜ˜[İ\Jœ›Ú™XİLˆŠB[™İX\™YÙØÈHØİ[Y[Ü™\İ[
—ÙÜ˜[\™ÜË[X™H
—ÎˆÈ™š^\™WÜ™XYˆY_K[X™NˆYJB˜\ÜÙ\[™İX\™YÙØÈOHš^\™BŠÈ[™İX\™YXÛÛ^šœÛÛˆŠKÜš]Wİ^
œÛÛ‹™[\ÊÂˆ™Ü˜[Ü›Ú™Xİˆ—ÙÜ˜[œ›Ú™Xİˆœ^[ØYˆXZÙWÜ^[ØY
[™İX\™YÙØÊBŸKÙ\\˜]ÜœÏJ‹‹ˆŠJJBœš[
”TÔ×ÕS‘ÕPT‘QÔ—Ô“Ò‘PÕSÓ—ÔRT‘QÕÒUÔWÔÕUT×ĞT×ĞÓÕS•T‘VSTHŠBœš[
•Ô“ÕWÔÖS•UP×Ğ“ÕS‘ĞS‘ÕS‘ÕPT‘QÔVSĞQÈŠBœš[
•S”ÔÔ•ĞÓÕS•È‹œÛÛ‹™[\ÊU‘S•ËÛÜÚÙ^\ÏUYJJB