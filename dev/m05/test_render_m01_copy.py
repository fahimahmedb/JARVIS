"""Run M05 copy tests against the published ordinary-service result on stdin."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import runpy
import sys
import unittest


M=runpy.run_path(str(Path(__file__).with_name("render_m01_copy.py")))
DATA=sys.stdin.buffer.read(65537)
COMMIT="f4c015a33d55eaba33e0dae5d721d2738740f29a"
PIN="e9dafea9d8e1715a98a308988e8a6809bccf50408a447859c7a390d82727f369"


class CopyView(unittest.TestCase):
    def bad(self,raw,commit=COMMIT,pin=PIN):
        with self.assertRaises(ValueError):
            M["render"](raw,commit,pin)

    def test_exact_operational_copy(self):
        html=M["render"](DATA,COMMIT,PIN)
        self.assertIn("Recherches sur deux documents JARVIS",html)
        self.assertIn("<h2>ROADMAP.md</h2><dl><dt>M03</dt><dd>4 lignes correspondantes",html)
        self.assertIn("<h2>MANDAT.md</h2><dl><dt>M03</dt><dd>0 ligne correspondante",html)
        self.assertIn("Aucun résultat n’est arrivé par le canal privé",html)
        self.assertEqual(html.count("<summary>"),2)

    def test_identity_change(self):
        self.bad(DATA.replace(b'"matching_lines": 4',b'"matching_lines": 5'))
        self.bad(DATA,commit="0"*40)
        self.bad(DATA,pin="a"*64)

    def test_do_not_promote_or_conflate(self):
        orig=json.loads(DATA)
        impostors=[]
        for k,v in (("runtime_producer","ADMITTED"),("external_effects",1),("oracle_writes",1),
                    ("oracle_writes",False),("mode","LIVE")):
            impostors.append(dict(orig,**{k:v}))
        for label in ("duplicate", "changed_query", "bool_count", "reordered"):
            doc=json.loads(DATA)
            if label=="duplicate":
                doc["results"][1]["task_id"]=doc["results"][0]["task_id"]
            elif label=="changed_query":
                doc["results"][1]["queries"][0]["query"]="INT01"
            elif label=="bool_count":
                doc["results"][1]["queries"][0]["matching_lines"]=False
            else:
                doc["results"].reverse()
            impostors.append(doc)
        for obj in impostors:
            b=json.dumps(obj,ensure_ascii=False).encode("utf-8")
            self.bad(b,pin=hashlib.sha256(b).hexdigest())


if __name__=="__main__":
    unittest.main()
