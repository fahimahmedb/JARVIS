"""Optional static-layout check for the example; does not launch a browser."""
import hashlib
import io
import sys
from pathlib import Path
import fitz
import lxml.html
from lxml import etree

def verify(raw):
    if not __debug__:
        sys.exit("Run this static check without -O")
    assert hashlib.sha256(raw).hexdigest()=="3884a19a1ac01da8cb04d80ee2f91ce604fa1805f0a22860736a6133adccd96c"
    print("PyMuPDF",fitz.__version__,"lxml",etree.LXML_VERSION,"bytes",len(raw))
    source=raw.decode("utf-8")
    page=lxml.html.fromstring(source)
    assert not page.xpath('//script|//a|//input|//form|//iframe|//button|//img|//*[@href or @src]')
    assert len(page.xpath('//article'))==2 and len(page.xpath('//blockquote'))==1
    pins=[e.text_content() for e in page.xpath("//dd/code")]
    assert len(pins)==9
    # A continuous scroll has no page boundary. For a print-only regression
    # cover a break before the second section (MuPDF 1.26.6 can otherwise
    # drop the beginning of that section on a small paginated 320x666 box).
    for width,height in [(320,4096),(393,4096),(430,4096),(320,666),(393,852),(430,932)]:
        print_css="section + section{page-break-before:always}" if height<4096 else ""
        doc=fitz.Story(html=source, user_css=print_css)
        out=io.BytesIO()
        writer=fitz.DocumentWriter(out)
        box=fitz.Rect(0,0,width,height)
        more=True
        count=0
        while more:
            count+=1
            assert count<=6
            device=writer.begin_page(box)
            more,_=doc.place(box)
            doc.draw(device)
            writer.end_page()
        writer.close()
        pdf=fitz.open(stream=out.getvalue(), filetype="pdf")
        text="".join(p.get_text() for p in pdf)
        assert all(t in text for t in ("Lecture documentaire","brief.txt","gamma unique proof",
                                        "0 ligne correspondante","Relecture M06"))
        assert all(p in "".join(text.split()) for p in pins)
        assert all(0<=word[0] and word[2]<=width for p in pdf for word in p.get_text("words"))
        print("STATIC",width,height,"refs",len(pins),"pages",count,"OK")


if __name__=="__main__":
    verify(Path(__file__).with_name("consultation.html").read_bytes())
