"""M05 archive view on the actual local M03/M06 quarantine fixture."""
from copy import deepcopy
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from dev.m05 import render_recovery as view
from dev.m06.recover_example import _capture
from jarvis.core import Store
from jarvis.model import strict_json


class Page(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.cards = []
        self.pending = False
        self.tags = []
        self.refs = []
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.refs.extend(v for k, v in attrs if k in {"href","src"})
        if tag=="article":
            self.pending=True
            self.cards.append([])

    def handle_data(self, data):
        if self.pending:
            self.cards[-1].append(data)

    def handle_endtag(self, tag):
        if tag=="article":
            self.pending=False


class Recovery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.case=view.example()

    def test_receipt_only_missing_and_stop_never_replay_the_old_counts(self):
        page=Page(view.render_recovery(self.case))
        self.assertEqual(len(page.cards),4)
        head,*other=page.cards
        self.assertIn("Copie et pièces vérifiées",head)
        for label,n in zip(view._TERMS,(4,3,0,7),strict=True):
            self.assertIn(label,head)
            self.assertIn(f"{n} sur 7",head)
        for card,expected in zip(other,("Identité de l’archive vérifiée","Comparaison refusée",
                                         "Lecture refusée sous STOP"),strict=True):
            self.assertIn(expected,card)
            self.assertFalse(any("sur 7" in s or "L06=" in s for s in card))
        self.assertFalse({"script","form","button","a","iframe","input"} & set(page.tags))
        self.assertEqual(page.refs,[])
        self.assertNotIn("ETAT.md",view.render_recovery(self.case))

    def test_renderer_refuses_fake_authority_and_counts_on_held_card(self):
        for slot, update in [(0,{"resume_allowed":True}),
                             (1,{"references":{}}), (2,{"findings":self.case["cards"][0]["findings"]}),
                             (0,{"effect_confirmed":True}), (0,{"replay_allowed":True}),
                             (0,{"authority_granted":True})]:
            with self.subTest(slot=slot,update=update), self.assertRaisesRegex(ValueError,"^M05_RECOVERY_VIEW_UNAVAILABLE$"):
                candidate=deepcopy(self.case)
                candidate["cards"][slot].update(update)
                view.render_recovery(candidate)

    def test_authority_drift_after_verified_brief_removes_its_counts(self):
        with TemporaryDirectory(prefix="m05-before-display-") as target:
            path=Path(target)/"copy.sqlite"
            with TemporaryDirectory(prefix="m05-origin-") as work:
                anchor,retained,_ = _capture(Path(work),path)
            selected=(anchor["project"],anchor["task_id"])
            flipped=False

            def current(project,task):
                self.assertEqual((project,task),selected)
                return dict(anchor,quarantined=True,stop=False,authority_current=not flipped,
                            lease_invalidated=True,post_snapshot_effects="RECONCILED")

            def parse(raw):
                nonlocal flipped
                value=strict_json(raw)
                if isinstance(value,dict) and "findings" in value:
                    flipped=True
                return value

            before=path.read_bytes()
            with Store(path,Path(target)/"no-cache") as copy:
                with patch.object(view,"strict_json",side_effect=parse):
                    cleared=view.archive_card(copy,selected=selected,current=current,retained=retained)
                self.assertTrue(flipped)
                self.assertEqual(cleared["state"],"UNKNOWN")
                self.assertEqual(cleared["findings"],[])
                self.assertNotIn("references",cleared)
            self.assertEqual(path.read_bytes(),before)


if __name__=="__main__":
    unittest.main()
