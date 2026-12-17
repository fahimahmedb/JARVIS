"""Run/check the DEV M03 status boundary with the published synthetic receipt on stdin.

With --emit, generate the WebKit test bundle instead of running assertions.
All status envelopes here are synthetic; only the enclosed receipt is M03-origin.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import runpy
import sys
import unittest


M = runpy.run_path(str(Path(__file__).with_name("render_m03_status.py")))
RENDER=M["render"]
PACKET=json.loads(sys.stdin.buffer.read(65_537).decode("utf-8"))
REQUEST="D04-synthetic-readback"
BIND=dict(attempt=1,plan_sha256="4872af8202d3fc1087c1aaa30dca04946c3be05a3bb7f5efb9ed88b925e362aa",
          delivery_sha256="ce5cd449229cfce6b68440746b1ef39cd0d4a3607ee536a1eb0cf14210da60c7")
EXPECT={
    "remise": ("DELIVERED", False, 4, 4, REQUEST, 1, "Remise documentaire relue", None),
    "attente": ("READ_REGISTERED_NO_RESULT", False, 4, 4, REQUEST, 1, "Aucun résultat disponible", "READ_REGISTERED_NO_RESULT"),
    "stop": ("DELIVERED", True, 5, 5, REQUEST, 1, "Lecture suspendue", "STOPPED"),
    "perime": ("DELIVERED", False, 4, 5, REQUEST, 1, "État trop ancien", "STALE"),
    "interruption": ("INTERRUPTED_NO_RESULT", False, 4, 4, REQUEST, 1, "Lecture interrompue", "INTERRUPTED_NO_RESULT"),
    "preuve_refusee": ("DELIVERED", False, 6, 6, REQUEST, 2, "Remise à vérifier", "RECEIPT_REQUIRED"),
    "demande_inconnue": ("DELIVERED", False, 6, 6, "D04-neighbor", 1, "Résultat non confirmé", "UNCONFIRMED"),
    "non_admise": ("NOT_ADMITTED", False, 6, 6, REQUEST, 0, "Demande pas encore admise", "NOT_ADMITTED"),
}


def snapshot(status, stopped, epoch, request, attempts):
    return dict(status=status,stopped=stopped,stop_epoch=epoch,request_id=request,attempts=attempts)


def build(r):
    status, stopped, epoch, minimum, request, attempts, _, _=r
    envelope=dict(snapshot=snapshot(status,stopped,epoch,request,attempts),receipt=PACKET)
    return RENDER(envelope, REQUEST, minimum, BIND)


class Boundary(unittest.TestCase):
    def test_only_positive_case_shows_old_receipt(self):
        for name,row in EXPECT.items():
            with self.subTest(name=name):
                html=build(row)
                self.assertIn(f"<h1>{row[6]}</h1>",html)
                if name=="remise":
                    self.assertIn("<dt>Fichiers</dt><dd>7</dd>",html)
                    self.assertIn("Voir les empreintes",html)
                else:
                    self.assertIn(f'data-state="{row[7]}"',html)
                    self.assertNotIn("<dt>Fichiers</dt>",html)
                    self.assertNotIn("Voir les empreintes",html)
                    self.assertNotIn("ce5cd449229cfce6b",html)
                    self.assertNotIn("D04-neighbor",html)

    def test_caller_binding_mandatory_even_if_fixture_carries_proof(self):
        s=snapshot("DELIVERED",False,4,REQUEST,1)
        for binding in (None, {}, dict(BIND,delivery_sha256="b"*64),dict(BIND,attempt=True)):
            with self.subTest(binding=binding):
                html=RENDER(dict(snapshot=s,receipt=PACKET),REQUEST,4,binding)
                self.assertIn("Remise à vérifier",html)
                self.assertNotIn("Voir les empreintes",html)
        html=RENDER(dict(snapshot=s,receipt=PACKET,binding=BIND),REQUEST,4,None)
        self.assertIn("Résultat non confirmé",html)

    def test_invalid_stop_or_unknown_states_fail_closed(self):
        base=snapshot("DELIVERED",False,4,REQUEST,1)
        for overrides in ({"stopped":1},{"attempts":True},{"stop_epoch":-1},{"status":"READING"},
                          {"status":"DONE"},{"status":["DELIVERED"]},{"attempts":0}):
            with self.subTest(overrides=overrides):
                env=dict(snapshot=dict(base,**overrides),receipt=PACKET)
                html=RENDER(env,REQUEST,4,BIND)
                self.assertIn("Résultat non confirmé",html)
                self.assertNotIn("Voir les empreintes",html)

    def test_stop_invalidated_and_failure_are_not_waiting(self):
        for status,label in (("STOP_INVALIDATED","Tentative arrêtée"),("FAILED_NO_RESULT","Lecture non aboutie")):
            with self.subTest(status=status):
                html=RENDER(dict(snapshot=snapshot(status,False,4,REQUEST,1),receipt=PACKET), REQUEST,4,BIND)
                self.assertIn(label,html)
                self.assertNotIn("Voir les empreintes",html)


if __name__=="__main__":
    if sys.argv[1:]==["--emit"]:
        fixtures={}
        for name,row in EXPECT.items():
            html=build(row)
            raw=html.encode("utf-8")
            blob=hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()
            fixtures[name]=dict(html=html,git_blob=blob)
        print(json.dumps({"schema":"M05-GENERATED-WEBKIT/1","fixtures":fixtures},ensure_ascii=False))
    else:
        unittest.main()
