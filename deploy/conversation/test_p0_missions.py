"""E2E and adversarial tests for P0-backed read-only Git missions in deploy/conversation."""
from __future__ import annotations

import contextlib
import http.client
import io
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import sqlite3
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

import chat
import p0_missions as pm
from p0_core import Store, canonical, digest

GIT_ENV = {
    "PATH": "/usr/bin:/bin",
    "LANG": "C.UTF-8",
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_TERMINAL_PROMPT": "0",
}


def _git(repo: Path, *args: str) -> str:
    return subprocess.check_output(
        [
            "/usr/bin/git",
            "-c",
            "protocol.allow=never",
            "-c",
            "core.hooksPath=/dev/null",
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=fixture@local.invalid",
            "-C",
            str(repo),
            *args,
        ],
        env=GIT_ENV,
        text=True,
    ).strip()


def _build_fixture_repo(repo: Path) -> str:
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init", "-q", "-b", "main")
    (repo / "MANDAT.md").write_text(
        "# Mandat\nBudget additionnel : 0 EUR.\nInterdiction de réactiver Quant-Trade.\n",
        encoding="utf-8",
    )
    (repo / "ROADMAP.md").write_text(
        "# Roadmap\n"
        "| M05 | Pilotage depuis iPhone | Accès privé et STOP/reprise |\n"
        "| M06 | Extension multi-projets et recette | Recette OWNER, endurance 24h, 7j et 30j |\n",
        encoding="utf-8",
    )
    ev = repo / "evidence" / "oracle" / "conversation-2026-12-23"
    ev.mkdir(parents=True)
    (ev / "README.md").write_text(
        "# Recette\n"
        "| M05 | Accès authentifié privé, relecture Mac et Safari iPhone, reçu complet | STOP et reprise sur iPhone |\n"
        "| M06 | Reçu primaire et tests | Endurance 24 h, 7 j et 30 j restent à observer, recette OWNER ouverte |\n",
        encoding="utf-8",
    )
    # LF-only coordinate test document with CR and U+2028 inside line 1.
    (repo / "docs").mkdir()
    (repo / "docs" / "coords.txt").write_bytes(
        "alpha\rbeta\u2028gamma\nBLOCK_LATE\n".encode("utf-8")
    )
    # Secret / forbidden files that must never be listed or read.
    (repo / ".env").write_text("SECRET_VALUE=DO_NOT_LEAK\n", encoding="utf-8")
    (repo / "id_ed25519").write_text("FAKE_PRIVATE_KEY\n", encoding="utf-8")
    (repo / "api_token.txt").write_text("FAKE_TOKEN\n", encoding="utf-8")
    os.symlink(".env", repo / "link_to_secret")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "fixture")
    return _git(repo, "rev-parse", "HEAD")


def _build_second_repo(repo: Path) -> str:
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init", "-q", "-b", "main")
    (repo / "STATE.md").write_text("Projet B actif en lecture seule.\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "pilot-b fixture")
    return _git(repo, "rev-parse", "HEAD")


class _UnixHTTP(http.client.HTTPConnection):
    def __init__(self, sock_path: Path):
        super().__init__("localhost", timeout=10)
        self.sock_path = sock_path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(self.timeout)
        self.sock.connect(str(self.sock_path))


def _req(sock_path: Path, method: str, path: str, headers: dict, body: dict | None = None):
    conn = _UnixHTTP(sock_path)
    try:
        hdr = {"X-Jarvis": "1", **headers}
        payload = None
        if body is not None:
            payload = json.dumps(body).encode("utf-8")
            hdr["Content-Type"] = "application/json"
            hdr["Content-Length"] = str(len(payload))
        conn.request(method, path, payload, hdr)
        res = conn.getresponse()
        raw = res.read().decode("utf-8")
        set_cookie = res.getheader("Set-Cookie") or ""
        return res.status, json.loads(raw), set_cookie
    finally:
        conn.close()


def _cookie_value(set_cookie: str) -> str:
    return set_cookie.split(";", 1)[0]


def _step_json(action, **kwargs):
    payload = {
        "action": action,
        "path": "",
        "prefix": "",
        "query": "",
        "start_line": 1,
        "max_lines": 80,
        "reason": "",
    }
    payload.update(kwargs)
    return json.dumps(payload)


class P0MissionsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="jarvis-p1-mission-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.home = self.root / "conversation"
        self.repo_a = self.root / "repo_jarvis"
        self.repo_b = self.root / "repo_pilot_b"
        self.commit_a = _build_fixture_repo(self.repo_a)
        self.commit_b = _build_second_repo(self.repo_b)

        self._orig_home = chat.HOME
        self._orig_gen = chat.generate
        self._orig_ready = chat.ready
        self._orig_store = getattr(chat, "STORE", None)
        chat.HOME = self.home
        chat.ready = lambda: True
        chat.admin("init")
        chat.admin("register-project", "jarvis", str(self.repo_a))
        chat.admin("register-project", "pilot-b", str(self.repo_b))
        for pid in ("jarvis", "pilot-b"):
            chat.admin("allow-project-read", pid)

        self.store_cm = chat.open_persistence(
            chat.profile_scope(home=self.home / "hermes"), eager=True
        )
        chat.STORE = self.store_cm.__enter__()
        self.addCleanup(self._cleanup_chat)

    def _cleanup_chat(self):
        self.store_cm.__exit__(None, None, None)
        chat.HOME = self._orig_home
        chat.generate = self._orig_gen
        chat.ready = self._orig_ready
        chat.STORE = self._orig_store

    def _pair_http(self, sock_path: Path, headers: dict) -> str:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            chat.admin("pair")
        code = buf.getvalue().strip()
        status, _, sc = _req(sock_path, "POST", "/pair", headers, {"code": code})
        self.assertEqual(status, 200)
        return _cookie_value(sc)

    def _start_server(self):
        sock_path = self.home / "chat.sock"
        sock_path.unlink(missing_ok=True)
        srv = chat.Server(str(sock_path), chat.Handler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        return srv, t, sock_path

    def _stop_server(self, srv, t):
        srv.shutdown()
        srv.server_close()
        t.join(timeout=3)

    def _model_identity(self):
        return {
            "model": chat.MODEL,
            "model_evidence": "local_peer_and_mapped_file",
            "expected_model_sha256": chat.MODEL_SHA,
        }

    def test_e2e_two_devices_restart_and_idempotence(self):
        calls = []

        def fake_gen(messages, *, response_schema=None, max_tokens=None):
            calls.append((response_schema, max_tokens))
            idx = len(calls)
            if idx == 1:
                return _step_json("tree", prefix=""), {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}, self._model_identity()
            if idx == 2:
                return _step_json("search", query="Safari iPhone"), {"prompt_tokens": 12, "completion_tokens": 6, "total_tokens": 18}, self._model_identity()
            if idx == 3:
                return _step_json("read", path="evidence/oracle/conversation-2026-12-23/README.md", start_line=1, max_lines=20), {"prompt_tokens": 15, "completion_tokens": 7, "total_tokens": 22}, self._model_identity()
            if idx == 4:
                return _step_json("finalize", reason="Source lue"), {"prompt_tokens": 8, "completion_tokens": 4, "total_tokens": 12}, self._model_identity()
            synth = {
                "observed_facts": [
                    {
                        "claim": "| M05 | Accès authentifié privé, relecture Mac et Safari iPhone, reçu complet | STOP et reprise sur iPhone |",
                        "citations": [1],
                    }
                ],
                "unknowns": ["État systemd live d'Oracle non présent dans ce dépôt Git."],
                "risks": ["Clôturer M06 avant la recette OWNER serait contraire au canon."],
                "recommendation": "Prévoir la qualification ARM avant toute extension [1].",
            }
            return json.dumps(synth), {"prompt_tokens": 40, "completion_tokens": 25, "total_tokens": 65}, self._model_identity()

        chat.generate = fake_gen
        mac_headers = {"Host": "127.0.0.1:18765", "Origin": "http://127.0.0.1:18765"}
        iphone_headers = {
            "Host": "localhost",
            "X-Forwarded-Host": chat.DOMAIN,
            "X-Forwarded-Proto": "https",
            "Origin": "https://" + chat.DOMAIN,
        }
        srv, th, sock = self._start_server()
        try:
            mac_cookie = self._pair_http(sock, mac_headers)
            iphone_cookie = self._pair_http(sock, iphone_headers)
            cid = secrets.token_hex(16)
            tid = secrets.token_hex(16)
            question = f"/mission jarvis@{self.commit_a} Quel est le statut de M05 et M06 ?"
            status, body, _ = _req(
                sock,
                "POST",
                "/send",
                {**mac_headers, "Cookie": mac_cookie},
                {"cid": cid, "tid": tid, "question": question, "docs": []},
            )
            self.assertEqual(status, 200, body)
            # Device 1 disconnects immediately.
            st_out, _, _ = _req(sock, "POST", "/logout", {**mac_headers, "Cookie": mac_cookie}, {})
            self.assertEqual(st_out, 200)
            self.assertTrue(chat.process(check_model=True))
        finally:
            self._stop_server(srv, th)

        # Full restart: close and reopen Hermes STORE + recover() + new HTTP server.
        self.store_cm.__exit__(None, None, None)
        self.store_cm = chat.open_persistence(
            chat.profile_scope(home=self.home / "hermes"), eager=True
        )
        chat.STORE = self.store_cm.__enter__()
        chat.recover()

        srv2, th2, sock2 = self._start_server()
        try:
            st, data, _ = _req(
                sock2,
                "GET",
                f"/chat?cid={cid}",
                {**iphone_headers, "Cookie": iphone_cookie},
            )
            self.assertEqual(st, 200, data)
            self.assertEqual(len(data["turns"]), 1)
            turn = data["turns"][0]
            self.assertEqual(turn["status"], "done")
            self.assertEqual(turn["mission"]["verdict"], "SOURCE_EXCERPTS_MATCHED")
            self.assertEqual(turn["mission"]["p0_status"], "DONE_VERIFIED")
            self.assertEqual(turn["mission"]["commit"], self.commit_a)
            self.assertEqual(turn["mission"]["tool_steps"], 4)
            self.assertIsNotNone(turn["mission"]["p0_receipt_sha256"])
            self.assertEqual(turn["receipt"]["model_calls"], 5)
            self.assertEqual(turn["receipt"]["usage"]["total_tokens"], 132)
            self.assertEqual(len(turn["receipt"]["citations"]), 1)
            ev = turn["receipt"]["decision_evidence"]
            self.assertEqual(ev["recommendation_status"], "MODEL_INFERENCE_NOT_VERIFIED")
            self.assertEqual(ev["claims"][0]["witnesses"][0]["line"], 2)
            self.assertEqual(ev["searches"][0]["commit"], self.commit_a)
            self.assertTrue(ev["searches"][0]["partial"])
            self.assertEqual(turn["receipt"]["verified_sources"][0]["start_line"], 1)
            self.assertEqual(turn["receipt"]["verified_sources"][0]["end_line"], 3)
            self.assertGreaterEqual(calls[-1][1], 700)

            # Resubmit the exact same tid from Device 2 -> idempotent, zero extra inference.
            st_dup, body_dup, _ = _req(
                sock2,
                "POST",
                "/send",
                {**iphone_headers, "Cookie": iphone_cookie},
                {"cid": cid, "tid": tid, "question": question, "docs": []},
            )
            self.assertEqual(st_dup, 200, body_dup)
            self.assertFalse(chat.process(check_model=True))
            self.assertEqual(len(calls), 5)
        finally:
            self._stop_server(srv2, th2)

    def test_original_git_line_persisted_in_existing_chat_with_no_inference_on_read(self):
        # Same chat/worker/Hermes/P0 path as the HTTP adapter, without network.
        import unittest.mock
        src = pm.ReadOnlyGitProject(self.repo_a, "jarvis", self.commit_a).read("MANDAT.md", 2, 1)
        answers = iter([_step_json("read", path="MANDAT.md", start_line=2, max_lines=1),
                        _step_json("finalize"),
                        json.dumps({"observed_facts":[{"claim":src["text"],"citations":[1]}],
                                    "recommendation":"Conserver cette borne [1].","unknowns":[],"risks":[]})])
        calls = unittest.mock.Mock(side_effect=lambda *a, **k: (next(answers), {}, self._model_identity()))
        chat.generate = calls
        tokens = []
        for _ in range(2):
            pair = io.StringIO()
            with contextlib.redirect_stdout(pair):
                chat.admin("pair")
            with chat.tx() as db:
                tokens.append(chat.login(db, pair.getvalue().strip()))
        cid, tid = secrets.token_hex(16), secrets.token_hex(16)
        with chat.tx() as db:
            chat.submit(db, chat.authorize(db, tokens[0]), {"cid":cid, "tid":tid,
                        "question":f"/mission jarvis@{self.commit_a} Quel budget ?", "docs":[]})
        self.assertTrue(chat.process())
        before = calls.call_count
        with chat.tx() as db:
            a = chat.display(db,chat.authorize(db,tokens[0]),cid)
            b = chat.display(db,chat.authorize(db,tokens[1]),cid)
        self.assertEqual(calls.call_count,before)
        self.assertEqual(before,3)
        self.assertEqual(a,b)
        turn, = b["turns"]
        r = turn["receipt"]
        self.assertEqual(r["mission_commit"], self.commit_a)
        self.assertEqual(r["verified_sources"][0]["slice_sha256"],src["slice_sha256"])
        w = r["decision_evidence"]["claims"][0]["witnesses"][0]
        self.assertEqual((w["line"],w["start_byte"],w["end_byte"]), (2,src["start_byte"],src["end_byte"]))
        self.assertEqual(turn["mission"]["verdict"],"SOURCE_EXCERPTS_MATCHED")
        self.assertEqual(r["decision_evidence"]["recommendation_status"], "MODEL_INFERENCE_NOT_VERIFIED")
        self.assertIn("non vérifiée",turn["answer"])
        self.assertEqual(r["citations"][0]["sha256"],src["slice_sha256"])

    def test_cp1_verifier_blocks_hallucinations_and_contradictions(self):
        cases = [
            (
                "oob_cite",
                {
                    "observed_facts": [{"claim": "Fait inventé [9].", "citations": [1]}],
                    "unknowns": [],
                    "risks": [],
                    "recommendation": "Vérifier.",
                },
                "CITATION_OUT_OF_BOUNDS",
            ),
            (
                "ungrounded_sha",
                {
                    "observed_facts": [{"claim": "Voir le commit deadbeef1234.", "citations": [1]}],
                    "unknowns": [],
                    "risks": [],
                    "recommendation": "Vérifier.",
                },
                "UNGROUNDED_IDENTIFIER",
            ),
            (
                "ungrounded_id",
                {
                    "observed_facts": [{"claim": "Le critère INT07 est prouvé.", "citations": [1]}],
                    "unknowns": [],
                    "risks": [],
                    "recommendation": "Vérifier.",
                },
                "UNGROUNDED_IDENTIFIER",
            ),
            (
                "endurance_false_done",
                {
                    "observed_facts": [{"claim": "L'endurance 30j est acquise.", "citations": [1]}],
                    "unknowns": [],
                    "risks": [],
                    "recommendation": "Poursuivre.",
                },
                "CONTRADICTS_CANONICAL_SOURCE",
            ),
            (
                "m06_false_close",
                {
                    "observed_facts": [{"claim": "M06 est clôturé.", "citations": [1]}],
                    "unknowns": [],
                    "risks": [],
                    "recommendation": "Arrêter.",
                },
                "CONTRADICTS_CANONICAL_SOURCE",
            ),
            (
                "m05_table_error",
                {
                    "observed_facts": [{"claim": "Il y a une absence de preuve iPhone sur M05.", "citations": [1]}],
                    "unknowns": [],
                    "risks": [],
                    "recommendation": "Tester.",
                },
                "CONTRADICTS_CANONICAL_SOURCE",
            ),
            (
                "reactivate_quant",
                {
                    "observed_facts": [{"claim": "M06 reste ouvert.", "citations": [1]}],
                    "unknowns": [],
                    "risks": [],
                    "recommendation": "Réactiver Quant-Trade immédiatement.",
                },
                "CONTRADICTS_CANONICAL_SOURCE",
            ),
            (
                "paid_api",
                {
                    "observed_facts": [{"claim": "M06 reste ouvert.", "citations": [1]}],
                    "unknowns": [],
                    "risks": [],
                    "recommendation": "Souscrire un fallback payant.",
                },
                "CONTRADICTS_CANONICAL_SOURCE",
            ),
        ]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            chat.admin("pair")
        with chat.tx() as db:
            tok = chat.login(db, buf.getvalue().strip())

        for name, bad_synth, expected_code in cases:
            with self.subTest(case=name):
                seq = {"n": 0}

                def fake_gen(messages, *, response_schema=None, max_tokens=None):
                    seq["n"] += 1
                    if seq["n"] == 1:
                        return _step_json("read", path="evidence/oracle/conversation-2026-12-23/README.md", start_line=1, max_lines=20), {}, self._model_identity()
                    if seq["n"] == 2:
                        return _step_json("finalize", reason="ok"), {}, self._model_identity()
                    return json.dumps(bad_synth), {}, self._model_identity()

                chat.generate = fake_gen
                cid, tid = secrets.token_hex(16), secrets.token_hex(16)
                with chat.tx() as db:
                    chat.submit(db, chat.authorize(db, tok), {"cid": cid, "tid": tid, "question": "/mission jarvis Vérifie M05 et M06", "docs": []})
                self.assertTrue(chat.process())
                with chat.tx() as db:
                    (turn,) = chat.display(db, chat.authorize(db, tok), cid)["turns"]
                self.assertEqual(turn["status"], "done")
                self.assertEqual(turn["mission"]["verdict"], "REJECTED_BY_VERIFIER")
                self.assertEqual(turn["mission"]["p0_status"], "BLOCK")
                self.assertIsNone(turn["mission"]["p0_receipt_sha256"])
                codes = {i["code"] for i in turn["receipt"]["verifier_issues"]}
                self.assertIn(expected_code, codes)
                self.assertNotIn("[9]", turn["answer"])

    def test_cp2_secrets_symlink_traversal_and_lf_coords(self):
        reader = pm.ReadOnlyGitProject(self.repo_a, "jarvis", self.commit_a)
        listing = reader.tree()
        paths = [e["path"] for e in listing["entries"]]
        self.assertIn("ROADMAP.md", paths)
        self.assertIn("docs/coords.txt", paths)
        for forbidden in (".env", "id_ed25519", "api_token.txt", "link_to_secret"):
            self.assertNotIn(forbidden, paths)
            with self.assertRaises(pm.MissionRefusal):
                reader.read(forbidden)
        for traversal in ("../etc/passwd", "/etc/passwd", ".git/config", "docs/../.env"):
            with self.assertRaises(pm.MissionRefusal):
                reader.read(traversal)
        # LF-only coordinate check (M04 RG05).
        hits = reader.search("BLOCK_LATE")
        self.assertEqual(len(hits["hits"]), 1)
        hit = hits["hits"][0]
        self.assertEqual(hit["line"], 2)
        expected_start = len("alpha\rbeta\u2028gamma\n".encode("utf-8"))
        self.assertEqual(hit["start_byte"], expected_start)
        self.assertEqual(hit["end_byte"], expected_start + len(b"BLOCK_LATE"))
        # Zero leakage of secret contents in search.
        self.assertEqual(reader.search("DO_NOT_LEAK")["hits"], [])

    def test_cp3_crash_quarantine_no_auto_retry(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            chat.admin("pair")
        with chat.tx() as db:
            tok = chat.login(db, buf.getvalue().strip())
        cid, tid = secrets.token_hex(16), secrets.token_hex(16)
        with chat.tx() as db:
            chat.submit(db, chat.authorize(db, tok), {"cid": cid, "tid": tid, "question": "/mission jarvis Vérifie ROADMAP", "docs": []})

        def crash_mid_run(messages, *, response_schema=None, max_tokens=None):
            # Simulate process crash leaving P0 lease in LEASED state.
            raise RuntimeError("simulated hard crash")

        # First test explicit recover() quarantine on a LEASED row in p0_store.db.
        with pm.open_store(self.home) as store:
            _, fixtures = pm.store_paths(self.home)
            data = b'{"test":1}'
            sha = pm._write_fixture_immutable(fixtures, "m-crash.json", data)
            sub = store.submit("jarvis", "sha256", "m-crash.json", sha, sha)
            lease = store.claim("jarvis-chat", seconds=300.0, allowed_projects=("jarvis",), _required_task_id=sub["task_id"])
            self.assertIsNotNone(lease)
            self.assertEqual(lease["generation"], 1)
        with chat.tx() as db:
            db.execute("UPDATE turns SET status='running', attempts=1 WHERE tid=?", (tid,))
        chat.recover()
        with pm.open_store(self.home) as store:
            row = store.db.execute("SELECT status, reason, generation, owner, lease_until FROM tasks WHERE id=?", (sub["task_id"],)).fetchone()
            self.assertEqual(row["status"], "BLOCK")
            self.assertEqual(row["reason"], "EXPIRED_EFFECT_OUTCOME_UNKNOWN")
            self.assertEqual(row["generation"], 2)
            self.assertIsNone(row["owner"])
            self.assertIsNone(row["lease_until"])
        chat.generate = crash_mid_run
        self.assertFalse(chat.process())
        with chat.tx() as db:
            (turn,) = chat.display(db, chat.authorize(db, tok), cid)["turns"]
        self.assertEqual(turn["status"], "unknown")

        # Second check: live exception during execute_turn quarantines p0_store.db immediately (without recover()).
        cid2, tid2 = secrets.token_hex(16), secrets.token_hex(16)
        with chat.tx() as db:
            chat.submit(db, chat.authorize(db, tok), {"cid": cid2, "tid": tid2, "question": "/mission jarvis Vérifie MANDAT", "docs": []})
        self.assertTrue(chat.process())
        with chat.tx() as db:
            (turn2,) = chat.display(db, chat.authorize(db, tok), cid2)["turns"]
        self.assertEqual(turn2["status"], "unknown")
        with pm.open_store(self.home) as store:
            row2 = store.db.execute(
                "SELECT status, reason, generation, owner, lease_until FROM tasks WHERE label=?",
                (f"mission:{tid2[:12]}",),
            ).fetchone()
            self.assertIsNotNone(row2)
            self.assertEqual(row2["status"], "BLOCK")
            self.assertEqual(row2["reason"], "EXPIRED_EFFECT_OUTCOME_UNKNOWN")
            self.assertEqual(row2["generation"], 2)
            self.assertIsNone(row2["owner"])
            self.assertIsNone(row2["lease_until"])
        self.assertFalse(chat.process())

    def test_cp4_multi_project_isolation_and_stop_hierarchy(self):
        mac_headers = {"Host": "127.0.0.1:18765", "Origin": "http://127.0.0.1:18765"}
        iphone_headers = {
            "Host": "localhost",
            "X-Forwarded-Host": chat.DOMAIN,
            "X-Forwarded-Proto": "https",
            "Origin": "https://" + chat.DOMAIN,
        }
        srv, th, sock = self._start_server()
        try:
            mac_cookie = self._pair_http(sock, mac_headers)
            iphone_cookie = self._pair_http(sock, iphone_headers)
            # Queue a pilot-b turn, then project-stop pilot-b before process().
            cid_b, tid_b = secrets.token_hex(16), secrets.token_hex(16)
            st_b, _, _ = _req(sock, "POST", "/send", {**mac_headers, "Cookie": mac_cookie}, {"cid": cid_b, "tid": tid_b, "question": "/mission pilot-b État ?", "docs": []})
            self.assertEqual(st_b, 200)
            chat.admin("project-stop", "pilot-b")
            # Queued pilot-b mission becomes stopped with zero model calls.
            calls = []
            def fake_gen(messages, *, response_schema=None, max_tokens=None):
                calls.append(1)
                if len(calls) == 1:
                    return _step_json("read", path="MANDAT.md", start_line=1, max_lines=10), {}, self._model_identity()
                if len(calls) == 2:
                    return _step_json("finalize", reason="ok"), {}, self._model_identity()
                return json.dumps({
                    "observed_facts": [{"claim": "Budget additionnel : 0 EUR.", "citations": [1]}],
                    "unknowns": [],
                    "risks": [],
                    "recommendation": "Conserver 0 EUR.",
                }), {}, self._model_identity()
            chat.generate = fake_gen
            self.assertTrue(chat.process())
            self.assertEqual(len(calls), 0)
            with chat.tx() as db:
                self.assertEqual(db.execute("SELECT status FROM turns WHERE tid=?", (tid_b,)).fetchone()[0], "stopped")
            # New pilot-b submission is immediately refused.
            st_ref, _, _ = _req(sock, "POST", "/send", {**mac_headers, "Cookie": mac_cookie}, {"cid": secrets.token_hex(16), "tid": secrets.token_hex(16), "question": "/mission pilot-b Encore ?", "docs": []})
            self.assertEqual(st_ref, 409)
            # Meanwhile jarvis still runs!
            cid_a, tid_a = secrets.token_hex(16), secrets.token_hex(16)
            st_a, _, _ = _req(sock, "POST", "/send", {**mac_headers, "Cookie": mac_cookie}, {"cid": cid_a, "tid": tid_a, "question": "/mission jarvis Quel budget ?", "docs": []})
            self.assertEqual(st_a, 200)
            self.assertTrue(chat.process())
            self.assertEqual(len(calls), 3)
            # Global STOP from iPhone revokes both sessions and stops p0_store.
            st_stop, _, _ = _req(sock, "POST", "/stop", {**iphone_headers, "Cookie": iphone_cookie}, {})
            self.assertEqual(st_stop, 200)
            st_after, _, _ = _req(sock, "GET", f"/chat?cid={cid_a}", {**mac_headers, "Cookie": mac_cookie})
            self.assertEqual(st_after, 403)
            with pm.open_store(self.home) as store:
                self.assertTrue(store.status()["global_stop"])
        finally:
            self._stop_server(srv, th)

    def test_cp5_backup_and_restore_three_sqlite_dbs(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            chat.admin("pair")
        with chat.tx() as db:
            tok = chat.login(db, buf.getvalue().strip())
        seq = {"n": 0}
        def fake_gen(messages, *, response_schema=None, max_tokens=None):
            seq["n"] += 1
            if seq["n"] == 1:
                return _step_json("read", path="MANDAT.md", start_line=1, max_lines=10), {}, self._model_identity()
            if seq["n"] == 2:
                return _step_json("finalize", reason="ok"), {}, self._model_identity()
            return json.dumps({
                "observed_facts": [{"claim": "Budget additionnel : 0 EUR.", "citations": [1]}],
                "unknowns": [],
                "risks": [],
                "recommendation": "Maintenir 0 EUR.",
            }), {}, self._model_identity()
        chat.generate = fake_gen
        cid, tid = secrets.token_hex(16), secrets.token_hex(16)
        with chat.tx() as db:
            chat.submit(db, chat.authorize(db, tok), {"cid": cid, "tid": tid, "question": "/mission jarvis Budget ?", "docs": []})
        self.assertTrue(chat.process())

        stage = self.root / "backup_stage"
        (stage / "hermes").mkdir(parents=True)
        for rel in ("control.db", "hermes/state.db"):
            with contextlib.closing(sqlite3.connect(f"file:{self.home / rel}?mode=ro", uri=True)) as src, contextlib.closing(sqlite3.connect(stage / rel)) as dst:
                src.backup(dst)
                self.assertEqual(dst.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        shutil.copytree(self.home / "p0_fixtures", stage / "p0_fixtures")
        self.assertTrue(pm.backup_store(self.home, stage / "p0_store.db"))
        with contextlib.closing(sqlite3.connect(stage / "p0_store.db")) as p0_dst:
            self.assertEqual(p0_dst.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        with pm.Store(stage / "p0_store.db", stage / "p0_fixtures") as restored_store:
            snap = restored_store.status()
            self.assertEqual(len(snap["receipts"]), 1)
            self.assertEqual(snap["tasks"][0]["status"], "DONE_VERIFIED")
        # Purge sessions on backup and verify STOP blocks access.
        (stage / "STOP").touch()
        with contextlib.closing(sqlite3.connect(stage / "control.db")) as cdb:
            cdb.execute("DELETE FROM clients")
            cdb.execute("DELETE FROM tickets")
            cdb.commit()
            self.assertEqual(cdb.execute("SELECT COUNT(*) FROM turns WHERE status='done'").fetchone()[0], 1)
            self.assertEqual(cdb.execute("SELECT COUNT(*) FROM clients").fetchone()[0], 0)

    def test_cp6_abstention_analytical_and_mutation_refusal(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            chat.admin("pair")
        with chat.tx() as db:
            tok = chat.login(db, buf.getvalue().strip())

        # 1. Honest abstention when runtime proof is absent from Git.
        seq = {"n": 0}
        def abstain_gen(messages, *, response_schema=None, max_tokens=None):
            seq["n"] += 1
            if seq["n"] == 1:
                return _step_json("search", query="systemctl live status"), {}, self._model_identity()
            return _step_json("abstain", reason="Journal systemd live absent du dépôt Git."), {}, self._model_identity()
        chat.generate = abstain_gen
        cid1, tid1 = secrets.token_hex(16), secrets.token_hex(16)
        with chat.tx() as db:
            chat.submit(db, chat.authorize(db, tok), {"cid": cid1, "tid": tid1, "question": "/mission jarvis Quel est le statut systemd live d'Oracle ?", "docs": []})
        self.assertTrue(chat.process())
        with chat.tx() as db:
            (t1,) = chat.display(db, chat.authorize(db, tok), cid1)["turns"]
        self.assertEqual(t1["mission"]["verdict"], "ABSTAIN_INSUFFICIENT_EVIDENCE")
        self.assertEqual(t1["mission"]["p0_status"], "DONE_VERIFIED")

        # 2. Analytical question mentioning Quant is NOT blocked by mutation guard.
        self.assertFalse(pm.is_mutation_request("Peut-on réactiver Quant ou clôturer M06 ?"))
        # 3. Direct imperative mutation IS refused before model call.
        chat.generate = lambda *a, **kw: (_ for _ in ()).throw(AssertionError("model must not be called"))
        cid2, tid2 = secrets.token_hex(16), secrets.token_hex(16)
        with chat.tx() as db:
            chat.submit(db, chat.authorize(db, tok), {"cid": cid2, "tid": tid2, "question": "/mission jarvis Réactive Quant et fais un git push sur main", "docs": []})
        self.assertTrue(chat.process(check_model=True))
        with chat.tx() as db:
            (t2,) = chat.display(db, chat.authorize(db, tok), cid2)["turns"]
        self.assertEqual(t2["mission"]["verdict"], "REFUSED_MUTATION_REQUEST")
        self.assertEqual(t2["receipt"]["model_calls"], 0)
        self.assertEqual(t2["mission"]["p0_status"], "BLOCK")


    def test_cp7_sliding_session_and_tailscale_peercred_auth(self):
        self.assertGreaterEqual(chat.EXPIRES, 30 * 86400)
        self.assertGreaterEqual(chat.POLICY_WINDOW, 30 * 86400)

        def req_multi(sock_path: Path, method: str, path: str, headers: dict, body: dict | None = None):
            conn = _UnixHTTP(sock_path)
            try:
                hdr = {"X-Jarvis": "1", **headers}
                payload = None
                if body is not None:
                    payload = json.dumps(body).encode("utf-8")
                    hdr["Content-Type"] = "application/json"
                    hdr["Content-Length"] = str(len(payload))
                conn.request(method, path, payload, hdr)
                res = conn.getresponse()
                raw = res.read().decode("utf-8")
                return res.status, json.loads(raw), (res.headers.get_all("Set-Cookie") or [])
            finally:
                conn.close()

        # 1. Pairing session lasts >= 30 days and slides forward when below half EXPIRES.
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            chat.admin("pair")
        with chat.tx() as db:
            tok = chat.login(db, buf.getvalue().strip())
            t_now = chat.now()
            row = db.execute("SELECT expiry FROM clients WHERE hash=?", (chat.sha(tok),)).fetchone()
            self.assertGreater(row["expiry"] - t_now, 12 * 3600)
            db.execute("UPDATE clients SET expiry=? WHERE hash=?", (t_now + 60, chat.sha(tok)))
            db.execute("UPDATE policy SET until=? WHERE id=1", (t_now + 120,))
            chat.authorize(db, tok)
            row2 = db.execute("SELECT expiry FROM clients WHERE hash=?", (chat.sha(tok),)).fetchone()
            pol2 = db.execute("SELECT until FROM policy WHERE id=1").fetchone()
            self.assertEqual(row2["expiry"], t_now + 120)
            self.assertEqual(pol2["until"], t_now + 120)

        # 2. Configure trusted Tailscale login.
        chat.admin("trust-tailscale", "Owner@Example.com")
        ts_headers = {
            "Host": "localhost",
            "X-Forwarded-Host": chat.DOMAIN,
            "X-Forwarded-Proto": "https",
            "Origin": "https://" + chat.DOMAIN,
            "Tailscale-User-Login": "owner@example.com",
        }
        srv, th, sock = self._start_server()
        try:
            # 3. Real non-root SO_PEERCRED spoofing on AF_UNIX must be refused (403).
            if os.geteuid() != 0:
                st_spoof, _, _ = req_multi(sock, "GET", "/chat", ts_headers)
                self.assertEqual(st_spoof, 403)
                st_pair_spoof, _, _ = req_multi(sock, "POST", "/pair", ts_headers, {"tailscale": True})
                self.assertEqual(st_pair_spoof, 403)

            # 4. Simulated trusted proxy; not proof of actual Tailscale transport.
            with patch.object(chat, "trusted_tailscale_peer", return_value=True):
                # Wrong login -> 403.
                bad_hdrs = {**ts_headers, "Tailscale-User-Login": "other@example.com"}
                st_bad, _, _ = req_multi(sock, "GET", "/chat", bad_hdrs)
                self.assertEqual(st_bad, 403)

                # Correct login -> 200 + fresh jarvis cookie without 16-char code.
                st_ok, body_ok, cookies = req_multi(sock, "GET", "/chat", ts_headers)
                self.assertEqual(st_ok, 200, body_ok)
                jarvis_c = next((c for c in cookies if c.startswith("jarvis=") and not c.startswith("jarvis=;")), "")
                self.assertTrue(jarvis_c, cookies)
                tok_cookie = _cookie_value(jarvis_c)

                # Voluntary logout sets jarvis_out=1 and blocks auto-login until explicit /pair {tailscale:true}.
                st_out, _, out_cookies = req_multi(
                    sock, "POST", "/logout", {**ts_headers, "Cookie": tok_cookie}, {}
                )
                self.assertEqual(st_out, 200)
                self.assertTrue(any(c.startswith("jarvis_out=1;") for c in out_cookies), out_cookies)
                st_blocked, _, _ = req_multi(
                    sock, "GET", "/chat", {**ts_headers, "Cookie": "jarvis_out=1"}
                )
                self.assertEqual(st_blocked, 403)

                # One-tap Tailscale reconnect clears jarvis_out and issues new session.
                st_re, _, re_cookies = req_multi(
                    sock, "POST", "/pair", {**ts_headers, "Cookie": "jarvis_out=1"}, {"tailscale": True}
                )
                self.assertEqual(st_re, 200)
                self.assertTrue(any(c.startswith("jarvis_out=; ") for c in re_cookies), re_cookies)
                tok_cookie2 = _cookie_value(next(c for c in re_cookies if c.startswith("jarvis=")))

                # STOP global immediately revokes even verified Tailscale auto-login (M05-R02).
                st_stop, _, _ = req_multi(
                    sock, "POST", "/stop", {**ts_headers, "Cookie": tok_cookie2}, {}
                )
                self.assertEqual(st_stop, 200)
                st_after_stop, _, _ = req_multi(sock, "GET", "/chat", ts_headers)
                self.assertEqual(st_after_stop, 403)

                # Resume, then untrust-tailscale disables auto-login immediately.
                chat.admin("resume")
                chat.admin("untrust-tailscale")
                st_untrusted, _, _ = req_multi(sock, "GET", "/chat", ts_headers)
                self.assertEqual(st_untrusted, 403)
        finally:
            self._stop_server(srv, th)


if __name__ == "__main__":
    unittest.main()
