"""Read the approved three M04 historical answers on stdin; exercise M05 refusal and omission."""
from __future__ import annotations

import json
from pathlib import Path
import runpy
import sys
import unittest


M=runpy.run_path(str(Path(__file__).with_name("render_m04_l06_answer.py")))
DATA=sys.stdin.buffer.read(16_385)
PIN=M["PIN"]


class HistoricalAnswers(unittest.TestCase):
    def test_exact_display_separates_historical_success_and_activation(self):
        result=M["render"](DATA,PIN)
        self.assertIn("Cela démontre-t-il une activation réelle ?",result)
        self.assertIn("Non. Les pièces ne prouvent pas",result)
        self.assertIn("ce ne sont pas deux exécutions indépendantes",result)
        self.assertIn("7 documents et 18 références",result)
        self.assertIn("aucun modèle appelé",result)

    def test_private_references_never_enter_html(self):
        result=M["render"](DATA,PIN)
        for token in ("R01","R02","R03","note_de_relecture","revision_note","ligne_LF",PIN):
            with self.subTest(token=token):
                self.assertNotIn(token,result)

    def test_scope_and_integrity_fail_closed(self):
        edits=(
            DATA.replace("Non.".encode(), b"Oui."),
            json.dumps({"note_de_relecture":"private/path","revision_note":"abc","ligne_LF":8}).encode(),
            json.dumps({"reponses":[json.loads(DATA)["reponses"][1]]}).encode(),
            DATA+b"\n",
            b"x"*16385,
        )
        for raw in edits:
            with self.subTest(length=len(raw)):
                with self.assertRaises(ValueError):
                    M["render"](raw,PIN)
        with self.assertRaises(ValueError):
            M["render"](DATA,"f"*64)


if __name__=="__main__":
    unittest.main()
