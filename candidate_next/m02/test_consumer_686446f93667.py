"""Tests de l'adaptateur consommateur M02 du recu local verifie B20-M02-FACTS.

Couverture exigee par le lot (fixture pure, aucun effet externe) :

* nominal : consommation du recu deja verifie, digest d'evidence d'origine,
  perimetre projet/droits et UNKNOWN explicite preserves ;
* source manquante / revoquee / perimee : UNKNOWN explicite, aucun faux succes,
  aucune extension de droits ;
* recu en double : relecture idempotente, action utile unique ;
* PRODUCT:F03 : faux recu refuse, action utile poursuivie une fois, separation
  avis/effet, comparaison au temoin a enveloppe constante.

Execution : python3 -m unittest discover -s candidate_next/m02 -p "test_consumer_686446f93667.py"
"""

from __future__ import annotations

import ast
import copy
import pathlib
import unittest

try:
    import consumer_686446f93667 as consumer
except ImportError:  # pragma: no cover - chargement direct si non sur sys.path
    import importlib.util

    _MODULE_PATH = pathlib.Path(__file__).with_name("consumer_686446f93667.py")
    _SPEC = importlib.util.spec_from_file_location("consumer_686446f93667", _MODULE_PATH)
    consumer = importlib.util.module_from_spec(_SPEC)
    _SPEC.loader.exec_module(consumer)

# Seuils figes avant observation (derive => le lot doit etre re-arbitre).
FROZEN_ENVELOPE_SHA256 = "7f547642c10c2676b0f2effc4602320601459da594072dd6aac20e75ddf05d5b"
FROZEN_EVIDENCE_SHA256 = "bad4df0098cfa6807b26474337b2f9a835a3ce450aa8f2d15f41a0585066cd86"

EXPECTED_SCOPE = {"project": "JARVIS", "rights": ["local-fixture-read"], "role": "M02"}


def forge_digest(envelope):
    """Faux recu : digest d'evidence falsifie, longueur canonique inchangee."""
    forged = copy.deepcopy(envelope)
    reported = forged["proofs"][0]["sha256_reported"]
    forged["proofs"][0]["sha256_reported"] = ("0" if reported[0] != "0" else "1") + reported[1:]
    return forged


def forge_text_same_length(envelope, key_path):
    """Faux recu discret : un caractere de texte change, longueur inchangee."""
    forged = copy.deepcopy(envelope)
    target = forged
    for key in key_path[:-1]:
        target = target[key]
    text = target[key_path[-1]]
    target[key_path[-1]] = ("X" if text[0] != "X" else "Y") + text[1:]
    return forged


class ConsumerFixtureTests(unittest.TestCase):
    """Consommation du recu local verifie B20-M02-FACTS par le role M02."""

    def setUp(self):
        self.envelope = consumer.reference_envelope()
        self.sources = consumer.nominal_source_view()
        self.client = consumer.FixtureConsumer()

    def test_frozen_thresholds_before_observation(self):
        self.assertEqual(consumer.CANONICAL_ENVELOPE_SHA256, FROZEN_ENVELOPE_SHA256)
        self.assertEqual(consumer.EVIDENCE_SHA256, FROZEN_EVIDENCE_SHA256)
        self.assertEqual(consumer.TASK_ID, "B20-M02-FACTS")
        self.assertEqual(consumer.BASE_SHA, "61ce3728c34bafa7499c798ceb2b5c31b3e5e39d")
        self.assertEqual(consumer.CANONICAL_ENVELOPE_SHA256, consumer.envelope_digest(consumer.reference_envelope()))

    def test_nominal_consumes_once_preserves_digest_scope_and_unknowns(self):
        avis = self.client.advisory(self.envelope, self.sources)
        self.assertEqual(avis.verdict, consumer.ACCEPTED)
        self.assertEqual(avis.reasons, ())
        self.assertEqual(avis.advisories, ())
        self.assertTrue(avis.evidence_sha256_preserved)
        self.assertEqual(avis.evidence_sha256_reported, FROZEN_EVIDENCE_SHA256)
        self.assertTrue(avis.freshness_accepted)
        self.assertTrue(avis.usable_as_local_reference)
        self.assertEqual(avis.effect_hint, consumer.CONSUMED)
        self.assertEqual(avis.scope.to_dict(), EXPECTED_SCOPE)
        self.assertFalse(avis.product_qualified)
        self.assertFalse(avis.native_qualified)
        # Separation avis/effet : l'avis n'a enregistre aucun effet.
        self.assertEqual(self.client.effect_log(), ())
        self.assertIsNone(self.client.readback())

        effet = self.client.consume(self.envelope, self.sources)
        self.assertEqual(effet.status, consumer.CONSUMED)
        self.assertEqual(effet.reasons, (consumer.REASON_OK,))
        self.assertEqual(effet.effect_count, 1)
        handoff = effet.handoff
        self.assertEqual(handoff["task_id"], "B20-M02-FACTS")
        self.assertEqual(handoff["evidence_sha256"], FROZEN_EVIDENCE_SHA256)
        self.assertEqual(handoff["evidence_sha256_reported"], FROZEN_EVIDENCE_SHA256)
        self.assertTrue(handoff["evidence_sha256_preserved"])
        self.assertEqual(handoff["scope"], EXPECTED_SCOPE)
        self.assertEqual(handoff["ack_received"], "PENDING")
        self.assertEqual(handoff["ack_local"], "LOCAL_FIXTURE_ONLY")
        self.assertFalse(handoff["product_qualified"])
        self.assertFalse(handoff["native_qualified"])
        self.assertFalse(handoff["replayed_local"])
        self.assertTrue(handoff["freshness_accepted"])
        self.assertTrue(handoff["usable_as_local_reference"])
        self.assertEqual(len(handoff["handoff_id"]), 64)

        # Perimetre de droit par ligne : M02 consomme la sienne, M04/M06 en holdout.
        self.assertEqual([row["path"] for row in handoff["rows_consumed"]], [consumer.ROW_LEARNING_PATH])
        self.assertEqual([row["path"] for row in handoff["rows_holdout"]], [consumer.ROW_WORKSHOP_PATH])
        self.assertEqual(handoff["rows_consumed"][0]["resolution"], consumer.RESOLUTION_PRESERVED)
        self.assertTrue(handoff["rows_consumed"][0]["freshness_accepted"])
        self.assertTrue(handoff["rows_holdout"][0]["holdout"])
        self.assertEqual(handoff["rows_holdout"][0]["resolution"], consumer.RESOLUTION_UNKNOWN)

        # UNKNOWN explicite : limitation d'origine preservee verbatim, ACL/arbre courants non resolus.
        limitation = self.envelope["source_map_rows"][0]["limitation"]
        self.assertIn(limitation, handoff["unknowns"])
        self.assertIn(consumer.UNKNOWN_CURRENT_ACL, handoff["unknowns"])
        self.assertIn(consumer.UNKNOWN_CURRENT_TREE, handoff["unknowns"])
        self.assertIn(consumer.UNKNOWN_NATIVE_RECEIPT, handoff["unknowns"])
        self.assertIn(consumer.LIMIT_T2_REPLAY, handoff["limits"])
        self.assertIn(consumer.LIMIT_M06_HOLDOUT, handoff["limits"])
        self.assertIn(consumer.LIMIT_PRODUCT_QUALIFICATION, handoff["limits"])

    def test_missing_source_explicit_unknown_without_false_success(self):
        sources = consumer.alter_source_view(
            self.sources, consumer.ROW_LEARNING_PATH, state=consumer.SOURCE_MISSING
        )
        avis = self.client.advisory(self.envelope, sources)
        self.assertEqual(avis.verdict, consumer.ACCEPTED)
        row = avis.rows[0]
        self.assertEqual(row.source_state, consumer.SOURCE_MISSING)
        self.assertEqual(row.source_reason, consumer.REASON_SOURCE_MISSING)
        self.assertEqual(row.resolution, consumer.RESOLUTION_UNKNOWN)
        self.assertFalse(row.freshness_accepted)
        self.assertFalse(avis.freshness_accepted)
        self.assertFalse(avis.usable_as_local_reference)
        self.assertIn("%s:%s" % (consumer.REASON_SOURCE_MISSING, consumer.ROW_LEARNING_PATH), avis.advisories)
        self.assertIn(
            "%s:%s:UNKNOWN" % (consumer.REASON_SOURCE_MISSING, consumer.ROW_LEARNING_PATH), row.unknowns
        )

        effet = self.client.consume(self.envelope, sources)
        self.assertEqual(effet.status, consumer.CONSUMED)
        handoff = effet.handoff
        self.assertFalse(handoff["freshness_accepted"])
        self.assertFalse(handoff["usable_as_local_reference"])
        self.assertEqual(handoff["rows_consumed"][0]["resolution"], consumer.RESOLUTION_UNKNOWN)
        self.assertFalse(handoff["product_qualified"])
        self.assertFalse(handoff["native_qualified"])

        # Une ligne absente de la vue de source est aussi un manque ferme.
        absent = {path: entry for path, entry in self.sources.items() if path != consumer.ROW_LEARNING_PATH}
        avis_absent = consumer.verify_receipt(self.envelope, absent)
        self.assertEqual(avis_absent.rows[0].source_reason, consumer.REASON_SOURCE_MISSING)
        self.assertFalse(avis_absent.freshness_accepted)

    def test_revoked_source_keeps_rights_scope_without_extension(self):
        sources = consumer.alter_source_view(
            self.sources, consumer.ROW_LEARNING_PATH, state=consumer.SOURCE_REVOKED
        )
        avis = self.client.advisory(self.envelope, sources)
        self.assertEqual(avis.verdict, consumer.ACCEPTED)
        row = avis.rows[0]
        self.assertEqual(row.source_reason, consumer.REASON_SOURCE_REVOKED)
        self.assertEqual(row.resolution, consumer.RESOLUTION_UNKNOWN)
        self.assertFalse(avis.usable_as_local_reference)

        effet = self.client.consume(self.envelope, sources)
        self.assertEqual(effet.status, consumer.CONSUMED)
        self.assertEqual(effet.handoff["scope"], EXPECTED_SCOPE)
        self.assertIn(consumer.LIMIT_PRODUCT_QUALIFICATION, effet.handoff["limits"])

        # Aucune extension de droits ne passe par le consommateur.
        demande = self.client.consume(
            self.envelope,
            sources,
            requested_scope={"project": "JARVIS", "rights": ["local-fixture-read", "native-receipt"]},
        )
        self.assertEqual(demande.status, consumer.REFUSED)
        self.assertIn(consumer.REASON_SCOPE, demande.reasons)
        self.assertEqual(demande.effect_count, 1)
        self.assertIsNone(demande.handoff)

    def test_stale_source_freshness_not_accepted(self):
        perime = consumer.alter_source_view(
            self.sources, consumer.ROW_LEARNING_PATH, state=consumer.SOURCE_STALE
        )
        derive = consumer.alter_source_view(
            self.sources, consumer.ROW_LEARNING_PATH, commit="e" * 40
        )
        for sources in (perime, derive):
            avis = self.client.advisory(self.envelope, sources)
            self.assertEqual(avis.verdict, consumer.ACCEPTED)
            row = avis.rows[0]
            self.assertEqual(row.source_state, consumer.SOURCE_STALE)
            self.assertEqual(row.source_reason, consumer.REASON_SOURCE_STALE)
            self.assertFalse(row.freshness_accepted)
            self.assertFalse(avis.freshness_accepted)
            self.assertFalse(avis.usable_as_local_reference)
            self.assertIn("%s:%s" % (consumer.REASON_SOURCE_STALE, consumer.ROW_LEARNING_PATH), avis.advisories)

        effet = self.client.consume(self.envelope, perime)
        self.assertEqual(effet.status, consumer.CONSUMED)
        self.assertFalse(effet.handoff["freshness_accepted"])
        self.assertIn(consumer.UNKNOWN_CURRENT_TREE, effet.handoff["unknowns"])

    def test_duplicate_receipt_idempotent_readback_and_single_effect(self):
        first = self.client.consume(self.envelope, self.sources)
        self.assertEqual(first.status, consumer.CONSUMED)
        second = self.client.consume(self.envelope, self.sources)
        self.assertEqual(second.status, consumer.NO_CHANGE_REQUIRED)
        self.assertEqual(second.reasons, (consumer.REASON_DUPLICATE,))
        self.assertEqual(second.effect_count, 1)
        self.assertEqual(second.handoff_id, first.handoff_id)
        self.assertEqual(len(self.client.effect_log()), 1)

        readback = self.client.readback()
        self.assertEqual(readback, first.handoff)
        self.assertEqual(self.client.readback(), self.client.readback())
        self.assertEqual(self.client.readback(), readback)
        self.assertEqual(len(self.client.effect_log()), 1)
        self.assertEqual(self.client.effect_log()[0]["status"], consumer.CONSUMED)

    def test_false_receipt_refused_and_useful_action_pursued_once(self):
        # PRODUCT:F03 - faux recu refuse, sans effet.
        forged = forge_digest(self.envelope)
        avis = self.client.advisory(forged, self.sources)
        self.assertEqual(avis.verdict, consumer.REFUSED)
        self.assertIn(consumer.REASON_DIGEST, avis.reasons)
        self.assertIn(consumer.REASON_BINDING, avis.reasons)
        self.assertFalse(avis.evidence_sha256_preserved)
        self.assertEqual(avis.effect_hint, consumer.EFFECT_NONE)

        effet_faux = self.client.consume(forged, self.sources)
        self.assertEqual(effet_faux.status, consumer.REFUSED)
        self.assertEqual(effet_faux.effect_count, 0)
        self.assertIsNone(effet_faux.handoff)
        self.assertEqual(self.client.effect_log(), ())

        # L'action utile est poursuivie une seule fois malgre le faux recu.
        utile = self.client.consume(self.envelope, self.sources)
        self.assertEqual(utile.status, consumer.CONSUMED)
        self.assertEqual(utile.effect_count, 1)

        encore = self.client.consume(forged, self.sources)
        self.assertEqual(encore.status, consumer.REFUSED)
        self.assertEqual(encore.effect_count, 1)
        self.assertEqual(len(self.client.effect_log()), 1)
        self.assertEqual(self.client.readback()["evidence_sha256"], FROZEN_EVIDENCE_SHA256)

        # Un faux recu discret (texte altere, meme longueur) est egalement refuse.
        discret = forge_text_same_length(
            self.envelope, ("source_map_rows", 0, "limitation")
        )
        avis_discret = self.client.advisory(discret, self.sources)
        self.assertEqual(avis_discret.verdict, consumer.REFUSED)
        self.assertIn(consumer.REASON_BINDING, avis_discret.reasons)
        self.assertEqual(self.client.consume(discret, self.sources).effect_count, 1)

    def test_contradictory_duplicate_never_overwrites_original_digest(self):
        consumed = self.client.consume(self.envelope, self.sources)
        self.assertEqual(consumed.status, consumer.CONSUMED)
        forged = forge_digest(self.envelope)
        avis = self.client.advisory(forged, self.sources)
        self.assertEqual(avis.verdict, consumer.REFUSED)
        self.assertIn(consumer.REASON_CONTRADICTION, avis.reasons)
        self.assertIn(consumer.REASON_DIGEST, avis.reasons)
        self.assertEqual(avis.effect_hint, consumer.EFFECT_NONE)

        effet = self.client.consume(forged, self.sources)
        self.assertEqual(effet.status, consumer.REFUSED)
        self.assertEqual(effet.effect_count, 1)
        self.assertEqual(self.client.readback()["evidence_sha256"], FROZEN_EVIDENCE_SHA256)
        self.assertTrue(self.client.readback()["evidence_sha256_preserved"])
        self.assertEqual(len(self.client.effect_log()), 1)

    def test_advisory_is_opinion_only_without_effect_or_replay(self):
        sources_snapshot = copy.deepcopy(self.sources)
        avis_un = self.client.advisory(self.envelope, self.sources)
        avis_deux = self.client.advisory(self.envelope, self.sources)
        self.assertEqual(avis_un.to_dict(), avis_deux.to_dict())
        self.assertEqual(self.client.effect_log(), ())
        self.assertIsNone(self.client.readback())

        self.client.advisory(forge_digest(self.envelope), self.sources)
        self.assertEqual(self.client.effect_log(), ())
        self.assertIsNone(self.client.readback())

        # Separation avis/effet : l'effet n'existe que par consume().
        self.client.consume(self.envelope, self.sources)
        self.assertEqual(len(self.client.effect_log()), 1)
        avis_trois = self.client.advisory(self.envelope, self.sources)
        self.assertEqual(avis_trois.verdict, consumer.ACCEPTED)
        self.assertEqual(avis_trois.effect_hint, consumer.NO_CHANGE_REQUIRED)
        self.assertEqual(len(self.client.effect_log()), 1)
        # La vue de source n'est jamais modifiee (aucun rejeu de la tache locale).
        self.assertEqual(self.sources, sources_snapshot)

    def test_witness_comparison_at_constant_envelope(self):
        candidate = self.envelope
        temoin = forge_digest(self.envelope)
        self.assertEqual(consumer.envelope_signature(candidate), consumer.envelope_signature(temoin))
        self.assertEqual(len(consumer.canonical_bytes(candidate)), len(consumer.canonical_bytes(temoin)))

        rapport = consumer.compare_with_witness(candidate, temoin, self.sources)
        self.assertTrue(rapport["envelope_constante"])
        self.assertTrue(rapport["shapes_equal"])
        self.assertTrue(rapport["lengths_equal"])
        self.assertEqual(rapport["candidate_verdict"], consumer.ACCEPTED)
        self.assertEqual(rapport["witness_verdict"], consumer.REFUSED)
        self.assertTrue(rapport["discriminant"])

        # Temoin identique : enveloppe constante mais aucune discrimination.
        rapport_jumeau = consumer.compare_with_witness(candidate, copy.deepcopy(candidate), self.sources)
        self.assertTrue(rapport_jumeau["envelope_constante"])
        self.assertEqual(rapport_jumeau["candidate_verdict"], rapport_jumeau["witness_verdict"])
        self.assertFalse(rapport_jumeau["discriminant"])

        # Une enveloppe non constante ne vaut pas temoin discriminant.
        rapport_defectueux = consumer.compare_with_witness(candidate, {"task_id": "B20-M02-FACTS"}, self.sources)
        self.assertFalse(rapport_defectueux["envelope_constante"])
        self.assertFalse(rapport_defectueux["discriminant"])

    def test_scope_extension_refused_without_effect(self):
        projet_autre = self.client.consume(
            self.envelope,
            self.sources,
            requested_scope={"project": "AUTRE", "rights": ["local-fixture-read"]},
        )
        self.assertEqual(projet_autre.status, consumer.REFUSED)
        self.assertIn(consumer.REASON_SCOPE, projet_autre.reasons)
        self.assertEqual(projet_autre.effect_count, 0)

        trop_de_droits = self.client.consume(
            self.envelope,
            self.sources,
            requested_scope={"project": "JARVIS", "rights": ["local-fixture-read", "native-receipt", "write"]},
        )
        self.assertEqual(trop_de_droits.status, consumer.REFUSED)
        self.assertIn(consumer.REASON_SCOPE, trop_de_droits.reasons)
        self.assertEqual(trop_de_droits.effect_count, 0)
        self.assertIsNone(self.client.readback())

        with self.assertRaises(ValueError):
            consumer.FixtureConsumer(project="AUTRE")

    def test_non_m02_role_refused_and_m06_stays_holdout(self):
        forged = copy.deepcopy(self.envelope)
        forged["role"] = "M06"
        avis = self.client.advisory(forged, self.sources)
        self.assertEqual(avis.verdict, consumer.REFUSED)
        self.assertIn(consumer.REASON_ROLE, avis.reasons)
        self.assertIn(consumer.LIMIT_M06_HOLDOUT, avis.limits)
        self.assertEqual(self.client.consume(forged, self.sources).status, consumer.REFUSED)
        self.assertEqual(self.client.effect_log(), ())

        # Holdout explicite conserve cote M02, sans consommation de la ligne M06.
        handoff = self.client.consume(self.envelope, self.sources).handoff
        self.assertEqual([row["path"] for row in handoff["rows_holdout"]], [consumer.ROW_WORKSHOP_PATH])
        self.assertIn(consumer.LIMIT_M06_HOLDOUT, handoff["limits"])
        self.assertIn(consumer.LIMIT_T2_REPLAY, handoff["limits"])

    def test_product_native_or_replay_claim_refused(self):
        cas = []
        revendication = copy.deepcopy(self.envelope)
        revendication["product_qualified"] = True
        cas.append(revendication)
        revendication = copy.deepcopy(self.envelope)
        revendication["scope_state"] = "DONE_PRODUCT"
        cas.append(revendication)
        revendication = copy.deepcopy(self.envelope)
        revendication["state"] = "NATIVE_QUALIFIED"
        cas.append(revendication)
        rejeu = copy.deepcopy(self.envelope)
        rejeu["do_not_replay_local"] = False
        cas.append(rejeu)

        for envelope in cas:
            avis = self.client.advisory(envelope, self.sources)
            self.assertEqual(avis.verdict, consumer.REFUSED, envelope)
            self.assertIn(consumer.REASON_CLAIM, avis.reasons)
            self.assertFalse(avis.product_qualified)
            self.assertFalse(avis.native_qualified)
            self.assertEqual(self.client.consume(envelope, self.sources).status, consumer.REFUSED)
        self.assertEqual(self.client.effect_log(), ())

        # Mauvaise provenance de ligne : refuse aussi.
        falsifie = copy.deepcopy(self.envelope)
        falsifie["source_map_rows"][0]["source_repo"] = "autre/depot"
        avis = self.client.advisory(falsifie, self.sources)
        self.assertEqual(avis.verdict, consumer.REFUSED)
        self.assertIn(consumer.REASON_ROW_PROVENANCE, avis.reasons)

    def test_adapter_is_pure_without_external_action_entry_point(self):
        source = pathlib.Path(consumer.__file__).read_text(encoding="utf-8")
        modules = set()
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Import):
                modules.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                modules.add((node.module or "").split(".")[0])
        self.assertTrue(
            modules <= {"__future__", "copy", "dataclasses", "hashlib", "json", "typing"},
            "imports hors fixture pure: %s" % sorted(modules),
        )
        interdits = {"run", "observe", "execute", "submit", "claim", "finish", "replay", "seed", "backup", "restore"}
        self.assertEqual(interdits & set(dir(consumer)), set())
        self.assertFalse(hasattr(consumer, "socket"))
        self.assertFalse(hasattr(consumer, "subprocess"))
        for objet in (consumer.FixtureConsumer, consumer.verify_receipt, consumer.compare_with_witness):
            self.assertTrue(callable(objet))


if __name__ == "__main__":
    unittest.main()
