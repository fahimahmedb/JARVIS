import hashlib
import unittest
from tools.recovered_skill_guards import (Refusal,guard_pdf_layout,guard_feed_entries,SourceEvidence,verify_bound_quote)
from test_recovered_skills import feed,layout,citations,field

class GuardTests(unittest.TestCase):
    def test_pdf_reuses_upstream_lint(self):
        spec={"fields":[field("x"),field("y",(100,130,250,146),page=2)]}
        self.assertEqual(guard_pdf_layout(spec,2),layout.validate(spec))
        self.assertFalse(guard_pdf_layout({"fields":[field("x"),field("y",(120,103,200,125))]},1)["ok"])
    def test_pdf_nonfinite_and_page(self):
        for spec in ({"fields":[field("x",(float("nan"),100,200,120))]},
                     {"fields":[field("x",page=0)]},{"fields":[field("x",page=2)]},
                     {"fields":[field("x",page=True)]},{"page_size":[float("inf"),700],"fields":[field("x")]},
                     {"fields":[field("x",(True,100,200,120))]},
                     {"fields":[{"name":"x","page":1,"entry_box":[1,2,3]}]}):
            with self.subTest(spec=spec),self.assertRaises(Refusal):guard_pdf_layout(spec,1)
    def test_rss_isolates_bad_dates_and_normalizes(self):
        rows=[{"published":"not-a-date","title":"bad"},{"published":"2026-12-12T10:00:00+01:00","title":"new"},
              {"published":"2026-12-12T08:30:00Z","title":"older"},{"published":None,"title":"unknown"}]
        result=guard_feed_entries(rows,10,"2026-12-12")
        self.assertEqual(result["rejected"],[{"index":0,"reason":"INVALID_PUBLISHED_DATE"}])
        self.assertEqual([x["title"] for x in result["entries"]],["new","older"])
        self.assertEqual(result["entries"][0]["published"],"2026-12-12T09:00:00+00:00")
        self.assertEqual(rows[1]["published"],"2026-12-12T10:00:00+01:00")
    def test_rss_invalid_cutoff_refused(self):
        for limit,since in ((0,None),(True,None),(3,"invalid")):
            with self.subTest(limit=limit,since=since),self.assertRaises(Refusal):guard_feed_entries([],limit,since)
    def test_citation_independent_text_binding(self):
        data=b"Trusted fixture: test evidence from fixture."
        src=SourceEvidence("https://example.invalid/a",hashlib.sha256(data).hexdigest(),data)
        result=verify_bound_quote(1,"test evidence from fixture", {1:src}, {1:src.url})
        self.assertEqual(result["text_sha256"],src.text_sha256)
        self.assertEqual(result["scope"],"BOUND_TEXT_ONLY")
        with self.assertRaises(Refusal):verify_bound_quote(1,"This quote is fabricated",{1:src},{1:src.url})
        with self.assertRaises(Refusal):verify_bound_quote(2,"test evidence from fixture",{1:src},{1:src.url})
        with self.assertRaises(Refusal):verify_bound_quote(1,"test evidence from fixture",{1:src},{1:"https://example.invalid/b"})
    def test_citation_changed_bytes_refused(self):
        data=b"Trusted fixture: test evidence from fixture."
        sha=hashlib.sha256(data).hexdigest()
        src=SourceEvidence("https://example.invalid/a",sha,b"Fabricated quote from attacker")
        with self.assertRaises(Refusal):verify_bound_quote(1,"Fabricated quote from attacker",{1:src},{1:src.url})
if __name__=="__main__":unittest.main()
