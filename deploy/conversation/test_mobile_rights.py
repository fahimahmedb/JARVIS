"""Private single-owner readback. Disposable profiles only; no physical/browser claim."""
import contextlib
import io
import json
from pathlib import Path
import secrets
import tempfile
import unittest
from unittest.mock import patch

import chat
from test_p0_missions import _build_fixture_repo, _build_second_repo, _req, _cookie_value


class MobileRights(unittest.TestCase):
    def setUp(self):
        stack = self.enterContext(contextlib.ExitStack())
        root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.home = root / "conversation"
        stack.enter_context(patch.object(chat, "HOME", self.home))
        chat.admin("init")
        self.repo = root / "repo"
        self.other = root / "other"
        _build_fixture_repo(self.repo)
        _build_second_repo(self.other)
        chat.admin("register-project", "jarvis", str(self.repo))
        dbs = stack.enter_context(chat.open_persistence(chat.profile_scope(home=self.home / "hermes"), eager=True))
        stack.enter_context(patch.object(chat, "STORE", dbs, create=True))
        self.model = stack.enter_context(patch.object(chat, "generate", return_value=("Constat [1]", {})))
        self.cid = secrets.token_hex(16)
        self.tid = secrets.token_hex(16)
        self.a, self.b = self.pair(), self.pair()

    def pair(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            chat.admin("pair")
        with chat.tx() as db:
            return chat.login(db, out.getvalue().strip())

    def send(self, q="/jalon M05", **fields):
        with chat.tx() as db:
            chat.submit(db, chat.authorize(db, self.a), dict(
                {"cid": self.cid, "tid": self.tid, "question": q, "docs": []}, **fields))

    def view(self, cid, token=None):
        with chat.tx() as db:
            return chat.display(db, chat.authorize(db, token or self.b), cid)

    def counters(self):
        with chat.tx() as db:
            return tuple(db.execute("SELECT COUNT(*),SUM(attempts),MAX(receipt) FROM turns WHERE cid=?",(self.cid,)).fetchone()), self.model.call_count

    def test_read_revocation_not_processing_stop(self):
        with self.assertRaises(chat.Reject):
            self.send()
        chat.admin("allow-project-read", "jarvis")
        self.send()
        chat.admin("withdraw-project-read", "jarvis")
        self.assertEqual(self.view("")["threads"], [])
        self.assertTrue(chat.process())
        self.assertEqual(self.counters()[1], 1)
        chat.admin("allow-project-read", "jarvis")
        actual = self.view(self.cid, self.a)
        self.assertEqual(actual["turns"][0]["receipt"]["request"], self.tid)
        before = self.counters()
        chat.admin("project-stop", "jarvis")
        self.assertEqual(actual, self.view(self.cid))
        self.assertEqual(before, self.counters())
        chat.admin("withdraw-project-read", "jarvis")
        self.assertEqual([], self.view("")["threads"])
        for cid in (self.cid, secrets.token_hex(16)):
            with self.assertRaisesRegex(chat.ThreadUnavailable, "^Conversation indisponible$"):
                self.view(cid)
        with self.assertRaises(chat.Reject):
            self.send("Question suivante",tid=secrets.token_hex(16),after=self.tid)
        self.assertEqual(before,self.counters())

    def test_registry_rebind_not_same_archived_project(self):
        chat.admin("allow-project-read", "jarvis")
        self.send()
        self.assertTrue(chat.process())
        chat.admin("register-project", "jarvis", str(self.other))
        self.assertEqual([], self.view("")["threads"])
        chat.admin("allow-project-read", "jarvis")
        self.assertEqual([], self.view("")["threads"])
        self.assertEqual(1, self.model.call_count)

    def test_no_implicit_migration_of_historical_scope(self):
        chat.admin("allow-project-read", "jarvis")
        self.send()
        with chat.tx() as db:
            db.execute("DELETE FROM turn_read_scopes WHERE tid=?", (self.tid,))
        self.assertEqual([], self.view("")["threads"])

    def test_policy_is_hard_deadline(self):
        with chat.tx() as db:
            fixed=chat.now()
            db.execute("UPDATE clients SET expiry=?", (fixed+20,))
            db.execute("UPDATE policy SET until=?", (fixed+50,))
            with patch.object(chat,"now",return_value=fixed+1):
                chat.authorize(db,self.b)
            self.assertEqual(fixed+50, db.execute("SELECT until FROM policy").fetchone()[0])
            self.assertEqual(fixed+50, db.execute("SELECT expiry FROM clients WHERE hash=?", (chat.sha(self.b),)).fetchone()[0])
            with patch.object(chat,"now",return_value=fixed+50):
                with self.assertRaises(chat.Reject):
                    chat.authorize(db,self.b)

    def test_trust_withdrawal_survives_regrant_on_same_subject(self):
        # Exercise the actual database independently of transport availability.
        chat.admin("trust-tailscale","first@example.invalid")
        principal = chat.sha("first@example.invalid")
        with chat.tx() as db:
            tok = chat._mint_session(db, chat.policy(db), "tailscale", principal)
            self.assertTrue(chat.authorize(db, tok, principal))
            with self.assertRaises(chat.Reject):
                chat.authorize(db, tok, "different")
        chat.admin("untrust-tailscale")
        chat.admin("trust-tailscale","first@example.invalid")
        with chat.tx() as db:
            with self.assertRaises(chat.Reject):
                chat.authorize(db, tok, principal)
            self.assertTrue(chat.authorize(db, self.a))

    def test_untrust_invalidates_current_sessions_but_not_pairing(self):
        import threading
        chat.admin("trust-tailscale","first@example.invalid")
        sock = self.home / "test.sock"
        srv = chat.Server(str(sock), chat.Handler)
        t = threading.Thread(target=srv.serve_forever,daemon=True);t.start()
        self.addCleanup(t.join,3);self.addCleanup(srv.server_close);self.addCleanup(srv.shutdown)
        h={"Host":"localhost","X-Forwarded-Host":chat.DOMAIN,"X-Forwarded-Proto":"https",
           "Origin":"https://"+chat.DOMAIN,"Tailscale-User-Login":"first@example.invalid"}
        with patch.object(chat,"trusted_tailscale_peer",return_value=True):
            status, _, cookies = _req(sock,"POST","/pair",h,{"tailscale":True})
            self.assertEqual(200,status)
            old={"Cookie":_cookie_value(cookies),**h}
            self.assertEqual(200,_req(sock,"GET","/chat",old)[0])
            chat.admin("untrust-tailscale")
            self.assertEqual(403,_req(sock,"GET","/chat",old)[0])
            self.assertEqual(403,_req(sock,"POST","/send",old,{"question":"never admitted"})[0])
            chat.admin("trust-tailscale","first@example.invalid")
            self.assertEqual(403,_req(sock,"GET","/chat",old)[0])
            self.assertEqual([], self.view("")["threads"])
            with chat.tx() as db:
                self.assertEqual(0,db.execute("SELECT COUNT(*) FROM turns").fetchone()[0])
