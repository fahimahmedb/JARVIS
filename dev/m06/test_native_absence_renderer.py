"""M06 independent local smoke: M03 negative receipt + M05 suppression.

Use standard synthetic M03 fixture with M05 renderers at the documented pins.
No WebKit, iPhone, service or model is launched here.
"""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from dev.m05 import render_m03_literal_absence as view
from jarvis.core import Store, canonical
from jarvis.document_service import _Attempt, _NEGATIVE_EVENT
from tools import m03_document_cycle_dev as cycle


class NegativeRenderer(unittest.TestCase):
    def test_exact_published_history_html(self):
        raw=Path("reference-negative-receipt.json").read_bytes()
        expected=Path("reference-negative-preview.html").read_bytes()
        html=view.render(raw,"history",view.PIN)
        self.assertEqual(html.encode("utf-8"),expected)
        self.assertIn("Aucune occurrence",html)
        self.assertIn("data-literal-counts",html)
        proof=json.loads(raw)["observation"]
        for key in ("task_id","attempt_id","report_sha256","origin_sha256"):
            self.assertNotIn(proof[key],html)

    def test_m03_stop_signal_hides_previous_history(self):
        with tempfile.TemporaryDirectory() as work:
            s=cycle.Scenario(Path(work))
            try:
                term="not-present-in-this-DEV-fixture"
                s.auth=s.authorize(queries={p:[term] for p in (cycle.A,cycle.B,cycle.C)})
                saved=_Attempt.check_release
                def halt(attempt,**kwargs):
                    with Store(s.db,s.cache) as second:
                        second.stop(project="alpha")
                    return saved(attempt,**kwargs)
                with patch.object(_Attempt,"check_release",halt):
                    result=s.call()
                self.assertEqual(s.events().count(_NEGATIVE_EVENT),1)
                self.assertTrue(s.store.status()["projects"][0]["stopped"])
                self.assertEqual(result["document_observation"]["status"],"DEV_NEGATIVE_WITHHELD")
                # The renderer must hide regardless of an older retained display value.
                result["unused_historical_receipt"]=json.loads(Path("reference-negative-receipt.json").read_bytes())
                html=view.render(canonical(result).encode(),"withheld")
                self.assertIn("Lecture suspendue",html)
                self.assertNotIn("data-literal-counts",html)
                self.assertNotIn("<details>",html)
                self.assertNotIn(term,html)
                self.assertNotIn(result["unused_historical_receipt"]["observation"]["report_sha256"],html)
            finally:
                s.store.close()


if __name__=="__main__":
    unittest.main()
