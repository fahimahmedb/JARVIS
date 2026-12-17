"""M05 proof of a readable agenda from the unchanged, local M03 service pass."""
from copy import deepcopy
from functools import partial
from html.parser import HTMLParser
import json
import sys
import unittest
from unittest.mock import patch

from dev.m05 import render_autonomy as view
from jarvis.core import Refusal, canonical, digest
from tools import m03_autonomy_dev as m03


class Page(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.tags = []
        self.refs = []
        self.data = []
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.refs.extend(v for k, v in attrs if k in {"href", "src"})

    def handle_data(self, text):
        self.data.append(text)


class Pass(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = m03.run()  # one real, synthetic Git/SQLite pass
        cls.markup = view.render_batch(cls.report)

    def test_incomplete_pass_is_usable_without_promoting_blocked_work(self):
        page, report = Page(self.markup), self.report
        text = "".join(page.data)
        blocked = report["result"]["steps"][1]
        self.assertIn("4 résultats locaux relus", text)
        self.assertIn("1 demande bloquée", text)
        self.assertIn("Aucun ordre neuf au second passage", text)
        self.assertIn("Aucun résultat affiché pour cette demande", text)
        self.assertEqual(page.tags.count("article"), 5)
        self.assertEqual(text.count("Contrôle local vérifié"), 4)
        self.assertEqual(text.count("Archive du contrôle local"), 4)
        self.assertIn(blocked["task_id"], text)
        self.assertLess(text.index("3. Opérations"), text.index("4. Analyse"))
        self.assertLess(text.index("2. Intégration"), text.index("5. Intégration"))
        self.assertNotIn("DONE_VERIFIED", text)
        self.assertNotIn("confirmed in annex", text)
        self.assertNotIn("brief-50.txt", text)
        self.assertEqual(page.refs, [])
        self.assertFalse({"script", "iframe", "a", "img", "form", "button"} & set(page.tags))
        self.assertIn(digest(canonical(report).encode("utf-8")), text)

    def test_contrasting_all_five_still_only_a_synthetic_result(self):
        with patch.object(m03, "Scenario", partial(m03.Scenario, missing_evidence=False)):
            opposite = m03.run()
        page = Page(view.render_batch(opposite))
        text = "".join(page.data)
        self.assertIn("5 résultats locaux relus", text)
        self.assertIn("0 demande bloquée", text)
        self.assertNotIn("aucun résultat affiché", text.lower())
        self.assertIn("Cet essai ne qualifie aucun projet réel", text)

    def test_drift_partial_resume_and_invalid_lineage_are_refused(self):
        choices = [
            lambda r: r["result"].update(unattempted=1, boundary="YIELD"),
            lambda r: r["result"].update(boundary="STOP"),
            lambda r: r.update(real_service=True),
            lambda r: r["result"].update(authority_granted=True),
            lambda r: r["result"].update(live_mission_finish="EXECUTED"),
            lambda r: r.update(verified_after_reopen=5, review_count=5),
            lambda r: r.update(same_process_second_poll_steps=1),
            lambda r: r.update(receipt_count=True),
            lambda r: r["result"]["steps"][0].update(project="external"),
            lambda r: r["result"]["steps"][4].update(previous_turn=3),
            lambda r: r["result"]["steps"][1].update(archive_sha256="a"*64),
            lambda r: r["result"]["steps"][1].update(task_id=r["result"]["steps"][0]["task_id"]),
            lambda r: r["result"]["steps"][2].update(review_sha256=r["result"]["steps"][0]["review_sha256"]),
            lambda r: r["result"]["steps"][2].update(findings={"MET": True, "BELOW": 1, "UNKNOWN": 0}),
            lambda r: r["result"]["steps"][3].update(observation="LIVE"),
        ]
        for n, change in enumerate(choices):
            with self.subTest(n=n), self.assertRaisesRegex(Refusal, "^AUTONOMY_VIEW_UNAVAILABLE$"):
                changed = deepcopy(self.report)
                change(changed)
                view.render_batch(changed)

    def test_cli_writes_both_outputs_of_one_run_and_only_that_run(self):
        from io import BytesIO
        from types import SimpleNamespace
        stream = BytesIO()
        with patch.object(view, "run", return_value=self.report) as run, \
                patch.object(view.sys, "argv", ["render_autonomy", "--bundle"]), \
                patch.object(view.sys, "stdout", SimpleNamespace(buffer=stream)):
            view.main()
        run.assert_called_once_with()
        case = json.loads(stream.getvalue())
        self.assertEqual(case["format"], "M05_SYNTHETIC_PASS_ONLY/1")
        self.assertEqual(case["report"], self.report)
        self.assertEqual(case["html"], self.markup)
        self.assertEqual(case["report_sha256"], digest(canonical(self.report).encode("utf-8")))
        self.assertEqual(case["html_sha256"], digest(self.markup.encode("utf-8")))


if __name__ == "__main__":
    unittest.main()
