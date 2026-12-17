import unittest

from dev.m04.bound_tool_advice import LOG,SFD
from dev.m04.l06_tool_advice import TOOLS
from dev.m04.textual_evidence_cards import HEADINGS,TABLE,records
from jarvis.core import Refusal


def source(*lines):
    return ("\n".join(lines)+"\n").encode()


class RealisticFixtureFormats(unittest.TestCase):
    def test_exact_native_line_numbers_and_closed_block(self):
        body=source(HEADINGS["TEST"],"Run: review_june",
                    "tests/test_l06_doc.py::test_task_verify FAILED","",
                    "Illustration seulement", "tests/test_l06_doc.py::test_task_verify PASSED")
        self.assertEqual(records(LOG,body),[
            (dict(stage="TEST",tool="task.verify",value="FAIL",execution="review_june"),
             dict(source="E03",ligne=3))])

    def test_heading_elsewhere_or_in_a_different_role_is_not_evidence(self):
        actual=source(HEADINGS["TEST"],"Run: review_june",
                      "tests/test_l06_doc.py::test_git_source PASSED","")
        self.assertEqual(records(SFD,actual),[])
        self.assertEqual(records(LOG,b"Exemple de journal:\n"+actual),[])

    def test_did_not_execute_is_not_a_positive_status(self):
        text=source(HEADINGS["TEST"],"Run: review_june",
                    "tests/test_l06_doc.py::test_git_source SKIPPED","")
        with self.assertRaises(Refusal):
            records(LOG,text)

    def test_only_the_known_requirement_is_called_specified(self):
        body=source(HEADINGS["PLAN"],*TABLE,f"| `git.source` | {TOOLS['git.source'][0]} |","")
        self.assertEqual(records(SFD,body)[0][0]["stage"],"PLAN")
        with self.assertRaises(Refusal):
            records(SFD,source(HEADINGS["PLAN"],*TABLE,"| `git.source` | Non requis. |",""))

    def test_truncated_block_refuses(self):
        raw=source(HEADINGS["TEST"],"Run: review_june",
                   "tests/test_l06_doc.py::test_git_source PASSED").rstrip(b"\n")
        with self.assertRaises(Refusal):
            records(LOG,raw)


if __name__=="__main__":
    unittest.main()
