"""Actual upstream pure-stdlib functions; no model, network, or installed skill."""
from __future__ import annotations
import contextlib
import hashlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]/"deploy/hermes/upstream-reference"
MANIFEST=json.loads((ROOT/"MANIFEST.json").read_text())
def load(name,path):
    p=ROOT/path
    raw=p.read_bytes()
    assert hashlib.sha256(raw).hexdigest()==MANIFEST["files"][path]["sha256"],path
    spec=importlib.util.spec_from_file_location(name,p)
    mod=importlib.util.module_from_spec(spec)
    with patch.object(sys,"dont_write_bytecode",True):
        spec.loader.exec_module(mod)
    return mod

feed=load("upstream_feed","optional-skills/research/rss-feeds/scripts/feed.py")
layout=load("upstream_layout","skills/productivity/pdf/scripts/pdf_form_layout.py")
citations=load("upstream_sources","skills/research/grounded-citations/scripts/sources.py")
arxiv=load("upstream_arxiv","skills/research/arxiv/scripts/search_arxiv.py")

RSS=b"""<rss version="2.0"><channel><title>Fixture</title>
<item><title>Old</title><link>https://example.invalid/old</link><pubDate>Sat, 05 Dec 2026 10:00:00 +0100</pubDate></item>
<item><title>New &amp; useful</title><link>https://example.invalid/new</link><pubDate>Sat, 12 Dec 2026 10:00:00 +0100</pubDate><description><![CDATA[<b>Proof</b> ready]]></description></item></channel></rss>"""
ATOM=b"""<feed xmlns="http://www.w3.org/2005/Atom"><title>Fixture Atom</title><entry>
<title>Paper</title><id>https://arxiv.org/abs/2601.01234v2</id><published>2026-01-03T10:00:00Z</published><updated>2026-01-04T11:00:00Z</updated>
<link rel="alternate" href="https://example.invalid/paper"/><author><name>Test Author</name></author><summary>Test abstract</summary><category term="cs.AI"/></entry></feed>"""
def field(name,entry=(100,100,250,116),page=1):
    return {"name":name,"type":"text","page":page,"entry_box":list(entry)}

class RecoveredSkills(unittest.TestCase):
    def setUp(self):
        self.network=patch("urllib.request.urlopen",side_effect=AssertionError("NETWORK_NOT_ALLOWED"))
        self.network.start()
        self.addCleanup(self.network.stop)
    def test_rss_filter_and_timezone(self):
        r=feed.parse_feed(RSS)
        self.assertEqual(r["format"],"rss")
        self.assertEqual(len(r["entries"]),2)
        selected=feed.filter_entries(r["entries"],1,"2026-12-10")
        self.assertEqual([(x["title"],x["published"],x["summary"]) for x in selected],
                         [("New & useful","2026-12-12T09:00:00+00:00","Proof ready")])
    def test_atom(self):
        r=feed.parse_feed(ATOM)
        self.assertEqual((r["format"],r["entries"][0]["link"],r["entries"][0]["author"]),
                         ("atom","https://example.invalid/paper","Test Author"))
    def test_json_feed(self):
        r=feed.parse_feed(json.dumps({"title":"JSON","items":[{"title":"Item","url":"https://example.invalid/i","date_published":"2026-12-12T10:00:00+01:00","summary":"<b>Test</b>"}]}).encode())
        self.assertEqual((r["format"],r["entries"][0]["published"],r["entries"][0]["summary"]),("jsonfeed","2026-12-12T09:00:00+00:00","Test"))
    def test_discover_relative_and_dedup(self):
        doc=b'<link rel="alternate" type="application/rss+xml" href="/rss.xml"><link type="application/rss+xml" href="/rss.xml">'
        self.assertEqual(feed.discover("https://example.invalid/page",doc),["https://example.invalid/rss.xml"])
    def test_form_layout_valid(self):
        r=layout.validate({"fields":[field("first"),field("second",(100,130,250,146))]})
        self.assertTrue(r["ok"])
        self.assertEqual(r["field_count"],2)
    def test_form_layout_reject_overlap(self):
        r=layout.validate({"fields":[field("first"),field("second",(120,103,200,125))]})
        self.assertFalse(r["ok"])
        self.assertIn("overlaps",r["fields"][1]["problems"][0])
    def test_form_layout_reject_bounds(self):
        r=layout.validate({"fields":[field("x",(-5,100,200,116))]})
        self.assertFalse(r["ok"])
        self.assertIn("outside",r["fields"][0]["problems"][0])
    def test_citation_roundtrip_and_missing_quote(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);ledger=root/"ledger.json";draft=root/"draft.md"
            url="https://example.invalid/primary"
            a=citations.add_sources(ledger,[url,url+"/#anchor"])
            self.assertEqual([x["id"] for x in a],[1,1])
            with self.assertRaises(SystemExit):
                citations.attach_quote(ledger,1,"Not present in source","Another text entirely.")
            citations.attach_quote(ledger,1,"Test evidence from fixture","Test evidence from fixture.")
            entries=citations.load_ledger(ledger)["sources"]
            draft.write_text("Test evidence from fixture [1].\n"+citations.render_sources(entries)+"\n")
            self.assertEqual(citations.verify_draft(draft,entries,require_evidence=True)[0],0)
            draft.write_text("Test evidence from fixture [99].\n"+citations.render_sources(entries)+"\n")
            self.assertNotEqual(citations.verify_draft(draft,entries,require_evidence=True)[0],0)
    def test_arxiv_synthetic_transport(self):
        out=io.StringIO()
        with patch.object(arxiv.urllib.request,"urlopen",return_value=io.BytesIO(ATOM)) as fake,contextlib.redirect_stdout(out):
            arxiv.search(ids="2601.01234",max_results=1)
        self.assertIn("2601.01234v2",out.getvalue())
        self.assertIn("Test Author",out.getvalue())
        request=fake.call_args.args[0]
        self.assertEqual(request.full_url,"https://export.arxiv.org/api/query?id_list=2601.01234&max_results=1&sortBy=relevance&sortOrder=descending")

if __name__=="__main__":unittest.main()
