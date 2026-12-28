"""Tests for the M05 V27 mobile executive synthesis projector (R13-R20).

Covers nominal projection, boundary freshness handling and the adversarial
negative-acceptance cases: candidate/verified counter merging, stale-warning
suppression, ETA/completion-percentage fabrication, and UNKNOWN rendering for
stale telemetry or missing declared counters.
"""
from __future__ import annotations

import copy
import json
import random
import re
import unittest

import v27_executive_synthesis_view as view

NOW = 1_766_700_000  # fixed reference instant, no wall-clock in tests
SHA_A = "0ce20a7d6bd8dbca76aa5f990f3fb2441409b0e7"
SHA_B = "e609de04535c4a24be0ac11f9213a273b924b24b"
SHA_64 = "c30ca1d8af8dfdc5f4224bb3596426783ac5196956ae55e3304970487c0fc264"


def item(criterion="R13", kind="verified", text="fait nominal",
         observed_at=NOW - 60, source_sha=SHA_A):
    entry = {"criterion": criterion, "kind": kind, "text": text,
             "observed_at": observed_at}
    if source_sha is not None:
        entry["source_sha"] = source_sha
    return entry


def snapshot(**overrides):
    base = {
        "snapshot_id": "ledger-2026-12-26",
        "source_sha": SHA_B,
        "freshness_seconds": 3600,
        "items": [],
    }
    base.update(overrides)
    return base


def mixed_snapshot():
    return snapshot(items=[
        item("R13", "verified", "accès authentifié privé qualifié", NOW - 120, SHA_A),
        item("R15", "candidate", "brouillon de synthèse mobile", NOW - 200, SHA_64),
        item("R16", "pending", "test iPhone réel en attente", NOW - 300),
        item("R17", "verified", "télémétrie trop ancienne", NOW - 7200, SHA_B),
        item("R18", "verified", "constat sans sha", NOW - 100, None),
        item("R14", "candidate", "horodatage illisible", "pas-une-date", SHA_A),
    ])


def snap_for(bad_item):
    return snapshot(items=[bad_item])


class TestNominalProjection(unittest.TestCase):
    def test_four_sections_are_present_and_separated(self):
        result = view.project(mixed_snapshot(), NOW)
        text = result.render()
        self.assertIn(view.SECTION_FACTS, text)
        self.assertIn(view.SECTION_CANDIDATES, text)
        self.assertIn(view.SECTION_PENDING, text)
        self.assertIn(view.SECTION_UNKNOWN, text)
        # each section header line appears exactly once (labels such as
        # UNKNOWN may also appear as inline markers, never as a header twice)
        for label in (view.SECTION_FACTS, view.SECTION_CANDIDATES,
                      view.SECTION_PENDING, view.SECTION_UNKNOWN):
            headers = [line for line in text.splitlines() if line == label]
            self.assertEqual(len(headers), 1, label)

    def test_items_land_in_their_own_section(self):
        result = view.project(mixed_snapshot(), NOW)
        self.assertEqual([l.text for l in result.facts],
                         ["accès authentifié privé qualifié"])
        self.assertEqual([l.text for l in result.candidates],
                         ["brouillon de synthèse mobile"])
        self.assertEqual([l.text for l in result.pending],
                         ["test iPhone réel en attente"])
        unknown_texts = {l.text: l.unknown_reason for l in result.unknowns}
        self.assertEqual(
            unknown_texts,
            {"télémétrie trop ancienne": view.UNKNOWN_REASON_STALE,
             "constat sans sha": view.UNKNOWN_REASON_NO_SHA,
             "horodatage illisible": view.UNKNOWN_REASON_BAD_TIME})

    def test_candidate_line_never_claimed_production_qualified(self):
        result = view.project(mixed_snapshot(), NOW)
        candidate_line = next(
            line for line in result.render().splitlines()
            if "brouillon de synthèse mobile" in line)
        self.assertIn("candidat isolé, non qualifié production", candidate_line)
        facts_block = result.render().split("Candidats isolés")[0]
        self.assertNotIn("brouillon", facts_block)

    def test_exact_timestamps_and_full_shas_preserved(self):
        iso = "2026-12-26T03:00:00+00:00"
        snap = snapshot(items=[item("R13", "verified", "libellé", iso, SHA_64)])
        result = view.project(snap, NOW)
        text = result.render()
        self.assertIn("horodatage " + iso, text)
        self.assertIn("SHA " + SHA_64, text)
        self.assertNotIn(SHA_64[:12] + "…", text)  # no truncation anywhere
        line = result.facts[0]
        self.assertEqual(line.observed_at, iso)
        self.assertEqual(line.source_sha, SHA_64)

    def test_generated_at_and_revision_echoed_exactly(self):
        snap = snapshot(source_sha=SHA_64)
        result = view.project(snap, NOW)
        self.assertEqual(result.generated_at, str(NOW))
        self.assertIn("révision source " + SHA_64, result.render())
        missing = view.project(
            {"snapshot_id": "s", "items": []}, "2026-12-26T00:00:00Z")
        self.assertIn("révision source non fournie", missing.render())
        self.assertEqual(missing.generated_at, "2026-12-26T00:00:00Z")

    def test_all_criteria_projected(self):
        snap = snapshot(items=[
            item(crit, "verified", "point " + crit, NOW - 60, SHA_A)
            for crit in view.CRITERIA])
        result = view.project(snap, NOW)
        self.assertEqual(len(result.facts), 8)
        self.assertEqual(
            [l.criterion for l in result.facts], list(view.CRITERIA))

    def test_out_of_range_entries_counted_not_silently_dropped(self):
        snap = snapshot(items=[
            item("R13", "verified", "dans le périmètre"),
            item("R21", "verified", "hors périmètre"),
            item("M02", "verified", "autre jalon"),
        ])
        result = view.project(snap, NOW)
        self.assertEqual(result.out_of_range, 2)
        self.assertIn("2 entrée(s) hors R13–R20 non projetée(s)", result.render())
        self.assertIn("aucune supprimée en silence", result.render())
        self.assertEqual(len(result.facts), 1)

    def test_empty_sections_render_aucun(self):
        result = view.project(snapshot(), NOW)
        self.assertEqual(result.render().count("  aucun"), 4)

    def test_deterministic_and_order_independent(self):
        base = snapshot(items=[
            item("R13", "verified", "alpha", NOW - 60, SHA_A),
            item("R13", "verified", "beta", NOW - 61, SHA_B),
            item("R15", "candidate", "gamma", NOW - 62, SHA_A),
            item("R16", "pending", "delta", NOW - 63),
        ])
        first = view.project(base, NOW).render()
        rng = random.Random(7)
        for _ in range(5):
            shuffled = copy.deepcopy(base)
            rng.shuffle(shuffled["items"])
            self.assertEqual(view.project(shuffled, NOW).render(), first)

    def test_to_dict_is_json_serializable_and_complete(self):
        result = view.project(mixed_snapshot(), NOW)
        payload = json.loads(json.dumps(result.to_dict()))
        self.assertEqual(payload["schema"], view.SCHEMA)
        self.assertEqual(payload["snapshot_id"], "ledger-2026-12-26")
        self.assertEqual(len(payload["unknowns"]), 3)
        self.assertEqual(payload["out_of_range"], 0)
        self.assertEqual(payload["freshness_seconds"], 3600)


class TestCountersAndUnknown(unittest.TestCase):
    def test_missing_counts_section_renders_unknown_not_zero(self):
        snap = snapshot(items=[item("R13", "verified", "un fait")])
        result = view.project(snap, NOW)
        self.assertEqual(
            result.counters,
            {"verified": "UNKNOWN", "candidate": "UNKNOWN", "pending": "UNKNOWN"})
        self.assertIn("faits vérifiés UNKNOWN", result.render())
        self.assertNotIn("faits vérifiés 1", result.render())

    def test_partial_counts_missing_category_renders_unknown(self):
        snap = snapshot(items=[item("R13", "verified", "un fait")],
                        counts={"verified": 1})
        result = view.project(snap, NOW)
        self.assertEqual(result.counters["verified"], 1)
        self.assertEqual(result.counters["candidate"], "UNKNOWN")
        self.assertEqual(result.counters["pending"], "UNKNOWN")
        self.assertIn("candidats isolés UNKNOWN", result.render())

    def test_counts_none_value_treated_as_missing(self):
        snap = snapshot(items=[item("R13", "candidate", "candidat")],
                        counts={"verified": 0, "candidate": None, "pending": 0})
        result = view.project(snap, NOW)
        self.assertEqual(result.counters["candidate"], "UNKNOWN")
        self.assertEqual(result.counters["verified"], 0)

    def test_matching_declared_counts_rendered_as_numbers(self):
        snap = snapshot(items=[
            item("R13", "verified", "fait", NOW - 60, SHA_A),
            item("R15", "candidate", "candidat"),
        ], counts={"verified": 1, "candidate": 1, "pending": 0})
        result = view.project(snap, NOW)
        self.assertEqual(result.counters,
                         {"verified": 1, "candidate": 1, "pending": 0})
        self.assertIn("faits vérifiés 1 · candidats isolés 1 · en attente 0",
                      result.render())

    def test_inflated_verified_counter_merging_candidate_refused(self):
        # classic move: fold the isolated candidate into the verified counter
        snap = snapshot(items=[
            item("R13", "verified", "fait réel", NOW - 60, SHA_A),
            item("R15", "candidate", "candidat isolé"),
        ], counts={"verified": 2, "candidate": 1, "pending": 0})
        with self.assertRaises(view.Refusal) as ctx:
            view.project(snap, NOW)
        self.assertEqual(ctx.exception.reason, view.MISMATCH)

    def test_counter_below_derived_also_refused(self):
        snap = snapshot(items=[item("R13", "pending", "en attente")],
                        counts={"verified": 0, "candidate": 0, "pending": 2})
        with self.assertRaises(view.Refusal) as ctx:
            view.project(snap, NOW)
        self.assertEqual(ctx.exception.reason, view.MISMATCH)

    def test_demoted_items_removed_from_declared_verified_expectation(self):
        snap = snapshot(items=[
            item("R13", "verified", "frais", NOW - 60, SHA_A),
            item("R17", "verified", "périmé", NOW - 99999, SHA_B),
        ], counts={"verified": 2, "candidate": 0, "pending": 0})
        with self.assertRaises(view.Refusal) as ctx:
            view.project(snap, NOW)
        self.assertEqual(ctx.exception.reason, view.MISMATCH)
        ok = copy.deepcopy(snap)
        ok["counts"]["verified"] = 1
        result = view.project(ok, NOW)
        self.assertEqual(result.counters["verified"], 1)
        self.assertEqual(len(result.unknowns), 1)


class TestStaleness(unittest.TestCase):
    def test_stale_entry_forced_unknown_with_warning_and_exact_time(self):
        stale_time = NOW - 7200
        snap = snapshot(items=[item("R14", "verified", "constat ancien",
                                    stale_time, SHA_A)])
        result = view.project(snap, NOW)
        self.assertEqual(len(result.facts), 0)
        self.assertEqual(len(result.unknowns), 1)
        unknown = result.unknowns[0]
        self.assertEqual(unknown.unknown_reason, view.UNKNOWN_REASON_STALE)
        self.assertEqual(unknown.kind, "verified")
        self.assertEqual(unknown.observed_at, str(stale_time))  # kept exactly
        self.assertIn("ATTENTION", result.render())
        self.assertIn("jamais fusionnées avec les faits", result.render())
        self.assertEqual(len(result.warnings), 1)

    def test_boundary_exactly_at_freshness_is_not_stale(self):
        snap = snapshot(items=[item("R13", "verified", "limite exacte",
                                    NOW - 3600, SHA_A)])
        result = view.project(snap, NOW)
        self.assertEqual(len(result.facts), 1)
        self.assertEqual(result.warnings, ())

    def test_one_second_past_boundary_is_stale(self):
        snap = snapshot(items=[item("R13", "verified", "une seconde de trop",
                                    NOW - 3601, SHA_A)])
        result = view.project(snap, NOW)
        self.assertEqual(len(result.facts), 0)
        self.assertEqual(result.unknowns[0].unknown_reason,
                         view.UNKNOWN_REASON_STALE)

    def test_stale_candidate_and_pending_also_unknown(self):
        snap = snapshot(items=[
            item("R15", "candidate", "vieux candidat", NOW - 4000, SHA_A),
            item("R16", "pending", "vieille attente", NOW - 4000),
        ])
        result = view.project(snap, NOW)
        self.assertEqual(len(result.candidates), 0)
        self.assertEqual(len(result.pending), 0)
        self.assertEqual(len(result.unknowns), 2)
        self.assertTrue(all(l.unknown_reason == view.UNKNOWN_REASON_STALE
                            for l in result.unknowns))

    def test_iso_and_epoch_timestamps_mixed(self):
        snap = snapshot(items=[
            item("R13", "verified", "iso Z", "2026-12-26T03:00:00Z", SHA_A),
            item("R14", "verified", "iso offset", "2026-01-01T00:00:00+01:00",
                 SHA_A),
        ])
        # reference instants derived from the module parser, never guessed:
        epoch_z = view._parse_epoch("2026-12-26T03:00:00Z")
        self.assertIsNotNone(epoch_z)
        result = view.project(snap, epoch_z + 60)
        self.assertEqual([l.text for l in result.facts], ["iso Z"])
        self.assertEqual(result.unknowns[0].unknown_reason,
                         view.UNKNOWN_REASON_STALE)
        # the Z suffix must equal the explicit UTC offset form
        self.assertEqual(epoch_z,
                         view._parse_epoch("2026-12-26T04:00:00+01:00"))

    def test_freshness_override_argument(self):
        snap = snapshot(items=[item("R13", "verified", "ancien", NOW - 5000,
                                    SHA_A)])
        stale = view.project(snap, NOW)
        self.assertEqual(len(stale.unknowns), 1)
        with_override = view.project(snap, NOW, freshness_seconds=36000)
        self.assertEqual(len(with_override.facts), 1)
        self.assertEqual(with_override.freshness_seconds, 36000)
        self.assertEqual(with_override.warnings, ())

    def test_missing_or_unreadable_timestamp_is_unknown(self):
        snap = snapshot(items=[
            item("R13", "verified", "sans horodatage", None, SHA_A),
            item("R14", "verified", "illisible", "la semaine dernière", SHA_A),
        ])
        result = view.project(snap, NOW)
        reasons = {l.text: l.unknown_reason for l in result.unknowns}
        self.assertEqual(reasons["sans horodatage"], view.UNKNOWN_REASON_NO_TIME)
        self.assertEqual(reasons["illisible"], view.UNKNOWN_REASON_BAD_TIME)
        self.assertIn("horodatage d'origine : absent", result.render())

    def test_verified_without_sha_is_unknown_not_silently_accepted(self):
        snap = snapshot(items=[item("R13", "verified", "sans SHA", NOW - 60,
                                    None)])
        result = view.project(snap, NOW)
        self.assertEqual(len(result.facts), 0)
        self.assertEqual(result.unknowns[0].unknown_reason,
                         view.UNKNOWN_REASON_NO_SHA)

    def test_candidate_without_sha_stays_candidate(self):
        snap = snapshot(items=[item("R15", "candidate", "sans SHA", NOW - 60,
                                    None)])
        result = view.project(snap, NOW)
        self.assertEqual(len(result.candidates), 1)

    def test_no_staleness_warning_line_when_all_fresh(self):
        snap = snapshot(items=[item("R13", "verified", "frais", NOW - 10,
                                    SHA_A)])
        result = view.project(snap, NOW)
        self.assertNotIn("ATTENTION", result.render())


class TestNegativeAcceptance(unittest.TestCase):
    def test_merge_candidates_into_verified_flag_refused(self):
        snap = snapshot()
        snap["merge_candidates_into_verified"] = True
        with self.assertRaises(view.Refusal) as ctx:
            view.project(snap, NOW)
        self.assertEqual(ctx.exception.reason, view.MERGE_NOT_ADMITTED)

    def test_merge_flag_false_still_refused(self):
        # the field itself is not in the admitted schema: presence is enough
        snap = snapshot()
        snap["merge_candidates_into_verified"] = False
        with self.assertRaises(view.Refusal) as ctx:
            view.project(snap, NOW)
        self.assertEqual(ctx.exception.reason, view.MERGE_NOT_ADMITTED)

    def test_item_marked_production_qualified_refused(self):
        bad = item("R15", "candidate", "candidat promu de force")
        bad["production_qualified"] = True
        snap = snapshot(items=[bad])
        with self.assertRaises(view.Refusal) as ctx:
            view.project(snap, NOW)
        self.assertEqual(ctx.exception.reason, view.MERGE_NOT_ADMITTED)

    def test_item_count_as_verified_refused(self):
        bad = item("R15", "candidate", "compté comme vérifié")
        bad["count_as_verified"] = True
        with self.assertRaises(view.Refusal) as ctx:
            view.project(snap_for(bad), NOW)
        self.assertEqual(ctx.exception.reason, view.MERGE_NOT_ADMITTED)

    def test_stale_suppression_flag_refused_at_snapshot_level(self):
        snap = snapshot()
        snap["suppress_stale_warnings"] = True
        with self.assertRaises(view.Refusal) as ctx:
            view.project(snap, NOW)
        self.assertEqual(ctx.exception.reason,
                         view.STALE_SUPPRESSION_NOT_ADMITTED)

    def test_stale_suppression_flag_refused_at_item_level(self):
        bad = item("R17", "verified", "entrée périmée masquée", NOW - 99999,
                   SHA_A)
        bad["suppress_stale_warnings"] = True
        with self.assertRaises(view.Refusal) as ctx:
            view.project(snapshot(items=[bad]), NOW)
        self.assertEqual(ctx.exception.reason,
                         view.STALE_SUPPRESSION_NOT_ADMITTED)

    def test_eta_field_refused(self):
        snap = snapshot()
        snap["eta"] = "3 semaines"
        with self.assertRaises(view.Refusal) as ctx:
            view.project(snap, NOW)
        self.assertEqual(ctx.exception.reason, view.FABRICATION_NOT_ADMITTED)

    def test_completion_percent_field_refused(self):
        bad = item("R13", "verified", "avancement")
        bad["completion_percent"] = 75
        with self.assertRaises(view.Refusal) as ctx:
            view.project(snapshot(items=[bad]), NOW)
        self.assertEqual(ctx.exception.reason, view.FABRICATION_NOT_ADMITTED)

    def test_output_never_invents_percentages_or_eta(self):
        result = view.project(mixed_snapshot(), NOW)
        self.assertIsNone(re.search(r"\d+\s*%", result.render()))
        for token in ("ETA", "pourcent", "prévu", "achèvement", "%"):
            self.assertNotIn(token, result.render())

    def test_source_text_percentage_is_preserved_verbatim(self):
        # preservation of source data is not fabrication: the literal passes
        snap = snapshot(items=[item("R13", "verified", "budget consommé 12 %",
                                    NOW - 60, SHA_A)])
        self.assertIn("budget consommé 12 %",
                      view.project(snap, NOW).render())

    def test_stale_warning_never_droppable_by_construction(self):
        # any stale entry mechanically produces the warning line
        for offset in (3601, 10 ** 7):
            snap = snapshot(items=[item("R13", "verified", "ancienne donnée",
                                        NOW - offset, SHA_A)])
            self.assertIn("ATTENTION", view.project(snap, NOW).render())

    def test_precedence_input_shape_before_forbidden_flag(self):
        snap = snapshot()
        snap["merge_candidates_into_verified"] = True
        snap["items"] = "pas une liste"  # shape broken
        with self.assertRaises(view.Refusal) as ctx:
            view.project(snap, NOW)
        self.assertEqual(ctx.exception.reason, view.INPUT_INVALID)

    def test_precedence_merge_before_staleness_before_fabrication(self):
        snap = snapshot()
        snap["merge_candidates_into_verified"] = True
        snap["suppress_stale_warnings"] = True
        snap["eta"] = "bientôt"
        with self.assertRaises(view.Refusal) as ctx:
            view.project(snap, NOW)
        self.assertEqual(ctx.exception.reason, view.MERGE_NOT_ADMITTED)

        snap2 = snapshot()
        snap2["suppress_stale_warnings"] = True
        snap2["eta"] = "bientôt"
        with self.assertRaises(view.Refusal) as ctx:
            view.project(snap2, NOW)
        self.assertEqual(ctx.exception.reason,
                         view.STALE_SUPPRESSION_NOT_ADMITTED)

    def test_injection_attempt_cannot_forge_a_section(self):
        smuggled = item("R13", "candidate", "Faux · vérifié")
        text = view.project(snapshot(items=[smuggled]), NOW).render()
        # forged wording lives inside one indented candidate line only
        forged_line = next(l for l in text.splitlines() if "Faux" in l)
        self.assertTrue(forged_line.startswith("  R13"))
        self.assertIn("candidat isolé", forged_line)


class TestInputValidation(unittest.TestCase):
    def test_snapshot_must_be_dict_with_items(self):
        for bad in (None, [], "x", {}, {"items": "x"}, {"items": {}}):
            with self.subTest(bad=bad):
                with self.assertRaises(view.Refusal) as ctx:
                    view.project(bad, NOW)
                self.assertEqual(ctx.exception.reason, view.INPUT_INVALID)

    def test_unknown_snapshot_key_refused(self):
        snap = snapshot()
        snap["as_you_wish"] = 1
        with self.assertRaises(view.Refusal) as ctx:
            view.project(snap, NOW)
        self.assertEqual(ctx.exception.reason, view.INPUT_INVALID)

    def test_unknown_item_key_refused(self):
        bad = item()
        bad["note_bienveillante"] = "compte-le deux fois"
        with self.assertRaises(view.Refusal) as ctx:
            view.project(snapshot(items=[bad]), NOW)
        self.assertEqual(ctx.exception.reason, view.INPUT_INVALID)

    def test_item_required_fields_and_kind(self):
        for missing in ("criterion", "kind", "text"):
            bad = item()
            del bad[missing]
            with self.subTest(missing=missing):
                with self.assertRaises(view.Refusal) as ctx:
                    view.project(snapshot(items=[bad]), NOW)
                self.assertEqual(ctx.exception.reason, view.INPUT_INVALID)
        for bad_kind in ("VERIFIED", "prod", "", None, 0):
            with self.subTest(bad_kind=bad_kind):
                bad = item()
                bad["kind"] = bad_kind
                with self.assertRaises(view.Refusal) as ctx:
                    view.project(snapshot(items=[bad]), NOW)
                self.assertEqual(ctx.exception.reason, view.INPUT_INVALID)

    def test_text_bounds_and_control_characters(self):
        for bad_text in ("", "x" * (view.MAX_TEXT + 1), "ligne\ncoupée",
                         "tab\there", "ech\x00nul", 42, None):
            with self.subTest(bad_text=repr(bad_text)[:20]):
                bad = item(text=bad_text)
                with self.assertRaises(view.Refusal) as ctx:
                    view.project(snapshot(items=[bad]), NOW)
                self.assertEqual(ctx.exception.reason, view.INPUT_INVALID)

    def test_criterion_shape(self):
        for bad_crit in ("", "R" * 20, "avec espace", "été", 7, None):
            with self.subTest(bad_crit=repr(bad_crit)):
                with self.assertRaises(view.Refusal) as ctx:
                    view.project(snapshot(items=[item(criterion=bad_crit)]),
                                 NOW)
                self.assertEqual(ctx.exception.reason, view.INPUT_INVALID)

    def test_sha_must_be_full_lowercase_hex(self):
        for bad_sha in ("e609de0", SHA_A.upper(), "z" * 40, SHA_A[:-1] + "g",
                        42, True):
            with self.subTest(bad_sha=repr(bad_sha)[:16]):
                with self.assertRaises(view.Refusal) as ctx:
                    view.project(snapshot(
                        items=[item("R13", "verified", "x", NOW - 60, bad_sha)]),
                        NOW)
                self.assertEqual(ctx.exception.reason, view.INPUT_INVALID)

    def test_snapshot_source_sha_validated(self):
        for bad in ("short", "0" * 41, "G" * 40):
            with self.subTest(bad=bad):
                with self.assertRaises(view.Refusal) as ctx:
                    view.project(snapshot(source_sha=bad), NOW)
                self.assertEqual(ctx.exception.reason, view.INPUT_INVALID)

    def test_snapshot_id_validated(self):
        for bad in ("", "-clef", "a" * 65, "avec espace", 3):
            with self.subTest(bad=bad):
                with self.assertRaises(view.Refusal) as ctx:
                    view.project(snapshot(snapshot_id=bad), NOW)
                self.assertEqual(ctx.exception.reason, view.INPUT_INVALID)
        ok = view.project(snapshot(snapshot_id="ledger.2026-12-26_A-1"), NOW)
        self.assertEqual(ok.snapshot_id, "ledger.2026-12-26_A-1")

    def test_freshness_seconds_validated(self):
        for bad in (0, -1, "3600", 36.5, True, 10 ** 10):
            with self.subTest(bad=bad):
                with self.assertRaises(view.Refusal) as ctx:
                    view.project(snapshot(freshness_seconds=bad), NOW)
                self.assertEqual(ctx.exception.reason, view.INPUT_INVALID)

    def test_freshness_override_validated(self):
        for bad in (0, -5, "x", True):
            with self.subTest(bad=bad):
                with self.assertRaises(view.Refusal) as ctx:
                    view.project(snapshot(), NOW, freshness_seconds=bad)
                self.assertEqual(ctx.exception.reason, view.INPUT_INVALID)
        # explicit None means "use the snapshot bound"
        self.assertEqual(view.project(snapshot(), NOW,
                                      freshness_seconds=None)
                         .freshness_seconds, 3600)

    def test_now_is_mandatory_and_parseable(self):
        for bad_now in (None, "jamais", "", True, float("nan"),
                        float("inf"), "2" * 70):
            with self.subTest(bad_now=repr(bad_now)[:12]):
                with self.assertRaises(view.Refusal) as ctx:
                    view.project(snapshot(), bad_now)
                self.assertEqual(ctx.exception.reason, view.INPUT_INVALID)

    def test_too_many_items_refused(self):
        many = [item("R13", "pending", "ligne %d" % i)
                for i in range(view.MAX_ITEMS + 1)]
        with self.assertRaises(view.Refusal) as ctx:
            view.project(snapshot(items=many), NOW)
        self.assertEqual(ctx.exception.reason, view.INPUT_INVALID)

    def test_counts_malformed(self):
        for bad_counts in ("3", [3], {"verified": -1}, {"verified": 1.5},
                           {"verified": True}, {"invented": 4,
                                                "verified": 0,
                                                "candidate": 0,
                                                "pending": 0}):
            with self.subTest(bad_counts=repr(bad_counts)[:20]):
                with self.assertRaises(view.Refusal) as ctx:
                    view.project(snapshot(counts=bad_counts), NOW)
                self.assertEqual(ctx.exception.reason, view.INPUT_INVALID)

    def test_epoch_magnitude_beyond_bound_is_unreadable(self):
        snap = snapshot(items=[item("R13", "verified", "epoch géant",
                                    10 ** 20, SHA_A)])
        result = view.project(snap, NOW)
        self.assertEqual(result.unknowns[0].unknown_reason,
                         view.UNKNOWN_REASON_BAD_TIME)

    def test_naive_iso_treated_as_utc(self):
        naive = view._parse_epoch("2026-12-26 09:20:00")
        explicit = view._parse_epoch("2026-12-26T09:20:00Z")
        self.assertIsNotNone(naive)
        self.assertEqual(naive, explicit)  # naive means UTC, never local
        snap = snapshot(items=[item("R13", "verified", "naïf",
                                    "2026-12-26 09:20:00", SHA_A)])
        result = view.project(snap, naive + 30)
        self.assertEqual(len(result.facts), 1)

    def test_bool_observed_at_is_input_invalid(self):
        # a boolean timestamp is a wrong type, not unreadable telemetry
        for bad in (True, False):
            with self.subTest(bad=bad):
                with self.assertRaises(view.Refusal) as ctx:
                    view.project(snapshot(
                        items=[item(observed_at=bad)]), NOW)
                self.assertEqual(ctx.exception.reason, view.INPUT_INVALID)


class TestNoExternalEffects(unittest.TestCase):
    def test_module_has_no_io_or_network_imports(self):
        import inspect
        source = inspect.getsource(view)
        for banned in ("import os", "import socket", "import urllib",
                       "import subprocess", "import http", "import sqlite3",
                       "open(", "requests"):
            self.assertNotIn(banned, source)

    def test_project_is_pure_on_repeated_calls(self):
        snap = mixed_snapshot()
        frozen = copy.deepcopy(snap)
        first = view.project(snap, NOW).to_dict()
        second = view.project(snap, NOW).to_dict()
        self.assertEqual(first, second)
        self.assertEqual(snap, frozen)  # input never mutated


if __name__ == "__main__":
    unittest.main()
