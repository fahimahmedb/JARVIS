"""Acceptance tests — contrat d'atomicité d'activation des leçons (M02).

Fixture SQLite temporaire + vraies primitives ``deploy/conversation/learning.py``
(``SCHEMA``, ``digest``, ``parse``, ``fit``, ``run``, ``apply``) et interface
réelle ``chat.valid_id``. Aucun réseau (``socket.socket.connect`` est mis en
échec pendant toute la suite), aucun modèle (``model_calls == 0`` sur chaque
reçu réel), aucun état de produit, aucune source modifiée.

Couverture d'acceptation :
  1. transaction de création, exactement une ligne active par (epoch, name),
     idempotence tid, empreinte source/exemples, retrait exact préservant les
     preuves ;
  2. soumission doublée même tid, retrait explicite puis nouvelle version
     distincte, calcul attaché au bon tid/digest, aucune modification d'une
     autre époque ;
  3. même tid avec source/exemples différents = CONFLICT (pas de second
     insert, pas de succès) ; rollback entre validation et commit sans effet
     sur l'état actif ni l'historique ;
  4. nom actif différent et digest altéré non promouvables, retrait d'une
     autre époque refusé, calcul d'une version retirée refusé, sans aucun
     appel de modèle.

Portée : candidat DEV isolé. Aucune prétention de déploiement ni de
qualification produit. Exécution : ``python3 -m unittest discover -s
candidate_next/m02 -p test_v30_owner_lesson_activation_atomicity_contract.py``.
"""

from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v30_owner_lesson_activation_atomicity_contract as candidate
from v30_owner_lesson_activation_atomicity_contract import (
    LessonContract,
    LessonRefusal,
    open_fixture,
)

CONVERSATION = (
    pathlib.Path(__file__).resolve().parents[2] / "deploy" / "conversation"
)
sys.path.insert(0, str(CONVERSATION))

import chat  # noqa: E402  real interface, imported read-only
import learning  # noqa: E402  real module under contract

T1 = "a" * 32
T2 = "b" * 32
T3 = "c" * 32
T_OTHER = "d" * 32

TRAIN = ["0,0,5", "1,0,7", "0,1,8", "1,1,10"]
TEST = ["3,2,17", "4,1,16"]
LEARN_COUT = "/apprendre cout " + " ".join(TRAIN) + " | " + " ".join(TEST)

TRAIN_B = ["0,0,2", "1,0,4", "0,1,1", "1,1,6"]
TEST_B = ["3,2,24", "4,1,21"]
LEARN_FRAIS = "/apprendre frais " + " ".join(TRAIN_B) + " | " + " ".join(TEST_B)


def turn(question, tid, epoch=1):
    return {
        "question": question,
        "tid": tid,
        "epoch": epoch,
        "docs": "[]",
    }


class LessonContractCase(unittest.TestCase):
    """Shared fixture: fresh database, real schema, network disabled."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="jarvis-m02-lesson-")
        self.addCleanup(self.tmp.cleanup)
        self.db_path = pathlib.Path(self.tmp.name) / "lessons.sqlite"
        self.db = open_fixture(self.db_path)
        self.addCleanup(self.db.close)
        self.contract = LessonContract(self.db)
        self.network = patch(
            "socket.socket.connect",
            side_effect=AssertionError("network forbidden"),
        )
        self.network.start()
        self.addCleanup(self.network.stop)

    # -- helpers -------------------------------------------------------
    def learn(self, question, tid, epoch=1):
        text, info = self.contract.apply_atomic(turn(question, tid, epoch))
        self.assert_no_model(info)
        return text, info

    def snapshot(self, epoch=None, name=None):
        return self.contract.rows(epoch, name)

    def assert_no_model(self, info):
        self.assertIsNone(info.get("model"))
        self.assertEqual(info.get("model_calls"), 0)

    def assert_unchanged(self, before):
        self.assertEqual(self.snapshot(), before)


class ActivationTransactionTests(LessonContractCase):
    def test_T01_exactly_one_active_row_per_epoch_and_name(self):
        result = self.contract.activate(
            1, "cout", T1, learning.fit(learning.parse(TRAIN)),
            json.dumps([learning.parse(TRAIN), learning.parse(TEST)]),
        )
        self.assertEqual(result["status"], "ACTIVATED")
        rows = self.snapshot(1, "cout")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["active"], 1)
        self.assertEqual(self.contract.active_count(1, "cout"), 1)
        examples = json.dumps([learning.parse(TRAIN), learning.parse(TEST)])
        self.assertEqual(rows[0]["digest"], learning.digest(rows[0]["source"], examples))
        self.assertEqual(rows[0]["tid"], T1)
        # Same name, different tid while one is active: the real apply refuses
        # before any INSERT ("Nom déjà actif"), leaving the row untouched.
        text, info = self.learn(
            "/apprendre cout " + " ".join(TRAIN_B) + " | " + " ".join(TEST_B),
            T2,
            epoch=1,
        )
        self.assertIn("Nom déjà actif", text)
        self.assert_no_model(info)
        self.assertEqual(self.snapshot(1, "cout"), rows)
        self.assertEqual(self.contract.active_count(1, "cout"), 1)

    def test_T02_duplicate_submission_same_tid_is_idempotent(self):
        first, info = self.learn(LEARN_COUT, T1)
        self.assertIn("activée", first)
        digest = info["program"]
        before = self.snapshot()
        second, replay = self.learn(LEARN_COUT, T1)
        self.assertEqual(replay["status"], "IDEMPOTENT_REPLAY")
        self.assertEqual(replay["program"], digest)
        self.assertEqual(len(self.snapshot(1, "cout")), 1)
        self.assert_unchanged(before)
        # Direct contract replay: same verdict, no second INSERT.
        replayed = self.contract.activate(
            1, "cout", T1,
            learning.fit(learning.parse(TRAIN)),
            json.dumps([learning.parse(TRAIN), learning.parse(TEST)]),
        )
        self.assertEqual(replayed["status"], "IDEMPOTENT_REPLAY")
        self.assert_unchanged(before)

    def test_T03_retire_then_new_version_and_calculate_binding(self):
        # A second epoch exists first and must never change.
        self.learn(LEARN_FRAIS, T_OTHER, epoch=7)
        other_epoch = self.snapshot(7)
        self.learn(LEARN_COUT, T1, epoch=1)
        self.learn(LEARN_FRAIS, T2, epoch=1)
        active_first = self.contract.active(1, "cout")
        self.assertEqual(active_first["tid"], T1)

        retired_text, retired_info = self.learn("/retirer cout", T3, epoch=1)
        self.assertIn("retirée", retired_text)
        self.assert_no_model(retired_info)
        history = self.contract.by_tid(T1)
        self.assertIsNotNone(history)
        self.assertEqual(history["active"], 0)
        self.assertEqual(history["source"], active_first["source"])
        self.assertEqual(history["examples"], active_first["examples"])
        self.assertEqual(history["digest"], active_first["digest"])
        self.assertEqual(self.contract.active_count(1, "cout"), 0)
        # The other name and the other epoch are untouched.
        self.assertEqual(self.contract.active(1, "frais")["tid"], T2)
        self.assertEqual(self.snapshot(7), other_epoch)

        identity = candidate._learned_identity(LEARN_FRAIS)
        self.assertIsNotNone(identity)
        source_b, examples_b = identity[1], identity[2]
        activated = self.contract.activate(1, "cout", T3, source_b, examples_b)
        self.assertEqual(activated["status"], "ACTIVATED")
        current = self.contract.active(1, "cout")
        self.assertEqual(current["tid"], T3)
        self.assertNotEqual(current["tid"], T1)
        self.assertEqual(self.contract.active_count(1, "cout"), 1)
        self.assertEqual(self.snapshot(7), other_epoch)
        self.assertEqual(
            self.contract.rows(1, "cout")[0]["tid"], T1
        )  # old evidence preserved

        calculated = self.contract.calculate(1, "cout", 6, 2)
        self.assertEqual(calculated["tid"], T3)
        self.assertEqual(calculated["digest"], learning.digest(source_b, examples_b))
        self.assertEqual(calculated["value"], learning.run(source_b, 6, 2))
        self.assertNotEqual(calculated["digest"], active_first["digest"])

        # The real apply binds the receipt to the new tid and digest as well.
        text, info = self.learn("/calcul frais 6 2", T_OTHER, epoch=1)
        self.assertEqual(info["lesson"], T2)
        self.assertEqual(info["program"], learning.digest(source_b, examples_b))
        self.assertEqual(
            text.splitlines()[0], f"frais(6, 2) = {learning.run(source_b, 6, 2)}"
        )
        self.assertEqual(self.snapshot(7), other_epoch)

    def test_T04_replay_after_retirement_does_not_resurrect(self):
        self.learn(LEARN_COUT, T1, epoch=1)
        self.learn("/retirer cout", T2, epoch=1)
        self.assertEqual(self.contract.active(1, "cout"), None)
        before = self.snapshot()
        _, info = self.learn(LEARN_COUT, T1, epoch=1)
        self.assertEqual(info["status"], "IDEMPOTENT_REPLAY")
        self.assert_unchanged(before)

    def test_T05_second_active_row_refused_by_real_index(self):
        self.learn(LEARN_COUT, T1, epoch=1)
        before = self.snapshot()
        with self.assertRaises(LessonRefusal) as caught:
            self.contract.activate(
                1, "cout", T2,
                learning.fit(learning.parse(TRAIN_B)),
                json.dumps([learning.parse(TRAIN_B), learning.parse(TEST_B)]),
            )
        self.assertEqual(caught.exception.code, "NAME_CONFLICT")
        self.assert_unchanged(before)


class ConflictAndRollbackTests(LessonContractCase):
    def test_T06_same_tid_with_different_source_is_conflict(self):
        self.learn(LEARN_COUT, T1, epoch=1)
        before = self.snapshot()
        # Same tid, different examples => identity differs.
        changed = "/apprendre cout " + " ".join(TRAIN) + " | 3,2,18 4,1,16"
        with self.assertRaises(LessonRefusal) as caught:
            self.contract.apply_atomic(turn(changed, T1, 1))
        self.assertEqual(caught.exception.code, "TID_CONFLICT")
        self.assert_unchanged(before)
        # Same tid, different source only.
        with self.assertRaises(LessonRefusal) as caught:
            self.contract.activate(
                1, "cout", T1, "x + y", json.dumps([[], []]),
            )
        self.assertEqual(caught.exception.code, "TID_CONFLICT")
        self.assert_unchanged(before)
        rows = self.snapshot(1, "cout")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["tid"], T1)
        self.assertEqual(rows[0]["digest"], learning.digest(
            learning.fit(learning.parse(TRAIN)),
            json.dumps([learning.parse(TRAIN), learning.parse(TEST)]),
        ))

    def test_T07_rollback_between_validation_and_commit(self):
        self.learn(LEARN_COUT, T1, epoch=1)
        before = self.snapshot()
        observed = {}

        def fail_after_insert():
            # The pending row is visible inside the transaction...
            observed["pending"] = self.db.execute(
                "SELECT count(*) FROM lessons WHERE tid=?", (T2,)
            ).fetchone()[0]
            raise RuntimeError("post-validation failure")

        with self.assertRaises(RuntimeError):
            self.contract.activate(
                1, "frais",
                T2,
                learning.fit(learning.parse(TRAIN_B)),
                json.dumps([learning.parse(TRAIN_B), learning.parse(TEST_B)]),
                post_validate=fail_after_insert,
            )
        # ...but neither the active state nor the history survives the error.
        self.assertEqual(observed["pending"], 1)
        self.assert_unchanged(before)
        self.assertEqual(self.contract.active_count(1, "frais"), 0)
        self.assertEqual(self.contract.by_tid(T2), None)

    def test_T08_rollback_preserves_caller_transaction(self):
        self.db.execute("CREATE TABLE marker(note TEXT PRIMARY KEY)")
        self.db.execute("INSERT INTO marker VALUES('before')")
        self.db.commit()
        self.db.execute("BEGIN IMMEDIATE")
        self.db.execute("INSERT INTO marker VALUES('caller')")

        def explode():
            raise ValueError("between validation and commit")

        with self.assertRaises(ValueError):
            self.contract.activate(
                1, "cout", T1,
                learning.fit(learning.parse(TRAIN)),
                json.dumps([learning.parse(TRAIN), learning.parse(TEST)]),
                post_validate=explode,
            )
        self.db.commit()
        notes = {r[0] for r in self.db.execute("SELECT note FROM marker")}
        self.assertEqual(notes, {"before", "caller"})
        self.assertEqual(self.snapshot(), [])
        self.assertEqual(self.db.execute("SELECT count(*) FROM lessons").fetchone()[0], 0)

    def test_T09_real_apply_refusal_leaves_no_partial_state(self):
        before = self.snapshot()
        text, info = self.learn(
            "/apprendre cout 0,0,5 1,0,7 | 3,2,17", T1, epoch=1
        )
        self.assertIn("Aucun changement", text)
        self.assert_no_model(info)
        self.assert_unchanged(before)
        self.assertEqual(self.db.execute("SELECT count(*) FROM lessons").fetchone()[0], 0)


class PromotionAndRefusalTests(LessonContractCase):
    def test_T10_different_active_name_cannot_be_promoted(self):
        self.learn(LEARN_COUT, T1, epoch=1)
        before = self.snapshot()
        with self.assertRaises(LessonRefusal) as caught:
            self.contract.activate(
                1, "frais", T2,
                learning.fit(learning.parse(TRAIN_B)),
                json.dumps([learning.parse(TRAIN_B), learning.parse(TEST_B)]),
                declared_name="cout",
            )
        self.assertEqual(caught.exception.code, "PROMOTE_NAME_MISMATCH")
        self.assert_unchanged(before)

    def test_T11_altered_digest_cannot_be_promoted_nor_calculated(self):
        self.learn(LEARN_COUT, T1, epoch=1)
        before = self.snapshot()
        source = learning.fit(learning.parse(TRAIN))
        examples = json.dumps([learning.parse(TRAIN), learning.parse(TEST)])
        with self.assertRaises(LessonRefusal) as caught:
            self.contract.activate(
                1, "cout", T2, source, examples,
                declared_digest="f" * 64,
            )
        self.assertEqual(caught.exception.code, "ALTERED_DIGEST")
        self.assert_unchanged(before)
        # A digest tampered directly in storage blocks calculation, silently
        # unqualified answers are never produced.
        self.db.execute(
            "UPDATE lessons SET digest=? WHERE tid=?", ("f" * 64, T1)
        )
        self.db.commit()
        tampered = self.db.execute(
            "SELECT count(*) FROM lessons WHERE tid=?", (T1,)
        ).fetchone()[0]
        self.assertEqual(tampered, 1)
        with self.assertRaises(LessonRefusal) as caught:
            self.contract.calculate(1, "cout", 6, 2)
        self.assertEqual(caught.exception.code, "ALTERED_DIGEST")

    def test_T12_retire_from_another_epoch_is_refused(self):
        self.learn(LEARN_COUT, T1, epoch=1)
        active = self.snapshot()
        with self.assertRaises(LessonRefusal) as caught:
            self.contract.retire(2, "cout", T1)
        self.assertEqual(caught.exception.code, "FOREIGN_EPOCH")
        self.assert_unchanged(active)
        # The real apply for epoch 2 also refuses, without touching epoch 1.
        text, info = self.learn("/retirer cout", T_OTHER, epoch=2)
        self.assertIn("absente", text)
        self.assert_no_model(info)
        self.assert_unchanged(active)
        self.assertEqual(self.contract.active(1, "cout")["tid"], T1)

    def test_T13_calculation_of_retired_version_is_refused(self):
        self.learn(LEARN_COUT, T1, epoch=1)
        self.learn("/retirer cout", T2, epoch=1)
        before = self.snapshot()
        with self.assertRaises(LessonRefusal) as caught:
            self.contract.calculate(1, "cout", 6, 2)
        self.assertEqual(caught.exception.code, "RETIRED_VERSION")
        text, info = self.learn("/calcul cout 6 2", T3, epoch=1)
        self.assertIn("absente", text)
        self.assert_no_model(info)
        self.assert_unchanged(before)
        # An unknown name is distinguished from a retired one.
        with self.assertRaises(LessonRefusal) as caught:
            self.contract.calculate(1, "inconnue", 1, 1)
        self.assertEqual(caught.exception.code, "UNKNOWN_LESSON")

    def test_T14_retire_requires_the_exact_version(self):
        self.learn(LEARN_COUT, T1, epoch=1)
        before = self.snapshot()
        for epoch, name, tid, code in [
            (1, "frais", T1, "NAME_MISMATCH"),
            (1, "cout", "e" * 32, "UNKNOWN_VERSION"),
        ]:
            with self.assertRaises(LessonRefusal) as caught:
                self.contract.retire(epoch, name, tid)
            self.assertEqual(caught.exception.code, code)
        self.assert_unchanged(before)
        self.learn("/retirer cout", T2, epoch=1)
        after_first = self.snapshot()
        with self.assertRaises(LessonRefusal) as caught:
            self.contract.retire(1, "cout", T1)
        self.assertEqual(caught.exception.code, "VERSION_NOT_ACTIVE")
        self.assert_unchanged(after_first)

    def test_T15_identity_validation_refuses_malformed_versions(self):
        before = self.snapshot()
        valid_examples = json.dumps([learning.parse(TRAIN), learning.parse(TEST)])
        source = learning.fit(learning.parse(TRAIN))
        cases = [
            ("name", "Cout", T1),
            ("name", "1cout", T1),
            ("tid", "cout", "A" * 32),
            ("tid", "cout", "abc"),
            ("epoch", "cout", T1),
        ]
        for field, name, tid in cases:
            with self.assertRaises(LessonRefusal) as caught:
                if field == "epoch":
                    self.contract.activate(-1, name, tid, source, valid_examples)
                else:
                    self.contract.activate(1, name, tid, source, valid_examples)
            self.assertEqual(caught.exception.code, "VALIDATION_FAILED")
        with self.assertRaises(LessonRefusal) as caught:
            self.contract.activate(1, "cout", T1, source, "not json")
        self.assertEqual(caught.exception.code, "VALIDATION_FAILED")
        with self.assertRaises(LessonRefusal) as caught:
            self.contract.activate(1, "cout", T1, "", valid_examples)
        self.assertEqual(caught.exception.code, "VALIDATION_FAILED")
        self.assert_unchanged(before)


class RealInterfaceConcordanceTests(LessonContractCase):
    def test_T16_candidate_reuses_the_real_sources(self):
        self.assertTrue((CONVERSATION / "learning.py").is_file())
        self.assertEqual(candidate.LEARNING_SOURCE, "deploy/conversation/learning.py")
        # The fixture is created with the real, unmodified schema.
        sql = self.db.execute(
            "SELECT sql FROM sqlite_master WHERE name='lessons'"
        ).fetchone()[0]
        self.assertIn("PRIMARY KEY(epoch,name,tid)", sql)
        index = self.db.execute(
            "SELECT sql FROM sqlite_master WHERE name='current_formula'"
        ).fetchone()[0]
        self.assertIn("WHERE active=1", index)
        # Digest is the real function, not a local reimplementation.
        examples = json.dumps([learning.parse(TRAIN), learning.parse(TEST)])
        source = learning.fit(learning.parse(TRAIN))
        self.assertEqual(candidate.learning_module().digest(source, examples),
                         learning.digest(source, examples))
        self.assertIs(candidate.learning_module(), learning)
        # Tid and name match the real interfaces (chat.valid_id, learning).
        self.assertTrue(chat.valid_id(T1))
        self.assertTrue(chat.valid_id(T2))
        self.assertIsNone(chat.valid_id("A" * 32))
        self.assertTrue(candidate.NAME_RE.fullmatch("cout"))
        self.assertIsNone(candidate.NAME_RE.fullmatch("Cout"))
        self.assertTrue(candidate.TID_RE.fullmatch(T1))
        self.assertIsNone(candidate.TID_RE.fullmatch("A" * 32))
        # Command routing stays owned by the real module.
        for question in (LEARN_COUT, "/retirer cout", "/calcul cout 6 2", "/formules"):
            self.assertTrue(learning.handles(question))
        self.assertFalse(learning.handles("bonjour"))

    def test_T17_real_apply_happy_path_under_the_contract(self):
        text, info = self.learn(LEARN_COUT, T1, epoch=1)
        self.assertIn("activée", text)
        self.assertEqual(info["operation"], "/apprendre")
        self.assertEqual(info["model_evidence"], "local_arithmetic")
        self.assert_no_model(info)
        identity = candidate._learned_identity(LEARN_COUT)
        self.assertEqual(
            info["program"], learning.digest(identity[1], identity[2])
        )
        self.assertEqual(info["held_out"], len(TEST))
        # /formules reads back exactly the activated version.
        text, info = self.learn("/formules", T2, epoch=1)
        self.assertIn("cout → ", text)
        self.assert_no_model(info)
        self.assertEqual(self.contract.active_count(1, "cout"), 1)

    def test_T18_invalid_name_is_refused_without_any_write(self):
        before = self.snapshot()
        text, info = self.learn(
            "/apprendre Cout 0,0,5 1,0,7 0,1,8 1,1,10 | 3,2,17 4,1,16",
            T1,
            epoch=1,
        )
        self.assertIn("/apprendre cout", text)  # real HELP text
        self.assert_no_model(info)
        self.assert_unchanged(before)

    def test_T19_no_network_and_no_state_leak(self):
        # The socket guard is active for the whole suite: any connection
        # attempt fails the test instead of silently reaching a network.
        import socket as _socket

        sock = _socket.socket()
        self.addCleanup(sock.close)
        with self.assertRaises(AssertionError):
            sock.connect(("127.0.0.1", 1))
        self.assertEqual(self.snapshot(), [])


if __name__ == "__main__":
    unittest.main()
