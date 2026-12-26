"""Contract tests with synthetic model outputs. No live credentials or inference."""

import contextlib
import copy
import json
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import chat
import skills_runtime as runtime
import workshop


class Workshop(unittest.TestCase):
    def setUp(self):
        stack = self.enterContext(contextlib.ExitStack())
        home = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        stack.enter_context(patch.object(chat, "HOME", home))
        chat.admin("init")
        self.request = {"target": "bilan", "id": secrets.token_hex(16), "auto": True}
        self.plan = {
            "target": "bilan",
            "blocks": ["acquis", "reste", "action", "source"],
            "verb": "Vérifier",
        }
        self.identity = {
            "model": chat.MODEL,
            "model_evidence": "local_peer_and_mapped_file",
        }
        self.model = stack.enter_context(
            patch.object(chat, "generate", side_effect=self.propose)
        )
        stack.enter_context(patch.object(chat, "ready", return_value=True))
        self.docs = runtime.frozen_docs("M05")

    def propose(self, messages, response_schema=None):
        answer = (
            runtime.encode(self.plan) if response_schema else "Exemple de référence."
        )
        return answer, {"total_tokens": 12}, self.identity

    def start(self):
        with chat.tx() as db:
            workshop.request(db, 1, self.request)
        self.assertTrue(workshop.step(chat))

    def status(self):
        with chat.tx() as db:
            return workshop.state(db, 1)[0]

    def decide(self, action):
        with chat.tx() as db:
            workshop.decide(db, 1, dict(action=action, id=self.request["id"]))

    def test_auto_and_undo(self):
        self.start()
        self.assertEqual(self.status()["status"], "live")
        with chat.tx() as db:
            text, meta = workshop.resolve(db, 1, "/jalon M05", self.docs)
            self.assertIn("Accès authentifié privé", text)
            self.assertIn("À établir", text)
            self.assertEqual(meta["model_calls"], 0)
            self.assertIsNone(
                workshop.resolve(db, 1, "/jalon M05 une question", self.docs)
            )
            self.assertIsNone(workshop.resolve(db, 1, "/jalon M05 suite", self.docs))
            workshop.request(db, 1, self.request)
        self.assertFalse(workshop.step(chat))
        self.assertEqual(self.model.call_count, 2)
        self.decide("undo")
        self.decide("undo")
        with self.assertRaises(workshop.Blocked):
            self.decide("publish")
        with chat.tx() as db:
            self.assertIsNone(workshop.resolve(db, 1, "/jalon M05", self.docs))

    def test_manual(self):
        self.request["auto"] = False
        self.start()
        self.assertEqual(self.status()["status"], "ready")
        self.decide("publish")
        self.decide("publish")
        self.assertEqual(self.status()["events"].count("live"), 1)

    def test_refuse_arbitrary_code(self):
        self.plan["command"] = "not permitted"
        self.start()
        self.assertEqual(self.status()["status"], "rejected")
        self.assertFalse((chat.HOME / "skills.git").exists())

    def test_refuse_unverified_model(self):
        self.identity["model_evidence"] = "unverified"
        self.start()
        self.assertEqual(self.status()["status"], "rejected")

    def test_stop_during_trial(self):
        def stop(*args, **kwargs):
            chat.admin("revoke")
            return self.propose(*args, **kwargs)

        self.model.side_effect = stop
        self.start()
        self.assertEqual(self.status()["status"], "revoked")
        self.assertEqual(self.model.call_count, 1)

    def test_tamper_before_promotion(self):
        self.request["auto"] = False
        self.start()
        with chat.tx() as db:
            db.execute("UPDATE trials SET plan=replace(plan,'Vérifier','Documenter')")
        with self.assertRaises(workshop.Blocked):
            self.decide("publish")

    def test_tamper_after_promotion(self):
        self.start()
        with chat.tx() as db:
            db.execute("UPDATE trials SET plan=replace(plan,'Vérifier','Documenter')")
            self.assertIsNone(workshop.resolve(db, 1, "/jalon M05", self.docs))
        self.assertEqual(self.status()["status"], "rolled_back")

    def test_learning_requires_verified_source(self):
        self.request.update(auto=False, learn_from="a" * 32)
        with patch.object(
            workshop.learning,
            "verified_packet",
            side_effect=workshop.learning.Unknown("UNKNOWN_NO_VERIFIED_FACT"),
        ):
            self.start()
        self.assertEqual(self.status()["status"], "unknown")
        self.assertEqual(self.status()["reason"], "UNKNOWN_NO_VERIFIED_FACT")
        with self.assertRaises(workshop.Blocked):
            self.decide("publish")

    def test_learning_tamper_before_after_promotion_and_recovery(self):
        self.request.update(auto=False, learn_from="a" * 32)
        packet = {
            "source_turn": "a" * 32,
            "verdict": "SOURCE_EXCERPTS_MATCHED",
            "project_truth": "UNKNOWN",
            "claims": [
                {
                    "text": "Fait exact cité.",
                    "witnesses": [
                        {
                            "source_number": 1,
                            "line": 4,
                            "start_byte": 20,
                            "end_byte": 36,
                            "path": "ETAT.md",
                            "commit": "b" * 40,
                        }
                    ],
                }
            ],
            "citations": [{"number": 1, "name": "ETAT.md@rev", "sha256": "c" * 64}],
        }
        with patch.object(
            workshop.learning, "verified_packet", return_value=packet
        ) as verified:
            self.start()
            self.assertEqual(self.status()["report"]["learning"], packet)
            with chat.tx() as db:
                original = db.execute(
                    "SELECT report FROM trials WHERE id=?", (self.request["id"],)
                ).fetchone()[0]
                changed = copy.deepcopy(json.loads(original))
                changed["learning"]["claims"][0]["text"] = "Fait non sourcé."
                db.execute(
                    "UPDATE trials SET report=? WHERE id=?",
                    (json.dumps(changed), self.request["id"]),
                )
            with self.assertRaises(workshop.Blocked):
                self.decide("publish")
            with chat.tx() as db:
                db.execute(
                    "UPDATE trials SET report=? WHERE id=?",
                    (original, self.request["id"]),
                )
            self.decide("publish")
            self.assertEqual(self.status()["status"], "live")

            # The read-only operator integrity check must revalidate the same
            # archived learning packet as promotion and native consumption.
            import skill_ops

            self.assertEqual(
                skill_ops.operate(chat.HOME)["versions"],
                {"bilan": self.request["id"]},
            )

            # A restart does not turn a previously checked packet into proof.
            chat.recover()
            altered = copy.deepcopy(packet)
            altered["claims"][0]["witnesses"][0]["line"] = 99
            verified.return_value = altered
            with self.assertRaises(workshop.Blocked):
                skill_ops.operate(chat.HOME)
            with chat.tx() as db:
                self.assertIsNone(workshop.resolve(db, 1, "/jalon M05", self.docs))
            self.assertEqual(self.status()["status"], "rolled_back")

    def test_recover(self):
        with chat.tx() as db:
            workshop.request(db, 1, self.request)
            workshop.change(db, self.request["id"], "building")
        chat.recover()
        self.assertFalse(workshop.step(chat))
        self.assertEqual(self.status()["status"], "interrupted")
        self.model.assert_not_called()

    def test_disable_on_stop(self):
        self.start()
        chat.admin("revoke")
        chat.admin("resume")
        with chat.tx() as db:
            self.assertEqual(workshop.state(db, chat.policy(db)["epoch"]), [])
            self.assertFalse(db.execute("SELECT count(*) FROM releases").fetchone()[0])

    def test_other_skills(self):
        for target in ("preuves", "suite"):
            self.request.update(id=secrets.token_hex(16), target=target)
            self.plan.update(target=target, blocks=list(runtime.TARGETS[target]))
            self.start()
            self.assertEqual(self.status()["status"], "live")

    def test_operator(self):
        import skill_ops

        self.start()
        key = self.request["id"]
        self.assertEqual(skill_ops.operate(chat.HOME)["versions"], {"bilan": key})
        with self.assertRaises(workshop.Blocked):
            skill_ops.operate(chat.HOME, "0" * 32)
        (chat.HOME / "skills.git" / "refs" / "heads" / "trial" / key).unlink()
        with self.assertRaises(subprocess.CalledProcessError):
            skill_ops.operate(chat.HOME)
        for _ in range(2):
            self.assertEqual(skill_ops.operate(chat.HOME, key), {"withdrawn": key})
        self.assertEqual(skill_ops.operate(chat.HOME)["versions"], {})


if __name__ == "__main__":
    with contextlib.redirect_stderr(sys.stdout):
        unittest.main()
