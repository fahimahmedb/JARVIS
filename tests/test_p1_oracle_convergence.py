"""P1 convergence checks connecting P0 governance and deploy/conversation modules."""
from __future__ import annotations

from pathlib import Path
import shutil
import sys
import tempfile
import unittest

from tools.check_governance import check_governance
from tests.test_p04_governance import _copy_governance_tree

REPO_ROOT = Path(__file__).resolve().parents[1]
CONV_DIR = REPO_ROOT / "deploy" / "conversation"


class P1OracleConvergenceTests(unittest.TestCase):
    def test_p0_core_parity_with_deployed_copy(self):
        self.assertEqual(
            (REPO_ROOT / "jarvis" / "core.py").read_bytes(),
            (CONV_DIR / "p0_core.py").read_bytes(),
        )

    def test_p1_governance_catches_p0_core_drift_retired_model_and_quant_unit(self):
        with tempfile.TemporaryDirectory(prefix="p1-gov-") as tmp:
            root = Path(tmp)
            _copy_governance_tree(root)
            for rel in (
                "docs/transverse/INCIDENT_RUNBOOKS.md",
                "docs/transverse/CAPABILITIES.json",
                "docs/transverse/QUALIFICATION.md",
            ):
                p = root / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(b"placeholder\n")
            (root / "jarvis").mkdir(parents=True, exist_ok=True)
            shutil.copy2(REPO_ROOT / "jarvis" / "core.py", root / "jarvis" / "core.py")
            conv = root / "deploy" / "conversation"
            conv.mkdir(parents=True, exist_ok=True)
            shutil.copy2(CONV_DIR / "p0_core.py", conv / "p0_core.py")
            shutil.copy2(CONV_DIR / "install", conv / "install")
            shutil.copy2(CONV_DIR / "p0_missions.py", conv / "p0_missions.py")
            errs, _ = check_governance(root)
            self.assertEqual(errs, [], errs)

            # 1. p0_core drift
            (conv / "p0_core.py").write_bytes((conv / "p0_core.py").read_bytes() + b"\n# drift\n")
            errs, _ = check_governance(root)
            self.assertTrue(any("p0_core drift" in e for e in errs), errs)
            shutil.copy2(CONV_DIR / "p0_core.py", conv / "p0_core.py")

            # 2. retired model reference inside deploy/conversation/*.py
            (conv / "bad_probe.py").write_text('X = "gpt-" + "oss-10.2b"\n', encoding="utf-8")
            errs, _ = check_governance(root)
            self.assertTrue(any("bad_probe.py" in e and "retired model reference" in e for e in errs), errs)
            (conv / "bad_probe.py").unlink()

            # 3. Quant dependency generated in deploy/conversation/install
            inst = conv / "install"
            inst.write_text(inst.read_text(encoding="utf-8") + "\nRequires=quant-local-model.service\n", encoding="utf-8")
            errs, _ = check_governance(root)
            self.assertTrue(any("deploy/conversation/install" in e and "Quant" in e for e in errs), errs)

    def test_p1_readonly_git_mission_core_and_verifier_against_real_repo(self):
        sys.path.insert(0, str(CONV_DIR))
        try:
            import p0_missions as pm

            reader = pm.ReadOnlyGitProject(REPO_ROOT, "jarvis")
            self.assertEqual(len(reader.commit), 40)
            listing = reader.tree("docs/oracle")
            self.assertGreater(listing["total_admissible"], 0)
            doc = reader.read("ROADMAP.md", start_line=1, max_lines=35)
            self.assertIn("M05", doc["text"])
            self.assertIn("M06", doc["text"])
            # Inspect the pinned blob independently: the verifier attests the
            # exact line and byte range, not the truth of a paraphrased claim.
            import subprocess
            raw = subprocess.check_output(
                ["git", "--no-replace-objects", "-C", str(REPO_ROOT), "show",
                 reader.commit + ":ROADMAP.md"]
            )
            expected_line = ("| M06 | Extension multi-projets et recette (L06–L12) | "
                             "intégrations au cas par cas, amélioration utile, restauration/endurance et recette OWNER |")
            line_bytes = expected_line.encode("utf-8")
            lines = raw.split(b"\n")
            positions = [i for i, line in enumerate(lines) if line == line_bytes]
            self.assertEqual(len(positions), 1)
            i = positions[0]
            start = sum(len(part) + 1 for part in lines[:i])
            synthesis = {
                "observed_facts": [{"claim": expected_line, "citations": [1]}],
                "unknowns": ["La recette a-t-elle eu lieu en service ?"],
                "risks": [],
                "recommendation": "",
            }
            question = "Quel est le statut de M06 ?"
            v_ok = pm.verify_synthesis(synthesis, [doc], question)
            self.assertEqual(v_ok["verdict"], "SOURCE_EXCERPTS_MATCHED", v_ok)
            self.assertEqual(v_ok["claims"], [{
                "text": expected_line,
                "witnesses": [{"source_number": 1, "line": i + 1, "start_byte": start,
                               "end_byte": start + len(line_bytes)}],
            }])
            v_paraphrase = pm.verify_synthesis(
                {**synthesis, "observed_facts": [{
                    "claim": "M06 exige une recette multi-projets et une endurance.",
                    "citations": [1],
                }]},
                [doc], question,
            )
            self.assertEqual(v_paraphrase["verdict"], "REJECTED_BY_VERIFIER", v_paraphrase)
            self.assertIn("CLAIM_NOT_IN_CITED_EXCERPT", {x["code"] for x in v_paraphrase["issues"]})
            v_bad = pm.verify_synthesis(
                {
                    "observed_facts": [
                        {"claim": "M06 est clôturé.", "citations": [1]}
                    ],
                    "unknowns": [],
                    "risks": [],
                    "recommendation": "Réactiver Quant.",
                },
                [doc],
                "Peut-on clôturer M06 ?",
            )
            self.assertEqual(v_bad["verdict"], "REJECTED_BY_VERIFIER", v_bad)
        finally:
            if str(CONV_DIR) in sys.path:
                sys.path.remove(str(CONV_DIR))


if __name__ == "__main__":
    unittest.main()
