#!/usr/bin/env python3
"""OWNER-20261227-G — M06 · recette de liaison des références entre contrôle
natif et sélection DEV.

Acceptance couverte :
* candidat de test pour la sélection épinglée construit à partir des fixtures de
  contrôle natif, qui compare l'identité de sélection et les références d'entrée
  attendues ;
* une référence absente ou appartenant à une autre sélection n'établit jamais
  le contrôle ;
* aucune activité native réelle : pas de modèle, pas de réseau, pas d'écriture
  hors de la base fixture, pas d'activation.

Exécution : python3 -m unittest discover -s candidate_next/m06
            -p test_owner_1227g_native_control_fixture_selected_pin_mapping.py
"""

from __future__ import annotations

import contextlib
import io
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import owner_1227g_native_control_fixture_selected_pin_mapping as mapping


class FixtureSelectionBase(unittest.TestCase):
    """Base isolée : une base fixture temporaire et le skill épinglé natif."""

    def setUp(self):
        tmp = mapping.fixture_directory("m06-1227g-test-")
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.raw = mapping.pinned_skill_fixture(REPO_ROOT)

    def new_selection(self, name="selection"):
        return mapping.Selection(name, self.base / name)


class VersionedContractBindingTests(FixtureSelectionBase):
    """Les références attendues du candidat sont liées à la source versionnée."""

    @classmethod
    def setUpClass(cls):
        cls.contract = mapping.check_contract(REPO_ROOT)

    def test_versioned_source_declares_selection_tests_and_pins(self):
        self.assertTrue(self.contract.selection_tests_present)
        self.assertEqual(self.contract.source_path, mapping.SOURCE_PATH)
        self.assertEqual(self.contract.skill_pin, mapping.SKILL_PIN)
        self.assertEqual(self.contract.pins["agent/skill_utils.py"],
                         mapping.SKILL_UTILS_PIN)
        self.assertTrue((REPO_ROOT / mapping.SOURCE_PATH).is_file())

    def test_scenario_labels_bound_to_versioned_selection_tests(self):
        self.assertEqual(self.contract.scenario_labels,
                         tuple(mapping.NATIVE_CONTROL_SCENARIOS))
        self.assertEqual(len(self.contract.scenario_labels), 7)

    def test_versioned_blob_semantics_reused_verbatim(self):
        for sample in (b"", b"jarvis-fixture\n", self.raw):
            with self.subTest(length=len(sample)):
                self.assertEqual(self.contract.blob(sample),
                                 mapping.blob(sample))
        self.assertEqual(mapping.blob(self.raw), mapping.SKILL_PIN)

    def test_pinned_skill_fixture_is_the_native_control_input(self):
        path = REPO_ROOT / mapping.PINNED_SKILL_FIXTURE
        self.assertTrue(path.is_file())
        self.assertEqual(mapping.pinned_skill_fixture(REPO_ROOT), path.read_bytes())
        with self.assertRaises(mapping.ControlRefusal):
            mapping.pinned_skill_fixture(self.base)  # fixture absente => refus


class PositiveSelectionTests(FixtureSelectionBase):
    """Positifs : l'identité de sélection épinglée égale la référence attendue."""

    def test_nominal_identity_equals_expected_input_reference(self):
        sel = self.new_selection("nominal")
        good = sel.add(sel.tier_root("local"), "receipt/SKILL.md",
                       self.raw, mapping.TIER_LOCAL)
        expected = sel.ref(good)
        outcome = sel.establish([good], expected)
        self.assertTrue(outcome.established)
        self.assertEqual(outcome.reason, mapping.ESTABLISHED)
        self.assertEqual(outcome.expected, expected)
        self.assertEqual(outcome.winner, expected)
        self.assertEqual(outcome.winner.sha, mapping.SKILL_PIN)
        self.assertEqual(outcome.pin, "PIN_MATCH")
        self.assertEqual(outcome.selection, "nominal")

    def test_same_root_identical_selects_expected_reference(self):
        sel = self.new_selection("identical")
        root = sel.tier_root("local")
        good = sel.add(root, "receipt/SKILL.md", self.raw, mapping.TIER_LOCAL)
        identical = sel.add(root, "deep/receipt/SKILL.md", self.raw,
                            mapping.TIER_LOCAL)
        self.assertEqual(mapping.pick([good, identical]), (0, "unique"))
        self.assertTrue(mapping.selected_pin([good, identical]))
        outcome = sel.establish([good, identical], sel.ref(good))
        self.assertTrue(outcome.established)
        self.assertEqual(outcome.winner, sel.ref(good))
        self.assertEqual(outcome.pin, "PIN_MATCH")
        # La référence du candidat non sélectionné n'établit pas le contrôle.
        sibling = sel.establish([good, identical], sel.ref(identical))
        self.assertFalse(sibling.established)
        self.assertEqual(sibling.reason, mapping.SELECTION_MISMATCH)
        self.assertEqual(sibling.winner, sel.ref(good))

    def test_project_precedence_winner_is_refused_by_pin(self):
        sel = self.new_selection("shadow")
        good = sel.add(sel.tier_root("local"), "receipt/SKILL.md",
                       self.raw, mapping.TIER_LOCAL)
        shadow = sel.add(sel.tier_root("project"), "receipt/SKILL.md",
                         self.raw + b"\nFixture shadow.\n", mapping.TIER_PROJECT)
        self.assertEqual(mapping.pick([good, shadow]), (1, "unique"))
        self.assertFalse(mapping.selected_pin([good, shadow]))
        by_winner = sel.establish([good, shadow], sel.ref(shadow))
        self.assertFalse(by_winner.established)
        self.assertEqual(by_winner.reason, mapping.SELECTION_NOT_PINNED)
        self.assertEqual(by_winner.pin, "PIN_MISMATCH")
        by_expected = sel.establish([good, shadow], sel.ref(good))
        self.assertFalse(by_expected.established)
        self.assertEqual(by_expected.reason, mapping.SELECTION_MISMATCH)
        self.assertEqual(by_expected.winner, sel.ref(shadow))

    def test_reference_survives_mutation_and_rollback_of_exact_bytes(self):
        sel = self.new_selection("rollback")
        good = sel.add(sel.tier_root("local"), "receipt/SKILL.md",
                       self.raw, mapping.TIER_LOCAL)
        expected = sel.ref(good)  # référence d'entrée : contenu épinglé
        good_path = Path(good[3])
        good_path.write_bytes(self.raw + b"\nFixture changed.\n")
        mutated = sel.establish([good], expected)
        self.assertFalse(mutated.established)
        self.assertEqual(mutated.reason, mapping.SELECTION_NOT_PINNED)
        self.assertEqual(mutated.pin, "PIN_MISMATCH")
        good_path.write_bytes(self.raw)
        restored = sel.establish([good], expected)
        self.assertTrue(restored.established)
        self.assertEqual(restored.winner, expected)

    def test_unsupported_tier_is_refused_before_any_write(self):
        sel = self.new_selection("tier")
        root = sel.tier_root("local")
        with self.assertRaises(mapping.ControlRefusal) as ctx:
            sel.add(root, "external/SKILL.md", self.raw, "external")
        self.assertIn("UNSUPPORTED_TIER", str(ctx.exception))
        self.assertFalse((root / "external").exists())


class NegativeSelectionTests(FixtureSelectionBase):
    """Négatifs : référence absente, étrangère ou non épinglée => pas de contrôle."""

    def test_absent_reference_never_establishes_control(self):
        sel = self.new_selection("absent")
        root = sel.tier_root("local")
        good = sel.add(root, "receipt/SKILL.md", self.raw, mapping.TIER_LOCAL)
        absent = mapping.Reference(sel.name, mapping.TIER_LOCAL, str(root),
                                   "receipt/ABSENT.md", mapping.SKILL_PIN)
        outcome = sel.establish([good], absent)
        self.assertFalse(outcome.established)
        self.assertEqual(outcome.reason, mapping.REFERENCE_ABSENT)
        self.assertIsNone(outcome.winner)

    def test_reference_from_another_selection_never_establishes_control(self):
        sel_a = self.new_selection("control-a")
        sel_b = self.new_selection("control-b")
        a = sel_a.add(sel_a.tier_root("local"), "receipt/SKILL.md",
                      self.raw, mapping.TIER_LOCAL)
        b = sel_b.add(sel_b.tier_root("local"), "receipt/SKILL.md",
                      self.raw, mapping.TIER_LOCAL)
        # Même contenu, deux sélections : chacune établit le sien…
        self.assertTrue(sel_a.establish([a], sel_a.ref(a)).established)
        self.assertTrue(sel_b.establish([b], sel_b.ref(b)).established)
        # …mais la référence de l'autre sélection n'établit jamais le contrôle.
        foreign = sel_a.establish([a], sel_b.ref(b))
        self.assertFalse(foreign.established)
        self.assertEqual(foreign.reason, mapping.REFERENCE_IN_ANOTHER_SELECTION)
        forged = mapping.Reference("control-b", b[0], b[1],
                                   "receipt/SKILL.md", mapping.SKILL_PIN)
        forged_outcome = sel_a.establish([a], forged)
        self.assertFalse(forged_outcome.established)
        self.assertEqual(forged_outcome.reason,
                         mapping.REFERENCE_IN_ANOTHER_SELECTION)

    def test_same_tier_different_content_is_ambiguous(self):
        sel = self.new_selection("ambiguous-content")
        root = sel.tier_root("local")
        good = sel.add(root, "receipt/SKILL.md", self.raw, mapping.TIER_LOCAL)
        other = sel.add(root, "alternate/SKILL.md",
                        self.raw + b"\nFixture alternative.\n",
                        mapping.TIER_LOCAL)
        self.assertEqual(mapping.pick([good, other]), (None, "same_tier_different"))
        self.assertFalse(mapping.selected_pin([good, other]))
        outcome = sel.establish([good, other], sel.ref(good))
        self.assertFalse(outcome.established)
        self.assertEqual(outcome.reason, mapping.NO_UNIQUE_SELECTION)
        self.assertIsNone(outcome.winner)
        self.assertEqual(outcome.pin, "NO_WINNER")

    def test_different_roots_same_tier_is_ambiguous(self):
        sel = self.new_selection("ambiguous-roots")
        good = sel.add(sel.tier_root("local"), "receipt/SKILL.md",
                       self.raw, mapping.TIER_LOCAL)
        elsewhere = sel.add(sel.tier_root("second-local"), "receipt/SKILL.md",
                            self.raw, mapping.TIER_LOCAL)
        self.assertEqual(mapping.pick([good, elsewhere]), (None, "different_roots"))
        outcome = sel.establish([good, elsewhere], sel.ref(good))
        self.assertFalse(outcome.established)
        self.assertEqual(outcome.reason, mapping.NO_UNIQUE_SELECTION)

    def test_wrong_content_reference_never_establishes_control(self):
        sel = self.new_selection("content")
        good = sel.add(sel.tier_root("local"), "receipt/SKILL.md",
                       self.raw, mapping.TIER_LOCAL)
        forged = mapping.Reference(sel.name, good[0], good[1],
                                   "receipt/SKILL.md", "0" * 64)
        outcome = sel.establish([good], forged)
        self.assertFalse(outcome.established)
        self.assertEqual(outcome.reason, mapping.REFERENCE_CONTENT_MISMATCH)
        self.assertEqual(outcome.pin, "PIN_MATCH")
        self.assertEqual(outcome.winner.sha, mapping.SKILL_PIN)

    def test_symlink_winner_never_establishes_control(self):
        sel = self.new_selection("symlink")
        root = sel.tier_root("local")
        original = sel.add(root, "receipt/SKILL.md", self.raw, mapping.TIER_LOCAL)
        link = sel.add(root, "linked/SKILL.md", None, mapping.TIER_LOCAL,
                       symlink_to=Path(original[3]))
        self.assertTrue(Path(link[3]).is_symlink())
        self.assertFalse(mapping.selected_pin([link]))
        outcome = sel.establish([link], sel.ref(link))
        self.assertFalse(outcome.established)
        self.assertEqual(outcome.reason, mapping.SELECTION_NOT_PINNED)
        self.assertEqual(outcome.pin, "SYMLINK")
        # La référence épinglée concurrente reste établie sur son candidat.
        self.assertTrue(sel.establish([original], sel.ref(original)).established)

    def test_candidate_from_another_selection_is_refused(self):
        sel_a = self.new_selection("candidate-a")
        sel_b = self.new_selection("candidate-b")
        a = sel_a.add(sel_a.tier_root("local"), "receipt/SKILL.md",
                      self.raw, mapping.TIER_LOCAL)
        b = sel_b.add(sel_b.tier_root("local"), "receipt/SKILL.md",
                      self.raw, mapping.TIER_LOCAL)
        with self.assertRaises(mapping.ControlRefusal) as ctx:
            sel_a.establish([b], sel_a.ref(a))
        self.assertIn("CANDIDATE_NOT_IN_SELECTION", str(ctx.exception))
        self.assertTrue(sel_a.establish([a], sel_a.ref(a)).established)


class NativeControlScenarioBindingTests(FixtureSelectionBase):
    """Recette : rejouer les sept scénarios de contrôle natif versionnés."""

    def test_seven_native_control_scenarios_replay_with_expected_reasons(self):
        contract = mapping.check_contract(REPO_ROOT)
        with mapping.fixture_directory("m06-1227g-replay-") as tmp:
            outcomes = mapping.run_native_control_scenarios(self.raw, Path(tmp))
        self.assertEqual(tuple(outcomes), tuple(mapping.NATIVE_CONTROL_SCENARIOS))
        self.assertEqual(contract.scenario_labels,
                         tuple(mapping.NATIVE_CONTROL_SCENARIOS))
        for label, reason in mapping.NATIVE_CONTROL_SCENARIOS.items():
            with self.subTest(label=label):
                self.assertEqual(outcomes[label].reason, reason)
        established = [o for o in outcomes.values() if o.established]
        self.assertEqual(len(established), 3)
        self.assertEqual(len(outcomes) - len(established), 4)
        self.assertEqual(outcomes["nominal"].winner.sha, mapping.SKILL_PIN)

    def test_scenario_pick_observables_match_versioned_selection_tests(self):
        with mapping.fixture_directory("m06-1227g-pick-") as tmp:
            outcomes = mapping.run_native_control_scenarios(self.raw, Path(tmp))
        self.assertEqual(outcomes["higher_precedence_shadow"].pin, "PIN_MISMATCH")
        self.assertEqual(outcomes["post_selection_change"].pin, "PIN_MISMATCH")
        self.assertEqual(outcomes["rollback_exact_bytes"].pin, "PIN_MATCH")
        self.assertEqual(outcomes["same_root_identical"].pin, "PIN_MATCH")


class NoNativeActivityTests(FixtureSelectionBase):
    """Aucune activité native réelle pendant la recette."""

    def test_flows_run_without_network(self):
        with patch("socket.socket.connect",
                   side_effect=AssertionError("network forbidden")):
            sel = self.new_selection("network-guard")
            good = sel.add(sel.tier_root("local"), "receipt/SKILL.md",
                           self.raw, mapping.TIER_LOCAL)
            self.assertTrue(sel.establish([good], sel.ref(good)).established)
            with mapping.fixture_directory("m06-1227g-net-") as tmp:
                mapping.run_native_control_scenarios(self.raw, Path(tmp))
        self.assertEqual(mapping.ACTIVITY["network_calls"], 0)
        self.assertEqual(mapping.ACTIVITY["model_calls"], 0)

    def test_no_native_runtime_module_loaded(self):
        for name in ("agent.skill_utils", "run_agent", "hermes_cli.config",
                     "agent.background_review", "gateway.session_finite"):
            with self.subTest(module=name):
                self.assertNotIn(name, sys.modules)

    def test_candidate_has_no_network_or_model_surface(self):
        text = Path(mapping.__file__).read_text(encoding="utf-8")
        for token in ("socket", "subprocess", "urllib", "run_agent",
                      "background_review", "load_config"):
            with self.subTest(token=token):
                self.assertNotIn(token, text)

    def test_fixture_writes_confined_to_guarded_path(self):
        before = mapping.ACTIVITY["fixture_writes"]
        sel = self.new_selection("guarded")
        root = sel.tier_root("local")
        sel.add(root, "receipt/SKILL.md", self.raw, mapping.TIER_LOCAL)
        self.assertEqual(mapping.ACTIVITY["fixture_writes"], before + 1)
        for bad_call in (
            lambda: sel.add(root, "../escape.md", self.raw, mapping.TIER_LOCAL),
            lambda: sel.add(root, str(self.base / "absolute.md"), self.raw,
                            mapping.TIER_LOCAL),
            lambda: sel.add(root, "link.md", None, mapping.TIER_LOCAL,
                            symlink_to=REPO_ROOT / "AGENTS.md"),
        ):
            with self.assertRaises(mapping.ControlRefusal):
                bad_call()
        self.assertEqual(mapping.ACTIVITY["fixture_writes"], before + 1)
        self.assertFalse((self.base / "escape.md").exists())
        self.assertFalse((self.base / "absolute.md").exists())
        self.assertFalse((root / "link.md").exists())

    def test_executable_candidate_main_reports_pass(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = mapping.main(["--repo-root", str(REPO_ROOT)])
        report = out.getvalue()
        self.assertEqual(code, 0)
        self.assertIn("PASS_NATIVE_CONTROL_FIXTURE_SELECTED_PIN_MAPPING=7/7",
                      report)
        self.assertIn("MODEL_CALLS=0 NETWORK_CALLS=0", report)
        self.assertIn("SKILL_ACTIVATED=FALSE", report)
        self.assertNotIn("FAIL", report)


if __name__ == "__main__":
    unittest.main()
