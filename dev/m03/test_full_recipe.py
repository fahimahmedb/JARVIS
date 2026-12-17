"""Tests for the pinned DEV recipe; no external repository or real dossier."""
import os
from pathlib import Path
import shutil
import tempfile
import unittest

from dev.m03.full_recipe import local_git_blob, object_digest, run, Rejection
from dev.m04.owner_scenario import _run_git


class Recipe(unittest.TestCase):
    def test_exact_blob_from_local_commit_not_working_file(self):
        with tempfile.TemporaryDirectory() as work:
            repo=Path(work)
            _run_git(repo,"init","-q","-b","main")
            (repo/"foo").write_bytes(b"synthetic object\n")
            _run_git(repo,"add","foo")
            _run_git(repo,"commit","-qm","fixture")
            ref=_run_git(repo,"rev-parse","HEAD")
            (repo/"foo").write_bytes(b"another working copy")
            blob=local_git_blob(repo,dict(ref=ref,path="foo"))
            self.assertEqual(blob,b"synthetic object\n")
            self.assertEqual(object_digest(blob),_run_git(repo,"rev-parse","HEAD:foo"))
            with self.assertRaisesRegex(Rejection,"PINNED_GIT_OBJECT_MISSING"):
                local_git_blob(repo,dict(ref="0"*40,path="foo"))

    @unittest.skipUnless(os.getenv("JARVIS_M03_COMPOSITION_INPUT"), "exact assembly not supplied")
    def test_exact_assembled_runtime_end_to_end(self):
        receipt,html=run(assembly=os.environ["JARVIS_M03_COMPOSITION_INPUT"])
        self.assertEqual(receipt["sole_queue_receipt"],1)
        self.assertEqual(receipt["native_queue_attempts"],1)
        self.assertEqual(receipt["replayed"],0)
        self.assertEqual(receipt["previous_attempt"],"QUARANTINED_AND_NOT_REPLAYED")
        self.assertTrue(receipt["source_removed_before_readback"])
        self.assertFalse(receipt["real_documents_read"] or receipt["production_qualified"]
                         or receipt["checked_on_ios"] or receipt["model_used"])
        self.assertIn(b"</html>",html)
        self.assertTrue(receipt["previous_macos_webkit_exact_bytes"])
        self.assertEqual(receipt["previous_macos_webkit_widths"],[320,393,430])
        self.assertFalse(receipt["webkit_executed_by_this_command"])

    @unittest.skipUnless(os.getenv("JARVIS_M03_COMPOSITION_INPUT"), "exact assembly not supplied")
    def test_tampered_renderer_refused_before_execution(self):
        with tempfile.TemporaryDirectory() as work:
            folder=Path(work)/"changed"
            shutil.copytree(os.environ["JARVIS_M03_COMPOSITION_INPUT"],folder)
            replacement=folder/"dev/m05/render_m03_delivery.py"
            replacement.write_bytes(replacement.read_bytes()+b"\\n# local edit\n")
            with self.assertRaisesRegex(Rejection, "PINNED_OBJECT_MISMATCH"):
                run(assembly=folder)


if __name__=="__main__":
    unittest.main()
