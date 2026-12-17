"""M05 DEV · use the local clone's four offline entry points and closed failures."""
from __future__ import annotations

import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


HERE=Path(__file__).resolve().parent
REPO=HERE.parent.parent
EXPECTED={
    "mission": ("Lecture documentaire","docs/a.txt","Mission non clôturée"),
    "comparaison": ("Comparaison documentaire","1 à 2 sur 2","0 sur 2"),
    "tournee": ("Passage autonome de cinq demandes","4 résultats locaux relus","1 demande bloquée"),
    "copie": ("Copie et pièces vérifiées","Identité de l’archive vérifiée","Lecture refusée sous STOP"),
}


def preview(repo, *args, isolated=True):
    script=repo/"dev/m05/preview_offline.py"
    options=["-ISB"] if isolated else ["-S","-B"]
    return subprocess.run([sys.executable,*options,str(script),*args],cwd=repo,check=False,
                          stdin=subprocess.DEVNULL,capture_output=True,timeout=100)


class FourViews(unittest.TestCase):
    def test_exact_local_entry_points(self):
        for name, phrases in EXPECTED.items():
            with self.subTest(view=name):
                options=[] if name=="tournee" else ["--vue",name]
                result=preview(REPO,*options)
                self.assertEqual(result.returncode,0,result.stderr.decode())
                self.assertFalse(result.stderr)
                html=result.stdout.decode("utf-8")
                self.assertTrue(html.startswith("<!doctype html>"))
                self.assertTrue(html.endswith("</html>"))
                self.assertIn("ESSAI SYNTHÉTIQUE HORS LIGNE",html)
                self.assertIn("default-src 'none'",html)
                for phrase in phrases:
                    self.assertIn(phrase,html)
                for tag in ("<script","<iframe","<form","<input","<a "):
                    self.assertNotIn(tag,html)
                print("HTML",name,len(result.stdout),hashlib.sha256(result.stdout).hexdigest(),flush=True)

    def test_closed_missing_git_missing_object_changed_manifest_and_wrong_flags(self):
        with tempfile.TemporaryDirectory(prefix="m05-preview-refusals-") as tmp:
            sandbox=Path(tmp).resolve()
            src=sandbox/"dev/m05"
            src.mkdir(parents=True)
            for name in ("preview_offline.py","preview-pins.json"):
                (src/name).write_bytes((HERE/name).read_bytes())
            refuse=preview(sandbox,"--vue","copie")
            self.assertNotEqual(refuse.returncode,0)
            self.assertFalse(refuse.stdout)
            self.assertIn("Clone Git privé complet requis",refuse.stderr.decode())
            subprocess.run(["git","init","-q"],cwd=sandbox,check=True)
            refuse=preview(sandbox,"--vue","copie")
            self.assertNotEqual(refuse.returncode,0)
            self.assertFalse(refuse.stdout)
            self.assertIn("Objet Git local indisponible",refuse.stderr.decode())
            self.assertIn("Aucun téléchargement",refuse.stderr.decode())
            with (src/"preview-pins.json").open("ab") as file:
                file.write(b"\n")
            refuse=preview(sandbox)
            self.assertNotEqual(refuse.returncode,0)
            self.assertFalse(refuse.stdout)
            self.assertIn("Manifeste modifié",refuse.stderr.decode())
            refuse=preview(sandbox,isolated=False)
            self.assertNotEqual(refuse.returncode,0)
            self.assertFalse(refuse.stdout)
            self.assertIn("Utiliser python3 -I -S -B",refuse.stderr.decode())


if __name__=="__main__":
    unittest.main()
