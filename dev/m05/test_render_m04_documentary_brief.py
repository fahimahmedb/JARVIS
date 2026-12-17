"""Exercise both exact M04 brief variants received as a JSON pair on stdin."""
from __future__ import annotations

import json
from pathlib import Path
import runpy
import sys
import unittest


M=runpy.run_path(str(Path(__file__).with_name("render_m04_documentary_brief.py")))
DATA=json.loads(sys.stdin.buffer.read(65_537).decode("utf-8"))
PIN=M["PIN"]
render=M["render"]


class DocumentaryBrief(unittest.TestCase):
    def test_published_l06_five_states_and_limit(self):
        html=render(DATA["l06"].encode(),"l06",PIN["l06"])
        for status in ("COMPTAGE_HISTORIQUE","PREVU","TEST_ARCHIVE","NON_ETABLI","ACTUALITE_NON_VERIFIEE"):
            self.assertIn(f'data-brief-status="{status}"',html)
        self.assertIn("7 documents et 18 références",html)
        self.assertIn("Ce brief ne vérifie pas ce qui fonctionne aujourd’hui",html)
        self.assertNotIn("SOURCE_NON_FOURNIE",html.split("<body>",1)[1])

    def test_no_note_does_not_invent_test_scope_or_activation(self):
        html=render(DATA["readback"].encode(),"readback",PIN["readback"])
        self.assertEqual(html.count('data-brief-status="SOURCE_NON_FOURNIE"'),3)
        self.assertIn("7 documents et 7 références",html)
        self.assertIn("distinct du lot 06",html)
        self.assertIn("État actuel non vérifié",html)
        self.assertNotIn("tests ciblés réussis",html)
        self.assertNotIn("Note relue",html)

    def test_no_identifiers_or_reference_handles_are_rendered(self):
        for case in DATA:
            html=render(DATA[case].encode(),case,PIN[case])
            for marker in ("R01","R02","R03","Comptages","note_metier_relue","recu_de_lecture","delivery_sha256",PIN[case]):
                self.assertNotIn(marker,html)

    def test_refuse_variant_swap_changed_payload_and_wrong_pin(self):
        for raw,case,pin in ((DATA["l06"],"readback",PIN["l06"]),(DATA["readback"],"l06",PIN["l06"]),
                             (DATA["l06"].replace("PREVU","NON_ETABLI"),"l06",PIN["l06"]),
                             (DATA["l06"],"l06","a"*64)):
            with self.assertRaises(ValueError):
                render(raw.encode(),case,pin)


if __name__=="__main__":
    unittest.main()
