"""Optional static-layout check for the example; does not launch a browser."""
import hashlib
import io
import sys
from pathlib import Path
import fitz
import lxml.html
from lxml import etree

def verify(raw, comparison=False):
    if not __debug__:
        sys.exit("Run this static check without -O")
    expected=("88985e37745d218838f4d585b63e3ebd4a82909cffecaf5171a0f38b63e0fa5a" if comparison else
              "3884a19a1ac01da8cb04d80ee2f91ce604fa1805f0a22860736a6133adccd96c")
    assert hashlib.sha256(raw).hexdigest()==expected
    print("PyMuPDF",fitz.__version__,"lxml",etree.LXML_VERSION,"bytes",len(raw))
    source=raw.decode("utf-8")
    page=lxml.html.fromstring(source)
    assert not page.xpath('//script|//a|//input|//form|//iframe|//button|//img|//*[@href or @src]')
    pins=[e.text_content() for e in page.xpath("//dd/code")]
    if comparison:
        assert len(page.xpath('//article'))==4 and not page.xpath('//blockquote')
        assert len(pins)==5
        terms=("Comparaison documentaire","proof","alpha","gamma","delta",
               "2 sur 2","1 à 2 sur 2","0 sur 2","1 sur 2","À compléter","Sous le seuil","Seuil atteint")
        forced_breaks="article,footer{page-break-before:always}"
    else:
        assert len(page.xpath('//article'))==2 and len(page.xpath('//blockquote'))==1
        assert len(pins)==9
        terms=("Lecture documentaire","brief.txt","gamma unique proof",
               "0 ligne correspondante","Relecture M06")
        forced_breaks="section + section{page-break-before:always}"
    # A continuous scroll has no page boundary. For a print-only regression
    # cover a break before the second section (MuPDF 1.26.6 can otherwise
    # drop the beginning of that section on a small paginated 320x666 box).
    for width,height in [(320,4096),(393,4096),(430,4096),(320,666),(393,852),(430,932)]:
        print_css=forced_breaks if height<4096 else ""
        doc=fitz.Story(html=source, user_css=print_css)
        out=io.BytesIO()
        writer=fitz.DocumentWriter(out)
        box=fitz.Rect(0,0,width,height)
        more=True
        count=0
        while more:
            count+=1
            assert count<=10
            device=writer.begin_page(box)
            more,_=doc.place(box)
            doc.draw(device)
            writer.end_page()
        writer.close()
        pdf=fitz.open(stream=out.getvalue(), filetype="pdf")
        text="".join(p.get_text() for p in pdf)
        assert all(t in " ".join(text.split()) for t in terms)
        assert all(p in "".join(text.split()) for p in pins)
        assert all(0<=word[0] and word[2]<=width for p in pdf for word in p.get_text("words"))
        print("STATIC",width,height,"refs",len(pins),"pages",count,"OK")


if __name__=="__main__":
    verify(Path(__file__).with_name("consultation.html").read_bytes())
    verify(Path(__file__).with_name("comparison.html").read_bytes(), comparison=True)
