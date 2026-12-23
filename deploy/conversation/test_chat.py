import os, tempfile, threading, unittest, contextlib, io, time, secrets
from pathlib import Path
import chat as c


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        c.HOME = Path(self.tmp.name)
        c.admin("init")
        self.store = c.open_persistence(c.profile_scope(home=c.HOME), eager=True)
        c.STORE = self.store.__enter__()
        self.addCleanup(self.store.__exit__, None, None, None)
        self.calls = []

        def mock(m):
            self.calls.append(m)
            return "Ligne\nB [1]", {}

        c.generate = mock
        self.data = dict(
            cid=secrets.token_hex(16),
            tid=secrets.token_hex(16),
            question="\nQuestion\n",
            docs=[dict(name="b", text="x"), dict(name="a", text="y")],
        )
        self.a, self.b = self.client(), self.client()

    def client(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            c.admin("pair")
        self.code = out.getvalue().strip()
        with c.tx() as db:
            return c.login(db, self.code)

    def send(self):
        with c.tx() as db:
            c.submit(db, c.authorize(db, self.a), self.data)

    def read(self, t):
        with c.tx() as db:
            return c.display(db, c.authorize(db, t), self.data["cid"])["turns"]

    def test_continuity(self):
        self.send()
        self.data["docs"].reverse()
        self.send()
        c.process()
        c.process()
        r = self.read(self.a)
        self.assertEqual(r, self.read(self.b))
        self.assertEqual(r[0]["answer"], "Ligne\nB [1]")
        self.assertEqual(r[0]["receipt"]["citations"][0]["name"], "a")
        self.assertEqual(len(self.calls), 1)
        self.data["docs"][0]["text"] = "z"
        with self.assertRaises(c.Reject):
            self.send()
        self.data.update(
            after=self.data["tid"], tid=secrets.token_hex(16), question="suite"
        )
        self.send()
        c.process()
        self.assertEqual(len(self.read(self.b)), 2)
        self.assertEqual(self.calls[-1][-2]["content"], "Ligne\nB [1]")

    def test_unavailable_model_keeps_request_queued(self):
        from unittest.mock import patch

        self.send()
        with patch.object(c, "ready", return_value=False):
            self.assertFalse(c.process(check_model=True))
        self.assertEqual(self.read(self.a)[0]["status"], "queued")
        self.assertEqual(self.calls, [])
        self.assertTrue(c.process())
        self.assertEqual(len(self.calls), 1)

    def test_tailscale(self):
        from email.message import Message

        h = Message()
        h["Host"] = "localhost"
        with self.assertRaises(c.Reject):
            c.host_for(h)
        h["X-Forwarded-Proto"] = "https"
        h["X-Forwarded-Host"] = "other.invalid"
        with self.assertRaises(c.Reject):
            c.host_for(h)
        h.replace_header("X-Forwarded-Host", c.DOMAIN)
        self.assertEqual(c.host_for(h), c.DOMAIN)
        h["X-Forwarded-Host"] = "other.invalid"
        with self.assertRaises(c.Reject):
            c.host_for(h)

    def test_renew(self):
        self.send()
        c.process()
        previous = self.read(self.a)
        with c.tx() as db:
            db.execute("UPDATE policy SET until=0")
        with self.assertRaises(c.Reject):
            self.read(self.b)
        c.admin("renew")
        with self.assertRaises(c.Reject):
            self.read(self.a)
        self.assertEqual(self.read(self.client()), previous)
        c.admin("revoke")
        with self.assertRaises(c.Reject):
            c.admin("renew")

    def test_interrupt(self):
        self.send()
        with c.tx() as db:
            db.execute("UPDATE turns SET status='running',attempts=1")
        c.recover()
        self.send()
        c.process()
        self.assertEqual(self.calls, [])
        self.assertEqual(self.read(self.a)[0]["status"], "unknown")

    def test_grants(self):
        self.send()
        with self.assertRaises(c.Reject):
            with c.tx() as db:
                c.login(db, self.code)
        with self.assertRaises(c.Reject):
            self.read("unavailable")
        c.admin("revoke")
        with self.assertRaises(c.Reject):
            self.read(self.b)
        c.admin("resume")
        with self.assertRaises(c.Reject):
            self.read(self.client())

    def test_stop(self):
        self.send()

        def stop(m):
            c.admin("revoke")
            return "no", {}

        c.generate = stop
        c.process()
        with c.tx() as db:
            self.assertEqual(
                db.execute("SELECT status,receipt FROM turns").fetchone()[:],
                ("stopped", None),
            )

    def test_no_invented_reference(self):
        self.data["docs"] = []
        self.send()
        c.process()
        self.assertEqual(self.read(self.a)[0]["status"], "unknown")

    def learned(self, q):
        self.data.update(
            cid=secrets.token_hex(16), tid=secrets.token_hex(16), question=q, docs=[]
        )
        self.send()
        self.send()
        self.assertTrue(c.process())
        self.assertFalse(c.process())
        turn = self.read(self.b)[0]
        self.assertEqual(turn["receipt"]["model_calls"], 0)
        self.assertEqual(self.calls, [])
        return turn["answer"]

    def test_learn(self):
        q = "/apprendre cout 0,0,5 1,0,7 0,1,8 1,1,10 | 3,2,17 4,1,16"
        self.assertIn("activée", self.learned(q))
        c.recover()
        self.assertIn("= 23", self.learned("/calcul cout 6 2"))
        self.assertIn("déjà actif", self.learned(q))
        self.assertIn("retirée", self.learned("/retirer cout"))
        self.assertIn("absente", self.learned("/calcul cout 6 2"))

    def test_heldout(self):
        for examples in [
            "0,0,0 1,0,0 0,1,0 1,1,1 | 3,4,12 2,3,7",
            "1,0,1 2,0,2 3,0,3 4,0,4 | 5,0,5 6,0,6",
            "0,0,0 1,0,0 0,1,0 1,1,1 | 1,1,1 2,3,6",
        ]:
            self.assertIn(
                "Aucun changement", self.learned("/apprendre aire " + examples)
            )
        self.assertIn(
            "activée",
            self.learned("/apprendre aire 0,0,0 1,0,0 0,1,0 1,1,1 | 3,4,12 2,3,6"),
        )
        self.assertIn("= 72", self.learned("/calcul aire 9 8"))
        c.admin("revoke")
        c.admin("resume")
        self.a, self.b = self.client(), self.client()
        self.assertIn("absente", self.learned("/calcul aire 9 8"))

    def test_operator_patch(self):
        import evolve_calculation

        with self.assertRaises(ValueError):
            evolve_calculation.candidate("print(args)")
        self.learned("/apprendre aire 0,0,0 1,0,0 0,1,0 1,1,1 | 3,4,12 2,3,6")
        self.assertIn("= 72", self.learned("/calcul aire 9 8"))
        for bad in ("9,8,7", "9,,8", "9,8 7", "9,", "3.5,2"):
            self.assertNotIn("= ", self.learned("/calcul aire " + bad))
        self.assertIn("= -72", self.learned("/calcul aire -9,8"))


if __name__ == "__main__":
    unittest.main()
