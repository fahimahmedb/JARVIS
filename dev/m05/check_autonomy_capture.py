"""Verify the frozen non-sensitive demo, not the live queue."""
import hashlib
import io
import json
from pathlib import Path
import sys
import unicodedata


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def verify(raw, report_dict, *, static=False):
    if not __debug__:
        sys.exit("Run this fixture check without -O")
    import lxml.html as lh
    page = lh.fromstring(raw)
    assert not page.xpath('//script|//a|//input|//form|//iframe|//button|//img|//*[@href or @src]')
    cards = page.xpath("//article")
    assert len(cards)==len(report_dict["result"]["steps"])==5
    pins=[e.text_content() for e in page.xpath("//dd/code")]
    assert len(pins)==18
    assert hashlib.sha256(canonical(report_dict)).hexdigest()==pins[-1]
    for number,(card, row) in enumerate(zip(cards,report_dict["result"]["steps"],strict=True), 1):
        inside=[p.text_content() for p in card.xpath(".//dd/code")]
        assert inside[0] == row["task_id"]
        assert card.xpath(".//h2")[0].text_content().startswith(f"{number}. ")
        assert f"Priorité {row['priority']}." in card.text_content()
        if row["status"]=="BLOCK":
            assert inside == [row["task_id"]]
            assert "Aucun résultat affiché" in card.text_content()
        else:
            assert inside == [row[k] for k in ("task_id","attempt_id","review_sha256","archive_sha256")]
    print("BUNDLE",hashlib.sha256(raw).hexdigest(),pins[-1],"cards",len(cards),"refs",len(pins))
    if not static:
        return

    import fitz
    print("STATIC_ONLY",fitz.__version__,lh.etree.LXML_VERSION)
    source=raw.decode("utf-8")
    terms=["Passage autonome de cinq demandes", "Aucun ordre neuf au second passage",
           "4 résultats locaux relus", "1 demande bloquée", "3. Opérations", "5. Intégration",
           "Aucun résultat affiché", "Cet essai ne qualifie aucun projet réel"]
    for width in (320,393,430):
        story=fitz.Story(html=source)
        pdfbytes=io.BytesIO()
        out=fitz.DocumentWriter(pdfbytes)
        more=True
        pages=0
        box=fitz.Rect(0,0,width,4096)
        while more:
            pages+=1
            assert pages<=3
            device=out.begin_page(box)
            more,_=story.place(box)
            story.draw(device)
            out.end_page()
        out.close()
        pdf=fitz.open(stream=pdfbytes.getvalue(),filetype="pdf")
        text=" ".join(unicodedata.normalize("NFKC","".join(p.get_text() for p in pdf)).split())
        assert all(t in text for t in terms)
        assert all(d in "".join(text.split()) for d in pins)
        assert all(0<=word[0] and word[2]<=width for p in pdf for word in p.get_text("words"))
        print("WIDTH",width,"TEXT_PAGES",pages,"OK")


if __name__=="__main__":
    path=Path(__file__).parent
    verify((path/"autonomy.html").read_bytes(),
           json.loads((path/"autonomy-result.json").read_bytes()), static="--static" in sys.argv[1:])
