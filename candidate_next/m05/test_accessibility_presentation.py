"""B47-M05 local tests: nominal and negative for the accessibility projection.

Deterministic, offline, standard library only. Native Swift static evidence is
NOT iPhone qualification; these tests only prove the data contract.
"""

from __future__ import annotations

import copy
import json
import unittest

from accessibility_presentation import (
    CONTROLE_ARRET_LECTURE,
    CONTROLE_ARRET_MISSION,
    INCONNU_LABEL,
    SCHEMA,
    PresentationRefusal,
    project_accessibility,
    render_fixture,
)

TABS = ("conversation", "projets", "atelier", "profil")
VUES = TABS + ("statut",)


def granted_snapshot(vue="conversation", **overrides):
    snapshot = {
        "vue": vue,
        "acces": "accorde",
        "reglages": {"motion_reduite": False, "texte_seul": False},
        "moteur": {"etat": "en_cours", "provenance": "observe"},
        "progression": {"pourcentage": 40, "source": "b46"},
        "elements": [
            {"texte": "Résultat partiel", "visibilite": "visible",
             "media": "graphique de progression"},
            {"texte": "SECRET-MASQUE", "visibilite": "masque"},
        ],
        "lecture_active": False,
    }
    snapshot.update(overrides)
    return snapshot


class TabProjectionTests(unittest.TestCase):
    def test_all_four_tabs_and_immersive_status(self):
        expected = {
            "conversation": "Conversation",
            "projets": "Projets",
            "atelier": "Atelier",
            "profil": "Profil",
            "statut": "État en cours",
        }
        for vue in VUES:
            with self.subTest(vue=vue):
                out = project_accessibility(granted_snapshot(vue))
                self.assertEqual(out["schema"], SCHEMA)
                self.assertEqual(out["vue"]["cle"], vue)
                self.assertEqual(out["vue"]["libelle"], expected[vue])
                self.assertTrue(out["vue"]["identifiant"])
                self.assertEqual(out["acces"], "accorde")
                # Mission STOP control is always present and assertive.
                self.assertIn(CONTROLE_ARRET_MISSION, out["commandes"])

    def test_unknown_view_refused(self):
        for bad in ("parametres", "", None, 7):
            with self.subTest(vue=bad):
                with self.assertRaises(PresentationRefusal):
                    project_accessibility(granted_snapshot(vue=bad))

    def test_output_is_json_fixture_and_deterministic(self):
        snapshot = granted_snapshot()
        first = render_fixture(snapshot)
        self.assertEqual(json.loads(first)["vue"]["cle"], "conversation")
        # Same input => byte-identical fixture (pure, no reducer state).
        self.assertEqual(first, render_fixture(snapshot))
        self.assertEqual(first, render_fixture(snapshot))

    def test_pure_no_input_mutation(self):
        snapshot = granted_snapshot(lecture_active=True)
        frozen = copy.deepcopy(snapshot)
        project_accessibility(snapshot)
        self.assertEqual(snapshot, frozen)

    def test_unknown_top_level_key_refused(self):
        snapshot = granted_snapshot()
        snapshot["transitions_voix"] = [{"de": "ecoute", "a": "confirmation"}]
        # B22 reducer payloads are NOT accepted here.
        with self.assertRaisesRegex(PresentationRefusal, "unexpected keys"):
            project_accessibility(snapshot)


class EngineStateTests(unittest.TestCase):
    def test_unknown_engine_state_is_explicitly_unknown(self):
        out = project_accessibility(granted_snapshot(
            moteur={"etat": "transe_fugue", "provenance": "observe"}))
        self.assertEqual(out["moteur"]["etat_projete"], "inconnu")
        self.assertEqual(out["moteur"]["libelle"], INCONNU_LABEL)
        # Raw value preserved as data only, never rendered as a label.
        self.assertEqual(out["moteur"]["etat_brut"], "transe_fugue")

    def test_unprovenanced_engine_state_refused(self):
        for bad in ("devine", "modele", "", None):
            with self.subTest(provenance=bad):
                with self.assertRaisesRegex(PresentationRefusal, "provenance"):
                    project_accessibility(granted_snapshot(
                        moteur={"etat": "en_cours", "provenance": bad}))

    def test_observed_unknown_provenance_projects_unknown(self):
        out = project_accessibility(granted_snapshot(
            moteur={"etat": "en_cours", "provenance": "inconnu"}))
        self.assertEqual(out["moteur"]["etat_projete"], "inconnu")
        self.assertEqual(out["moteur"]["libelle"], INCONNU_LABEL)

    def test_known_engine_states_have_french_labels(self):
        labels = {}
        for etat in ("veille", "en_cours", "terminee", "bloquee", "arrete_mission"):
            out = project_accessibility(granted_snapshot(
                moteur={"etat": etat, "provenance": "observe"}))
            labels[etat] = out["moteur"]["libelle"]
            self.assertNotEqual(out["moteur"]["etat_projete"], "inconnu")
        self.assertEqual(len(set(labels.values())), len(labels))


class ProgressProvenanceTests(unittest.TestCase):
    def test_no_fake_progress_without_b46_source(self):
        for source in ("modele", "estime", "", None):
            with self.subTest(source=source):
                out = project_accessibility(granted_snapshot(
                    progression={"pourcentage": 75, "source": source}))
                self.assertIsNone(out["progression"])
                self.assertNotIn("75", json.dumps(out, ensure_ascii=False))

    def test_no_progress_on_unknown_engine_state(self):
        out = project_accessibility(granted_snapshot(
            moteur={"etat": "???_bizarre", "provenance": "observe"},
            progression={"pourcentage": 60, "source": "b46"}))
        self.assertIsNone(out["progression"])

    def test_b46_progress_passes_through_verbatim(self):
        out = project_accessibility(granted_snapshot(
            progression={"pourcentage": 0, "source": "b46"}))
        self.assertEqual(out["progression"], {"pourcentage": 0, "source": "b46"})
        out = project_accessibility(granted_snapshot(
            progression={"pourcentage": 100, "source": "b46"}))
        self.assertEqual(out["progression"], {"pourcentage": 100, "source": "b46"})

    def test_malformed_progress_refused(self):
        for bad in ({"pourcentage": 40.5, "source": "b46"},
                    {"pourcentage": -1, "source": "b46"},
                    {"pourcentage": 101, "source": "b46"},
                    {"pourcentage": "40", "source": "b46"},
                    {"pourcentage": True, "source": "b46"}):
            with self.subTest(progress=bad):
                with self.assertRaises(PresentationRefusal):
                    project_accessibility(granted_snapshot(progression=bad))


class StopSemanticsTests(unittest.TestCase):
    def test_playback_stop_distinct_from_mission_stop(self):
        out = project_accessibility(granted_snapshot(lecture_active=True))
        ids = {c["identifiant"] for c in out["commandes"]}
        labels = {c["libelle"] for c in out["commandes"]}
        self.assertEqual(ids, {"controle.arret-mission", "controle.arret-lecture"})
        self.assertEqual(labels, {"Arrêter la mission", "Arrêter la lecture"})
        self.assertEqual(len(labels), 2)
        for control in out["commandes"]:
            self.assertEqual(control["zone_dynanique"], "assertive")
            self.assertNotEqual(control["libelle"], "STOP")

    def test_playback_stop_absent_without_active_playback(self):
        out = project_accessibility(granted_snapshot(lecture_active=False))
        self.assertEqual(out["commandes"], [CONTROLE_ARRET_MISSION])

    def test_lecture_active_must_be_boolean(self):
        # Voice-session transitions belong to B22; only a reduced boolean here.
        for bad in ("true", 1, None, ["ecoute"]):
            with self.subTest(value=bad):
                with self.assertRaises(PresentationRefusal):
                    project_accessibility(granted_snapshot(lecture_active=bad))


class VisibilityTests(unittest.TestCase):
    def test_hidden_data_never_reaches_output(self):
        for reglages in ({"motion_reduite": False, "texte_seul": False},
                         {"motion_reduite": True, "texte_seul": True}):
            with self.subTest(reglages=reglages):
                out = project_accessibility(granted_snapshot(reglages=reglages))
                self.assertNotIn("SECRET-MASQUE",
                                 json.dumps(out, ensure_ascii=False))
                self.assertEqual(
                    [e["texte"] for e in out["contenu_visible"]],
                    ["Résultat partiel"])

    def test_revoked_hides_everything(self):
        out = project_accessibility(granted_snapshot(
            acces="revoque", elements=[
                {"texte": "visible-mais-revoque", "visibilite": "visible"},
                {"texte": "SECRET-MASQUE", "visibilite": "masque"},
            ]))
        serialized = json.dumps(out, ensure_ascii=False)
        self.assertNotIn("SECRET-MASQUE", serialized)
        self.assertNotIn("visible-mais-revoque", serialized)

    def test_bad_visibilite_refused(self):
        with self.assertRaises(PresentationRefusal):
            project_accessibility(granted_snapshot(
                elements=[{"texte": "x", "visibilite": "facultatif"}]))


class RevokedTests(unittest.TestCase):
    def test_revoked_projects_banner_only_for_every_view(self):
        for vue in VUES:
            with self.subTest(vue=vue):
                out = project_accessibility(granted_snapshot(
                    vue, acces="revoque"))
                self.assertEqual(out["bandeau"]["libelle"],
                                 "Accès révoqué — données non disponibles")
                self.assertEqual(out["bandeau"]["zone_dynanique"], "assertive")
                self.assertIsNone(out["moteur"])
                self.assertIsNone(out["progression"])
                self.assertEqual(out["contenu_visible"], [])
                self.assertEqual(out["commandes"], [])
                # The view label itself remains (static UI), data does not.
                self.assertEqual(out["vue"]["cle"], vue)

    def test_unknown_access_refused(self):
        with self.assertRaisesRegex(PresentationRefusal, "acces"):
            project_accessibility(granted_snapshot(acces="partiel"))


class AccessibilityModeTests(unittest.TestCase):
    def test_reduced_motion_static_presentation(self):
        out = project_accessibility(granted_snapshot(
            reglages={"motion_reduite": True, "texte_seul": False}))
        self.assertEqual(out["presentation"]["animations"], "statique")
        self.assertEqual(out["presentation"]["rafraichissement"], "statique")
        self.assertEqual(out["presentation"]["mode"], "standard")

    def test_default_animated_presentation(self):
        out = project_accessibility(granted_snapshot())
        self.assertEqual(out["presentation"]["animations"], "anime")
        self.assertEqual(out["presentation"]["rafraichissement"], "dynanique")

    def test_text_only_mode_drops_media(self):
        out = project_accessibility(granted_snapshot(
            reglages={"motion_reduite": False, "texte_seul": True}))
        self.assertEqual(out["presentation"]["mode"], "texte_seul")
        self.assertNotIn("graphique de progression",
                         json.dumps(out, ensure_ascii=False))
        self.assertEqual(
            out["contenu_visible"], [{"texte": "Résultat partiel"}])

    def test_standard_mode_keeps_media_alternative(self):
        out = project_accessibility(granted_snapshot())
        self.assertEqual(out["contenu_visible"][0]["media"],
                         "graphique de progression")

    def test_reglages_flags_must_be_booleans(self):
        for bad in ("oui", 1, None):
            with self.subTest(value=bad):
                with self.assertRaises(PresentationRefusal):
                    project_accessibility(granted_snapshot(
                        reglages={"motion_reduite": bad, "texte_seul": False}))


if __name__ == "__main__":
    unittest.main()
