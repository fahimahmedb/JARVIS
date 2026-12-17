"""Test the M05 offline dossier against the six authored HTML blobs on stdin."""
from __future__ import annotations

import json
from pathlib import Path
import re
import runpy
import sys
import unittest


M=runpy.run_path(str(Path(__file__).with_name("render_mobile_dossier.py")))
DATA=json.loads(sys.stdin.buffer.read(197633).decode("utf-8"))


class Dossier(unittest.TestCase):
    def test_exact_navigation_and_headings(self):
        html=M["render"](DATA)
        self.assertEqual(html.count("<h1>"),1)
        self.assertEqual(html.count("<section id="),6)
        self.assertEqual(html.count("<summary>"),7)
        self.assertEqual(set(re.findall(r'href="([^"]+)"',html)),{"#presence","#reprise","#remise","#copies","#absence","#relecture","#sommaire"})
        for key in ("presence","reprise","remise","copies","absence","relecture"):
            self.assertIn(f'<section id="{key}" aria-labelledby="{key}-heading"',html)
            self.assertIn(f'<h2 id="{key}-heading">',html)

    def test_scope_and_private_mode_do_not_leak(self):
        html=M["render"](DATA)
        for word in ("R01","R02","R03","note_de_relecture","revision_note","ligne_LF","<script","<iframe"):
            self.assertNotIn(word,html)
        for word in ("pas un état en direct","Remise documentaire relue","Demande jamais commencée","Aucun rejeu n’a eu lieu","0 ligne correspondante","Aucune occurrence dans les recherches couvertes","Brief du lot 06","État actuel non vérifié"):
            self.assertIn(word,html)

    def test_incomplete_swapped_or_changed_views_fail(self):
        bad=dict(DATA); del bad["copies"]
        swapped=dict(DATA,copies=DATA["presence"])
        changed=dict(DATA,remise=DATA["remise"]+"\n")
        for pages in (bad,swapped,changed,dict(DATA,unexpected=DATA["copies"])):
            with self.assertRaises(ValueError):
                M["render"](pages)


if __name__=="__main__":
    unittest.main()
