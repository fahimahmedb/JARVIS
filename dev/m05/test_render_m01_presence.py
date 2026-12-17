"""Check approved M01 historical heartbeat receipt on stdin, not a live worker."""
from __future__ import annotations

from pathlib import Path
import runpy
import sys
import unittest


M=runpy.run_path(str(Path(__file__).with_name("render_m01_presence.py")))
DATA=sys.stdin.buffer.read(16_385)
PIN=M["PIN"]


class Presence(unittest.TestCase):
    def test_worker_count_is_not_task_delivery(self):
        for stage,count in (("before_receipt",0),("after_receipt",1)):
            with self.subTest(stage=stage):
                html=M["render"](DATA,PIN,stage)
                self.assertIn(f'data-local="{count}"',html)
                self.assertIn("Reprise d’une tâche</dt><dd>Non démontrée",html)
                self.assertIn("Remise sur iPhone</dt><dd>Non démontrée",html)
                self.assertIn("pas un état en direct",html)
                self.assertNotIn("request_id",html)

    def test_stopped_and_unknown_not_active(self):
        for stage,title in (("after_stop","Arrêt observé après STOP"),("unknown","Signal de présence non confirmé")):
            with self.subTest(stage=stage):
                html=M["render"](DATA,PIN,stage)
                self.assertIn(f"<h1>{title}</h1>",html)
                self.assertNotIn('data-local=',html)
                self.assertNotIn("Processus observé",html)
                self.assertIn("Remise sur iPhone</dt><dd>Non démontrée",html)

    def test_reject_changed_receipt_or_live_claim(self):
        for raw in (DATA+b"\n",DATA.replace(b'"NOT_ESTABLISHED"',b'"LIVE"'), b'{"scope":"active"}'):
            with self.subTest(bytes=len(raw)):
                with self.assertRaises(ValueError):
                    M["render"](raw,PIN,"before_receipt")
        with self.assertRaises(ValueError):
            M["render"](DATA,"c"*64,"before_receipt")
        with self.assertRaises(ValueError):
            M["render"](DATA,PIN,"current")


if __name__=="__main__":
    unittest.main()
