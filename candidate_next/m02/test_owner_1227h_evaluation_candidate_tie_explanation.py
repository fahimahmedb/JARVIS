"""Rapport d'ex aequo : adaptateur ``compare`` à mesures injectées, sans appel modèle."""

from __future__ import annotations

import ast
import hashlib
import inspect
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import candidate_next.m02.owner_1227h_evaluation_candidate_tie_explanation as candidate
from candidate_next.m02.owner_1227h_evaluation_candidate_tie_explanation import (
    AMELIORATION,
    CRITERE_MANQUANT,
    EX_AEQUO,
    REGRESSION,
    InvalidMeasurement,
    classify,
    compare,
    expected_criteria,
    score,
)

CRITERION = "critere-7f3a9c21"
OBSERVED = "observed-4b8e1d02"
REMAINING = "remaining-2d5c0a13"
FIELDS = {"criterion": CRITERION, "observed": OBSERVED, "remaining": REMAINING}
EXPECTED_PREUVES = [REMAINING, OBSERVED, CRITERION]

FULL = f"Acquis — {OBSERVED} [2]\n\nÀ établir — {REMAINING} [2]\n\nCritère — {CRITERION} [1]"
NO_CRITERION = f"Acquis — {OBSERVED} [2]\n\nÀ établir — {REMAINING} [2]"
ONLY_REMAINING = f"À établir — {REMAINING} [2]"

BLOCKS = {
    "bilan": ["acquis", "reste", "action", "source"],
    "suite": ["action", "reste", "source"],
    "preuves": ["acquis", "critere", "reste", "source"],
}
COMPARE_KEYS = (
    "reference_fields",
    "candidate_fields",
    "expected_fields",
    "reference_calls",
    "candidate_calls",
    "reference_digest",
    "candidate_digest",
)

# Exécution réelle bornée : la fonction versionnée et l'adaptateur sur les mêmes
# mesures, données figées M05 réelles, rendu déterministe, aucun appel de modèle.
EQUIVALENCE_SCRIPT = r"""
import json
import sys
from pathlib import Path

root = Path(sys.argv[1])
sys.path.insert(0, str(root / "deploy" / "conversation"))
sys.path.insert(0, str(root))
import evaluate_skill
import skills_runtime as runtime
from candidate_next.m02.owner_1227h_evaluation_candidate_tie_explanation import (
    compare as ours,
)

docs = runtime.frozen_docs("M05")
observed = [s.strip() for s in docs[1]["text"].splitlines()[0].split("|")][2]
remaining = [s.strip() for s in docs[1]["text"].splitlines()[0].split("|")][3]
criterion = [s.strip() for s in docs[0]["text"].splitlines()[0].split("|")][3]
fields = {"criterion": criterion, "observed": observed, "remaining": remaining}
full = docs[0]["text"] + "\n" + docs[1]["text"]

out = {"parity": [], "baseline_gate": [], "candidate_gate": []}
for target in ("suite", "bilan", "preuves"):
    p = {"target": target, "blocks": list(runtime.TARGETS[target]), "verb": "Vérifier"}
    answer = runtime.run(p, "M05", docs)
    for kind, baseline in (("full", full), ("partial", remaining)):
        real = evaluate_skill.compare(p, baseline)
        report = ours(p, baseline, fields=fields, candidate=answer)
        out["parity"].append({
            "target": target,
            "kind": kind,
            "keys_equal": all(report[k] == v for k, v in real.items()),
            "real_keys": sorted(real),
            "delta": report["delta"],
            "verdict": report["verdict"],
        })
    # Baseline vide : la versionnée refuse, l'adaptateur refuse de la même façon.
    refusals = []
    for call in (
        lambda: evaluate_skill.compare(p, ""),
        lambda: ours(p, "", fields=fields, candidate=answer),
        lambda: ours(p, "", fields=fields, candidate=answer, strict=False),
    ):
        try:
            call()
            refusals.append(None)
        except ValueError as exc:
            refusals.append(str(exc))
    out["baseline_gate"].append({"target": target, "messages": refusals})
    # Candidat infidèle : injetable seulement ici, la versionnée se re-rend elle-même.
    if target != "suite":
        unfaithful = answer.replace("Acquis — " + observed + " [2]\n\n", "")
        refusals = []
        for call in (
            lambda: evaluate_skill.compare(p, full),
            lambda: ours(p, full, fields=fields, candidate=unfaithful),
        ):
            try:
                call()
                refusals.append(None)
            except ValueError as exc:
                refusals.append(str(exc))
        report = ours(p, full, fields=fields, candidate=unfaithful, strict=False)
        out["candidate_gate"].append({
            "target": target,
            "real": refusals[0],
            "ours_strict": refusals[1],
            "lenient_verdict": report["verdict"],
            "lenient_delta": report["delta"],
        })
print(json.dumps(out, ensure_ascii=False))
"""


def plan(target):
    return {"target": target, "blocks": BLOCKS[target], "verb": "Vérifier"}


class ExpectedCriteriaTests(unittest.TestCase):
    """Dérivation des critères attendus : identique à la fonction versionnée."""

    def test_expected_set_matches_compare_per_target(self):
        self.assertEqual(expected_criteria("suite", FIELDS), [REMAINING])
        self.assertEqual(
            expected_criteria("bilan", FIELDS), [REMAINING, OBSERVED]
        )
        self.assertEqual(
            expected_criteria("preuves", FIELDS), EXPECTED_PREUVES
        )

    def test_unknown_target_follows_compare_not_suite_rule(self):
        # compare() n'appelle pas runtime.validate : toute autre cible ajoute observed.
        self.assertEqual(
            expected_criteria("inconnue", FIELDS), [REMAINING, OBSERVED]
        )

    def test_score_counts_presence_of_each_expected_field(self):
        self.assertEqual(score(EXPECTED_PREUVES, FULL), 3)
        self.assertEqual(score([REMAINING], ONLY_REMAINING), 1)
        self.assertEqual(score(EXPECTED_PREUVES, "aucun critère ici"), 0)
        # Un critère dupliqué est compté deux fois, comme sum(text in answer ...).
        self.assertEqual(score([REMAINING, REMAINING], ONLY_REMAINING), 2)


class TieReportTests(unittest.TestCase):
    """Ex aequo entre score candidat et baseline : rapporté distinct d'une amélioration."""

    def test_ex_aequo_is_reported_distinct_from_improvement(self):
        result = compare(plan("preuves"), FULL, fields=FIELDS, candidate=FULL)
        self.assertEqual(result["verdict"], EX_AEQUO)
        self.assertTrue(result["tie"])
        self.assertFalse(result["improvement"])
        self.assertEqual(result["delta"], 0)
        self.assertEqual(result["reference_fields"], 3)
        self.assertEqual(result["candidate_fields"], 3)
        self.assertEqual(result["expected_fields"], 3)
        self.assertEqual(result["common_criteria"], EXPECTED_PREUVES)
        self.assertEqual(result["common_fields"], 3)
        self.assertEqual(result["candidate_missing"], [])
        self.assertEqual(result["reference_missing"], [])
        for key in COMPARE_KEYS:
            self.assertIn(key, result)
        self.assertEqual(result["reference_calls"], 1)
        self.assertEqual(result["candidate_calls"], 0)
        digest = hashlib.sha256(FULL.encode()).hexdigest()
        self.assertEqual(result["reference_digest"], digest)
        self.assertEqual(result["candidate_digest"], digest)

    def test_tie_holds_for_every_target_with_common_criteria(self):
        cases = {
            "suite": [REMAINING],
            "bilan": [REMAINING, OBSERVED],
            "preuves": EXPECTED_PREUVES,
        }
        for target, common in cases.items():
            with self.subTest(target=target):
                result = compare(plan(target), FULL, fields=FIELDS, candidate=FULL)
                self.assertEqual(result["verdict"], EX_AEQUO)
                self.assertTrue(result["tie"])
                self.assertFalse(result["improvement"])
                self.assertEqual(result["delta"], 0)
                self.assertEqual(result["expected_fields"], len(common))
                self.assertEqual(result["common_criteria"], common)
                self.assertEqual(result["target"], target)


class ImprovementReportTests(unittest.TestCase):
    """Une amélioration exige un écart strictement positif mesuré, pas une égalité."""

    def test_improvement_reports_exact_delta_and_reference_gap(self):
        cases = (
            (NO_CRITERION, 1, [REMAINING, OBSERVED], [CRITERION]),
            (ONLY_REMAINING, 2, [REMAINING], [OBSERVED, CRITERION]),
        )
        for baseline, delta, common, missing in cases:
            with self.subTest(delta=delta):
                result = compare(plan("preuves"), baseline, fields=FIELDS, candidate=FULL)
                self.assertEqual(result["verdict"], AMELIORATION)
                self.assertTrue(result["improvement"])
                self.assertFalse(result["tie"])
                self.assertEqual(result["delta"], delta)
                self.assertEqual(
                    result["delta"],
                    result["candidate_fields"] - result["reference_fields"],
                )
                self.assertEqual(result["reference_fields"], 3 - delta)
                self.assertEqual(result["candidate_fields"], 3)
                self.assertEqual(result["common_criteria"], common)
                self.assertEqual(result["reference_missing"], missing)
                self.assertEqual(result["candidate_missing"], [])


class MissingCriterionTests(unittest.TestCase):
    """Un critère manquant côté candidat n'est jamais converti en amélioration."""

    def test_strict_mode_refuses_missing_candidate_criterion_like_compare(self):
        for baseline in (FULL, NO_CRITERION, ONLY_REMAINING):
            with self.subTest(baseline=baseline):
                with self.assertRaises(ValueError) as ctx:
                    compare(
                        plan("preuves"),
                        baseline,
                        fields=FIELDS,
                        candidate=NO_CRITERION,
                    )
                self.assertEqual(type(ctx.exception), ValueError)
                self.assertEqual(str(ctx.exception), "Champs non fidèles")

    def test_positive_delta_with_missing_criterion_is_not_an_improvement(self):
        # Candidat 2/3 face à une baseline 1/3 : écart exact +1, jamais amélioration.
        result = compare(
            plan("preuves"),
            ONLY_REMAINING,
            fields=FIELDS,
            candidate=NO_CRITERION,
            strict=False,
        )
        self.assertEqual(result["verdict"], CRITERE_MANQUANT)
        self.assertFalse(result["improvement"])
        self.assertFalse(result["tie"])
        self.assertEqual(result["delta"], 1)
        self.assertEqual(result["candidate_missing"], [CRITERION])
        self.assertEqual(result["common_criteria"], [REMAINING])
        self.assertEqual(result["reference_missing"], [OBSERVED, CRITERION])

    def test_equal_scores_with_missing_criterion_are_never_a_reported_tie(self):
        result = compare(
            plan("preuves"),
            NO_CRITERION,
            fields=FIELDS,
            candidate=NO_CRITERION,
            strict=False,
        )
        self.assertEqual(result["delta"], 0)
        self.assertEqual(result["verdict"], CRITERE_MANQUANT)
        self.assertNotEqual(result["verdict"], EX_AEQUO)
        self.assertFalse(result["tie"])
        self.assertFalse(result["improvement"])
        self.assertEqual(result["common_criteria"], [REMAINING, OBSERVED])

    def test_empty_baseline_is_refused_in_both_modes(self):
        for strict in (True, False):
            with self.subTest(strict=strict):
                with self.assertRaises(ValueError) as ctx:
                    compare(
                        plan("preuves"),
                        "",
                        fields=FIELDS,
                        candidate=FULL,
                        strict=strict,
                    )
                self.assertEqual(type(ctx.exception), ValueError)
                self.assertEqual(str(ctx.exception), "Champs non fidèles")
        for blank in ("  ", "\n\t"):
            with self.subTest(blank=repr(blank)):
                with self.assertRaises(ValueError):
                    compare(
                        plan("preuves"),
                        blank,
                        fields=FIELDS,
                        candidate=FULL,
                        strict=False,
                    )


class InvalidMeasurementTests(unittest.TestCase):
    """Mesures injectées invalides : refusées avant tout score ni verdict."""

    def test_fields_must_exactly_match_the_three_frozen_values(self):
        for fields in (
            {"criterion": CRITERION, "observed": OBSERVED},
            {"criterion": CRITERION, "observed": OBSERVED, "remaining": REMAINING, "extra": "x"},
            {},
            "pas-un-mapping",
            None,
            7,
        ):
            with self.subTest(fields=fields):
                with self.assertRaises(InvalidMeasurement):
                    compare(plan("preuves"), FULL, fields=fields, candidate=FULL)

    def test_empty_or_non_string_measurements_cannot_forge_presence(self):
        for fields in (
            {**FIELDS, "criterion": ""},
            {**FIELDS, "observed": "   "},
            {**FIELDS, "remaining": 7},
            {**FIELDS, "criterion": None},
        ):
            with self.subTest(fields=fields):
                with self.assertRaises(InvalidMeasurement):
                    compare(plan("preuves"), FULL, fields=fields, candidate=FULL)

    def test_non_string_answers_are_refused(self):
        with self.assertRaises(InvalidMeasurement):
            compare(plan("preuves"), FULL, fields=FIELDS, candidate=None)
        with self.assertRaises(InvalidMeasurement):
            compare(plan("preuves"), FULL, fields=FIELDS, candidate=[FULL])
        with self.assertRaises(InvalidMeasurement):
            compare(plan("preuves"), 3, fields=FIELDS, candidate=FULL)
        with self.assertRaises(InvalidMeasurement):
            compare(plan("preuves"), None, fields=FIELDS, candidate=FULL)

    def test_plan_without_target_keeps_compare_keyerror(self):
        with self.assertRaises(KeyError):
            compare({}, FULL, fields=FIELDS, candidate=FULL)

    def test_non_integer_delta_is_refused(self):
        for delta in (True, 1.0, "1", None):
            with self.subTest(delta=delta):
                with self.assertRaises(InvalidMeasurement):
                    classify(delta)


class ClassifyTests(unittest.TestCase):
    """Ex aequo, amélioration et régression sont trois verdicts exclusifs."""

    def test_directions_are_mutually_exclusive(self):
        self.assertEqual(classify(0), EX_AEQUO)
        self.assertEqual(classify(3), AMELIORATION)
        self.assertEqual(classify(-3), REGRESSION)
        self.assertNotEqual(classify(0), AMELIORATION)
        self.assertEqual(len({classify(-3), classify(0), classify(3)}), 3)


class ReportInvariantTests(unittest.TestCase):
    """Écart exact, critères communs et verdict cohérents sur toute la matrice."""

    CASES = (
        ("suite", FULL, FULL),
        ("suite", FULL, ONLY_REMAINING),
        ("bilan", FULL, FULL),
        ("bilan", NO_CRITERION, FULL),
        ("preuves", ONLY_REMAINING, FULL),
        ("preuves", NO_CRITERION, FULL),
        ("preuves", FULL, FULL),
    )

    def test_report_invariants_hold_for_faithful_candidates(self):
        for target, baseline, candidate in self.CASES:
            with self.subTest(target=target, baseline=len(baseline)):
                result = compare(plan(target), baseline, fields=FIELDS, candidate=candidate)
                expected = expected_criteria(target, FIELDS)
                self.assertEqual(result["candidate_fields"], result["expected_fields"])
                self.assertEqual(result["candidate_missing"], [])
                self.assertEqual(result["expected_fields"], len(expected))
                self.assertEqual(
                    result["delta"],
                    result["candidate_fields"] - result["reference_fields"],
                )
                self.assertEqual(
                    result["reference_fields"],
                    result["expected_fields"] - len(result["reference_missing"]),
                )
                self.assertEqual(
                    result["common_fields"], len(result["common_criteria"])
                )
                self.assertLessEqual(result["common_fields"], result["expected_fields"])
                self.assertEqual(result["improvement"], result["delta"] > 0)
                self.assertEqual(result["tie"], result["delta"] == 0)
                self.assertEqual(
                    result["improvement"], result["verdict"] == AMELIORATION
                )
                self.assertEqual(result["tie"], result["verdict"] == EX_AEQUO)
                self.assertFalse(result["tie"] and result["improvement"])


class SignatureCompatibilityTests(unittest.TestCase):
    """Contrat d'appel : même prefixe positionnel que la fonction versionnée."""

    def test_signature_keeps_compare_positional_contract(self):
        params = list(inspect.signature(candidate.compare).parameters.values())
        self.assertEqual([p.name for p in params[:2]], ["plan", "baseline"])
        self.assertEqual(params[0].kind, inspect.Parameter.POSITIONAL_OR_KEYWORD)
        self.assertEqual(params[1].kind, inspect.Parameter.POSITIONAL_OR_KEYWORD)
        self.assertEqual([p.name for p in params[2:]], ["fields", "candidate", "strict"])
        self.assertTrue(
            all(p.kind == inspect.Parameter.KEYWORD_ONLY for p in params[2:])
        )
        self.assertIs(params[4].default, True)
        for required in params[:4]:
            self.assertIs(required.default, inspect.Parameter.empty)


class VersionedCompareEquivalenceTests(unittest.TestCase):
    """Exécution réelle bornée : la fonction versionnée et l'adaptateur d'accord."""

    FIDELITY = "Champs non fidèles"
    PARITY = {
        ("suite", "full"): (EX_AEQUO, 0),
        ("suite", "partial"): (EX_AEQUO, 0),
        ("bilan", "full"): (EX_AEQUO, 0),
        ("bilan", "partial"): (AMELIORATION, 1),
        ("preuves", "full"): (EX_AEQUO, 0),
        ("preuves", "partial"): (AMELIORATION, 2),
    }

    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[2]
        proc = subprocess.run(
            [sys.executable, "-c", EQUIVALENCE_SCRIPT, str(root)],
            capture_output=True,
            text=True,
            timeout=60,
        )
        if proc.returncode != 0:
            raise AssertionError(f"équivalence non exécutable: {proc.stderr}")
        cls.report = json.loads(proc.stdout)

    def test_adapter_matches_versioned_compare_on_every_frozen_case(self):
        parity = self.report["parity"]
        self.assertEqual(len(parity), 6)
        for case in parity:
            with self.subTest(target=case["target"], kind=case["kind"]):
                self.assertEqual(case["real_keys"], sorted(COMPARE_KEYS))
                self.assertTrue(case["keys_equal"])
                verdict, delta = self.PARITY[(case["target"], case["kind"])]
                self.assertEqual(case["verdict"], verdict)
                self.assertEqual(case["delta"], delta)

    def test_empty_baseline_refusal_is_identical_to_the_versioned_function(self):
        gate = self.report["baseline_gate"]
        self.assertEqual(len(gate), 3)
        for case in gate:
            with self.subTest(target=case["target"]):
                # versionnée, adaptateur strict, adaptateur non strict : même refus.
                self.assertEqual(case["messages"], [self.FIDELITY] * 3)

    def test_candidate_gate_becomes_load_bearing_only_under_injection(self):
        gate = self.report["candidate_gate"]
        self.assertEqual([case["target"] for case in gate], ["bilan", "preuves"])
        for case in gate:
            with self.subTest(target=case["target"]):
                # La versionnée se re-rend elle-même : ce cas n'est atteignable que
                # par une réponse candidate injectée.
                self.assertIsNone(case["real"])
                self.assertEqual(case["ours_strict"], self.FIDELITY)
                self.assertEqual(case["lenient_verdict"], CRITERE_MANQUANT)
                self.assertEqual(case["lenient_delta"], -1)
                self.assertNotEqual(case["lenient_verdict"], AMELIORATION)
                self.assertNotEqual(case["lenient_verdict"], REGRESSION)


class NoModelCallTests(unittest.TestCase):
    """Aucun appel de modèle, runtime versionné, réseau ni fichier."""

    def test_candidate_imports_only_hashlib_json_and_sys(self):
        tree = ast.parse(Path(candidate.__file__).read_text(encoding="utf-8"))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                imported.add(node.module.split(".")[0])
        self.assertEqual(imported, {"__future__", "hashlib", "json", "sys"})

    def test_evaluation_touches_no_network_and_no_file(self):
        with patch(
            "socket.socket.connect", side_effect=AssertionError("réseau interdit")
        ), patch("builtins.open", side_effect=AssertionError("fichier interdit")):
            result = compare(plan("preuves"), FULL, fields=FIELDS, candidate=FULL)
        self.assertEqual(result["verdict"], EX_AEQUO)

    def test_versioned_runtime_is_never_imported(self):
        self.assertNotIn("skills_runtime", sys.modules)
        self.assertNotIn("evaluate_skill", sys.modules)


class ExecutableTests(unittest.TestCase):
    """Candidat exécutable isolé : entrée JSON sur stdin, rapport JSON sur stdout."""

    def run_cli(self, payload):
        return subprocess.run(
            [sys.executable, str(Path(candidate.__file__).resolve())],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            timeout=30,
        )

    def test_executable_reports_tie_as_json_without_stderr(self):
        proc = self.run_cli(
            {"plan": plan("preuves"), "baseline": FULL, "fields": FIELDS, "candidate": FULL}
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stderr, "")
        report = json.loads(proc.stdout)
        self.assertEqual(report["verdict"], EX_AEQUO)
        self.assertEqual(report["delta"], 0)
        self.assertFalse(report["improvement"])
        self.assertTrue(report["tie"])
        self.assertEqual(report["common_fields"], 3)

    def test_executable_reports_improvement_with_exact_delta(self):
        proc = self.run_cli(
            {
                "plan": plan("preuves"),
                "baseline": NO_CRITERION,
                "fields": FIELDS,
                "candidate": FULL,
            }
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["verdict"], AMELIORATION)
        self.assertEqual(report["delta"], 1)
        self.assertTrue(report["improvement"])

    def test_executable_refuses_then_reports_missing_criterion(self):
        payload = {
            "plan": plan("preuves"),
            "baseline": ONLY_REMAINING,
            "fields": FIELDS,
            "candidate": NO_CRITERION,
        }
        strict = self.run_cli(payload)
        self.assertNotEqual(strict.returncode, 0)
        self.assertIn("Champs non fidèles", strict.stderr)
        lenient = self.run_cli({**payload, "strict": False})
        self.assertEqual(lenient.returncode, 0, lenient.stderr)
        report = json.loads(lenient.stdout)
        self.assertEqual(report["verdict"], CRITERE_MANQUANT)
        self.assertEqual(report["delta"], 1)
        self.assertFalse(report["improvement"])
        self.assertFalse(report["tie"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
