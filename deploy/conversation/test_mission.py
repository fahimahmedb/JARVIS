import unittest
from unittest.mock import patch
from pathlib import Path
import chat
from revision import REVISION


class MissionTests(unittest.TestCase):
    def test_scoped_sources(self):
        for i in range(1, 7):
            role = f"M{i:02}"
            docs = chat.docs_for(chat.mission_documents("/jalon " + role + " ", []))
            self.assertEqual(len(docs), 2)
            for doc in docs:
                self.assertTrue(doc["name"].endswith(REVISION))
                self.assertTrue(doc["text"].startswith(f"| {role} |"))

    def test_reject_substitution(self):
        for role, docs in [("M07", []), ("M03", [{"name": "other", "text": "ok"}])]:
            with self.assertRaises(chat.Reject):
                chat.mission_documents("/jalon " + role, docs)
        with patch.object(Path, "read_bytes", return_value=b"{}"):
            with self.assertRaises(chat.Reject):
                chat.mission_documents("/jalon M03", [])

    def test_no_prior_thread_as_evidence(self):
        with patch.object(
            chat,
            "history",
            return_value=[dict(message_uid="old", role="user", content="stale")],
        ):
            msgs = chat.build(
                dict(
                    cid="x",
                    tid="t",
                    question="/jalon M04",
                    docs=chat.canonical(
                        chat.docs_for(chat.mission_documents("/jalon M04", []))
                    ),
                )
            )
        self.assertEqual(len(msgs), 2)
        self.assertIn("M04", msgs[-1]["content"])
