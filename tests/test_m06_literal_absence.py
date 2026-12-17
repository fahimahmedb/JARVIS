"""M06 independent absence: only a requested exact term over complete fixture pages."""
from hashlib import sha1
import unittest

from jarvis.core import Refusal, canonical, digest
from jarvis.m04_dossier import SCHEMA
from jarvis.m06_literal_absence import SUBJECT, matches_absence, observe
from jarvis.memory import (DOCUMENT_SEGMENT_BYTES, DocumentGrant, document_page,
                           pinned_document_from_bytes)


def encoded(value):
    return canonical(value).encode("utf-8")


class LiteralObservation(unittest.TestCase):
    def setUp(self):
        self.path, self.project, self.commit = "fixture.txt","JARVIS","b"*40
        self.mode="HISTORICAL_CAPTURE_ONLY"

    def fixtures(self, text, term, *, asked=True):
        data=text.encode("utf-8")
        gitblob=sha1(b"blob "+str(len(data)).encode()+b"\x00"+data).hexdigest()
        sha=digest(data)
        queries=[term,"TEMOIN"] if asked else ["AUTRE","TEMOIN"]
        grant=DocumentGrant(self.project,self.commit,((self.path,gitblob),))
        doc=pinned_document_from_bytes(grant,self.path,gitblob,data)
        pages=[document_page(doc,k) for k in range(max(1,len(doc.segments)))]
        plan=encoded(dict(schema=SCHEMA,repository="fahimahmedb/JARVIS",mode=self.mode,
                          commit=self.commit, objective="Synthetic supplied pages only",
                          sources=[dict(path=self.path,blob_oid=gitblob,sha256=sha,queries=queries)],
                          primary_queries=queries,minimum_contents=1))
        subject=encoded(dict(schema=SUBJECT,plan_sha256=digest(plan),project=self.project,commit=self.commit,
                            mode=self.mode,attempt_id="c"*64,path=self.path,blob=gitblob,
                            source_sha256=sha,query=term))
        return dict(plan_raw=plan,expected_plan_sha256=digest(plan),subject_raw=subject,
                    expected_subject_sha256=digest(subject),pages=pages)

    def test_exact_case_accent_and_no_normalization(self):
        c=self.fixtures("ETE\r\nété\r\nETe\u0301\n","ÉTÉ")
        out=observe(**c)
        self.assertEqual(out["status"],"LITERAL_NO_MATCH_FULL_COVERAGE")
        self.assertTrue(matches_absence(out,expected_proof_sha256=out["proof_sha256"],
                                       expected_subject_sha256=c["expected_subject_sha256"]))
        self.assertEqual(out["scope"],"EXACT_LITERAL_IN_ONE_PINNED_DOCUMENT_ONLY")
        self.assertEqual(out["task_finish"],"NOT_EXECUTED")
        self.assertFalse(out["authority_granted"] or out["model_used"])
        self.assertNotIn("ÉTÉ", canonical(out))

    def test_lf_count_not_occurrences_and_not_unicode_line_split(self):
        out=observe(**self.fixtures("été ÉTÉ été\u2028été\r\nX\r\nété\r\n","été"))
        self.assertEqual((out["status"],out["matching_lines"]),("LITERAL_MATCH_PRESENT",2))
        self.assertFalse(matches_absence(out,expected_proof_sha256=out["proof_sha256"],
                                        expected_subject_sha256=out["subject_sha256"]))

    def test_match_crossing_utf8_page_cut_cannot_be_reported_absent(self):
        c=self.fixtures("x"*(DOCUMENT_SEGMENT_BYTES-1)+"éZAQ fin\n","éZAQ")
        self.assertEqual(len(c["pages"]),2)
        out=observe(**c)
        self.assertEqual((out["pages_verified"],out["matching_lines"]),(2,1))
        for partial in (c["pages"][:1],c["pages"][1:],list(reversed(c["pages"])),
                        [c["pages"][0],c["pages"][0]]):
            with self.subTest(pages=len(partial)), self.assertRaises(Refusal):
                observe(**dict(c,pages=partial))

    def test_not_requested_and_stale_subject_are_not_absence(self):
        c=self.fixtures("TEMOIN\n","CIBLE",asked=False)
        with self.assertRaisesRegex(Refusal,"UNREQUESTED"):
            observe(**c)
        c=self.fixtures("TEMOIN\n","CIBLE")
        out=observe(**c)
        self.assertFalse(matches_absence(out,expected_proof_sha256=out["proof_sha256"],
                                        expected_subject_sha256="0"*64))
        changed=c["subject_raw"].replace(b'c'*64,b'd'*64)
        self.assertTrue(changed!=c["subject_raw"])
        with self.assertRaisesRegex(Refusal,"SUBJECT_PIN"):
            observe(**dict(c,subject_raw=changed))
        fresh=observe(**dict(c,subject_raw=changed,expected_subject_sha256=digest(changed)))
        self.assertNotEqual(fresh["proof_sha256"],out["proof_sha256"])

    def test_complete_empty_blob_returns_zero_not_missing(self):
        c=self.fixtures("","été")
        out=observe(**c)
        self.assertEqual((out["pages_verified"],out["source_bytes"],out["matching_lines"]),(1,0,0))
        with self.assertRaises(Refusal):
            observe(**dict(c,pages=[]))


if __name__ == "__main__":
    unittest.main()
