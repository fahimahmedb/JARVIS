"""Tests — projection UI de l'état d'un tour de conversation interrompu (M05).

Candidat : ``owner_1227g_conversation_interrupted_turn_status.py``.
Sources versionnées réelles exécutées ici en differential testing (lecture seule
du dépôt, fixtures locales sous répertoire temporaire) :

* ``deploy/conversation/chat.py`` — ``reconcile_interrupted`` (l.913-945) et
  ``display``, appelées **telles quelles** sur une base ``control.db`` réelle
  créée par ``chat.init()`` dans un ``HOME`` temporaire ;
* ``deploy/conversation/p0_missions.py`` — ``mission_binding``,
  ``_source_doc_record``, ``check_archived_p0``, magasin réel ``p0_core.Store``
  (submit/claim/finish) pour les fixtures ``result_available`` ;
* ``deploy/conversation/app.js`` — parité des libellés de repli affichés par
  l'UI.

Couverture de l'acceptation
--------------------------
1. ``TestProjectionVersusRealReconcile`` — la projection, construite sur
   fixtures, donne **exactement** l'état terminal que la vraie logique
   ``reconcile_interrupted`` produit (done / queued / unknown), y compris
   l'appel ``quarantine_wait`` : tour interrompu, attente et résultat
   effectivement disponible sont distinguished sur les trois branches.
2. ``TestInterruptedNeverShowsSuccessOrForeignOutput`` — un état interrompu
   n'affiche ni succès ni sortie d'un autre tour (y compris dans un fil mixte),
   et les états stockés ``unknown``/``stopped`` restent interrompus.
3. ``TestStoredTerminalProjectionVsDisplay`` — parité avec la vraie ``display``
   pour les tours terminés, et mise en évidence du cas d'écran (``running``
   stale) que la projection résout sans toucher à l'état.
4. ``TestNoRealStateChange`` — aucune écriture d'état réel : entrées
   inchangées, ``control.db`` inchangé, module pur stdlib sans I/O.
5. ``TestVersionedContractFidelity`` — parité structurelle avec la source
   versionnée (branches, messages de refus, regex, libellés app.js).

Frontières respectées : aucun réseau, aucune donnée utilisateur, aucune
production, aucune qualification produit, aucun fichier créé hors des deux
chemins du lot (les fixtures de test vivent dans un temporaire système
approuvé et sont supprimées).
"""

from __future__ import annotations

import ast
import copy
import inspect
import json
import re
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

# --- Chemins : source versionnée + candidat dans les chemins du lot uniquement -

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CONV = ROOT / "deploy" / "conversation"
CHAT_PY = CONV / "chat.py"
APP_JS = CONV / "app.js"
P0_MISSIONS_PY = CONV / "p0_missions.py"
if not CHAT_PY.is_file():
    raise RuntimeError(f"Source versionnée absente : {CHAT_PY}")

if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import owner_1227g_conversation_interrupted_turn_status as cand

if str(CONV) not in sys.path:
    sys.path.insert(0, str(CONV))
import chat
import p0_core
import p0_missions

# --- Fixtures synthétiques figées (aucune horloge, aucun modèle) -------------

EPOCH = 1
CREATED = 1_766_954_400
PROJECT = "demo"
COMMIT = "1" * 40
BODY = "État réel du jalon M05 : quels acquis sont documentés ?"
QUESTION = f"/mission {PROJECT} {BODY}"
PLAIN_QUESTION = "Statut local du dépôt JARVIS ?"
PLAIN_ANSWER = "Le dépôt local est à jour, vérification terminée."
SLICE_TEXT = (
    "| M05 | Interface native utilisable | Oui | Preuve #7684236515 | Ouvert |\n"
    "| M05 | Projection d'état interrompu | Oui | Fixture reconcile | Fermé |\n"
    "| M05 | Qualification produit | Non | — | Ouvert |\n"
)
ANSWER_TEXT = "\n".join(
    [
        f"Mission Git en lecture seule · {PROJECT}@{COMMIT}",
        p0_missions.EVIDENCE_SCOPE,
        "Recherche « jalon M05 » (/), complète pour cette recherche littérale "
        "dans ce périmètre : 1/1 fichiers admissibles entièrement parcourus ; "
        "0 entrées exclues ; 1/1 résultats montrés au modèle.",
        "Ce que les pièces indiquent, mot pour mot :",
        "- « Interface native utilisable. » [1] L1",
        "Recommandation non émise : aucun lien explicite avec les faits cités.",
        "Limite : extrait unique, présence textuelle seulement.",
    ]
)

SOURCE = {
    "number": 1,
    "path": "ETAT.md",
    "commit": COMMIT,
    "blob_oid": "a" * 40,
    "blob_sha256": chat.digest(b"synthetic-blob"),
    "start_line": 1,
    "end_line": 3,
    "start_byte": 0,
    "end_byte": len(SLICE_TEXT.encode()),
    "slice_sha256": chat.sha(SLICE_TEXT),
}
DOCS_RECORDS = [p0_missions._source_doc_record(PROJECT, {**SOURCE, "text": SLICE_TEXT})]
_UNSET = object()

_TMP_DIR = Path("/tmp/opencode") if Path("/tmp/opencode").is_dir() else None


def observe_p0_store(home, task_id, name):
    """Observation en lecture seule du magasin P0 (fixture ``p0_store``)."""
    db_path, fixtures = p0_missions.store_paths(home)
    db_path, fixtures = Path(db_path), Path(fixtures)
    if not db_path.is_file() or db_path.is_symlink():
        return None
    fpath = fixtures / name
    if fpath.is_file() and not fpath.is_symlink():
        data = fpath.read_bytes()
        fixture_sha, fixture_bytes = chat.digest(data), len(data)
    else:
        fixture_sha, fixture_bytes = None, None
    with closing(sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        row = db.execute(
            "SELECT t.*, r.evidence, r.generation AS receipt_generation"
            " FROM tasks t LEFT JOIN receipts r ON r.task_id=t.id WHERE t.id=?",
            (task_id,),
        ).fetchone()
    return {
        "fixture_sha256": fixture_sha,
        "fixture_bytes": fixture_bytes,
        "task": dict(row) if row else None,
    }


def mission_messages(tid, cid, *, answer_mode="intact"):
    u = {
        "id": chat.digest(("user" + tid).encode())[:32],
        "session_id": cid,
        "message_uid": "u" + tid,
        "role": "user",
        "content": QUESTION,
    }
    a = {
        "id": chat.digest(("assistant" + tid).encode())[:32],
        "session_id": cid,
        "message_uid": "a" + tid,
        "role": "assistant",
        "content": ANSWER_TEXT,
    }
    if answer_mode == "intact":
        return [u, a]
    if answer_mode == "missing_answer":
        return [u]
    if answer_mode == "duplicate_answer":
        return [u, a, {**a, "id": chat.digest(("dup" + tid).encode())[:32]}]
    if answer_mode == "foreign_session":
        return [u, {**a, "session_id": "f" * 32}]
    if answer_mode == "answer_altered":
        return [u, {**a, "content": ANSWER_TEXT + "\nSortie d'un autre tour."}]
    raise AssertionError(f"answer_mode inconnu : {answer_mode!r}")


def mission_receipt(tid, cid, *, task_id, p0_status, p0_receipt_sha256):
    names = [{"name": d["name"], "sha256": d["sha256"]} for d in DOCS_RECORDS]
    numbers = sorted({int(n) for n in re.findall(r"\[(\d+)\]", ANSWER_TEXT)})
    return {
        "conversation": cid,
        "request": tid,
        "model": "Qwen3.5-4B-Q4_K_M",
        "model_evidence": "local_peer_and_mapped_file",
        "model_calls": 1,
        "p0_task_id": task_id,
        "p0_status": p0_status,
        "p0_receipt_sha256": p0_receipt_sha256,
        "mission_project": PROJECT,
        "mission_commit": COMMIT,
        "verifier_verdict": "SOURCE_EXCERPTS_MATCHED",
        "verifier_issues": [],
        "tool_trace": [{"step": 1, "action": "read", "path": "ETAT.md"}],
        "verified_sources": [dict(SOURCE)],
        "question_sha256": chat.sha(QUESTION),
        "answer_sha256": chat.sha(ANSWER_TEXT),
        "context_sha256": chat.sha(chat.canonical([])),
        "documents": names,
        "citations": [{"number": n, **names[n - 1]} for n in numbers],
        "usage": {"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30},
        "seconds": 1.25,
        "created": CREATED,
        "completed": CREATED + 7,
        "attempts": 1,
    }


# --- Harnais : vrai chat.py sur un HOME temporaire ---------------------------

class RealLogicHarness(unittest.TestCase):
    """``chat.init()``/``reconcile_interrupted``/``display`` réels, HOME temporaire.

    ``history`` est remplacé par la transcript de fixture (le vrai service le
    ferait via son magasin natif Hermes) et ``quarantine_wait`` par un
    enregistreur, pour observer la décision réelle sans effet magasin.
    """

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="m05-1227g-", dir=_TMP_DIR)
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "conversation_home"
        home_patch = mock.patch.object(chat, "HOME", self.home)
        home_patch.start()
        self.addCleanup(home_patch.stop)
        chat.init()
        self._seq = 0
        self.transcript = []
        history_patch = mock.patch.object(
            chat, "history", lambda cid: [dict(m) for m in self.transcript]
        )
        history_patch.start()
        self.addCleanup(history_patch.stop)
        self.quarantine_calls = []

        def _record(home, tid, task_id):
            self.quarantine_calls.append((str(home), tid, task_id))

        q_patch = mock.patch.object(chat.p0_missions, "quarantine_wait", _record)
        q_patch.start()
        self.addCleanup(q_patch.stop)

    # --- identifiants 32-hex, sans horloge ---
    def next_id(self):
        self._seq += 1
        return f"{self._seq:032x}"

    # --- base réelle ---
    def insert_turn(self, row):
        with chat.tx() as db:
            db.execute(
                "INSERT INTO turns(tid,cid,epoch,question,docs,status,created,finished,"
                "receipt,attempts,mission_project,mission_commit,p0_task_id,receipt_stage) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    row["tid"],
                    row["cid"],
                    row["epoch"],
                    row["question"],
                    row["docs"],
                    row["status"],
                    row["created"],
                    row.get("finished"),
                    row.get("receipt"),
                    row.get("attempts", 0),
                    row.get("mission_project"),
                    row.get("mission_commit"),
                    row.get("p0_task_id"),
                    row.get("receipt_stage"),
                ),
            )

    def row_of(self, tid):
        with chat.tx() as db:
            live = db.execute("SELECT * FROM turns WHERE tid=?", (tid,)).fetchone()
        self.assertIsNotNone(live, f"tour absent : {tid}")
        return dict(live)

    def run_real_reconcile(self, tid, *, resume):
        """Exécute la vraie ``reconcile_interrupted`` et renvoie son état écrit."""
        self.quarantine_calls.clear()
        with chat.tx() as db:
            live = db.execute("SELECT * FROM turns WHERE tid=?", (tid,)).fetchone()
            self.assertIsNotNone(live)
            chat.reconcile_interrupted(db, live, resume=resume)
        out = self.row_of(tid)
        return {
            "status": out["status"],
            "receipt": json.loads(out["receipt"]) if out["receipt"] else None,
            "docs": json.loads(out["docs"]) if out["docs"] else None,
            "finished": out["finished"],
            "quarantine": [(t, k) for _, t, k in self.quarantine_calls],
        }

    def run_display(self, cid):
        """Vraie ``display`` : ('ok', résultat) ou ('refused', type, message)."""
        policy = {"epoch": EPOCH, "until": chat.now() + 3600}
        try:
            with chat.tx() as db:
                return ("ok", chat.display(db, policy, cid))
        except Exception as exc:  # la vraie display propage Reject/ThreadUnavailable
            return ("refused", type(exc).__name__, str(exc))

    def project(self, row, transcript, *, resume=False, p0_store=None):
        """Projection sans mutation d'entrée (contrôle systématique)."""
        before = copy.deepcopy((row, transcript, p0_store))
        out = cand.project_turn_status(row, transcript, resume=resume, p0_store=p0_store)
        self.assertEqual(
            before, (row, transcript, p0_store), "la projection a modifié une entrée"
        )
        return out

    def assert_matches_real(self, *, row, transcript, p0_store, resume, expected):
        """La projection et la vraie écriture réelle doivent converger.

        ``expected`` ∈ {"done", "queued", "unknown"} : l'état projeté, l'état
        réellement écrit, le reçu, ``quarantine``, le libellé et l'absence de
        réponse pour un tour interrompu sont toutes vérifiés ensemble.
        """
        proj = self.project(row, transcript, resume=resume, p0_store=p0_store)
        # La vraie logique lit les messages natifs via history() : la transcript
        # de la fixture doit y être montée avant l'écriture réelle.
        self.transcript = list(transcript)
        real = self.run_real_reconcile(row["tid"], resume=resume)
        self.assertEqual(proj["status"], expected, (proj, real))
        self.assertEqual(real["status"], expected, (proj, real))
        state = {"done": "result_available", "queued": "waiting", "unknown": "interrupted"}[expected]
        self.assertEqual(proj["state"], state, proj)
        self.assertEqual(proj["stored_status"], "running", proj)
        self.assertEqual(proj["quarantine"], bool(real["quarantine"]), (proj, real))
        if real["quarantine"]:
            self.assertEqual(real["quarantine"][0], (row["tid"], row.get("p0_task_id")))
        if expected == "done":
            self.assertIsNotNone(real["receipt"])
            self.assertIsNotNone(proj["receipt"])
            self.assertEqual(chat.canonical(proj["receipt"]), chat.canonical(real["receipt"]))
            self.assertEqual(proj["finished"], real["finished"])
            self.assertEqual(proj["finished"], proj["receipt"]["completed"])
            self.assertTrue(proj["answer"])
            self.assertIsNone(proj["label"])
            self.assertEqual(proj["reason"], "STAGED_OUTPUT_VERIFIED")
        else:
            self.assertIsNone(real["receipt"])
            self.assertIsNone(proj["receipt"])
            self.assertIsNone(proj["finished"])
            self.assertIsNone(proj["answer"])
        if expected == "queued":
            self.assertEqual(proj["label"], cand.APP_STATUS_FALLBACK["queued"])
            self.assertEqual(proj["reason"], "RESTART_BOUNDARY_NOTHING_ATTEMPTED")
        if expected == "unknown":
            self.assertEqual(proj["label"], cand.APP_STATUS_FALLBACK["unknown"])
            self.assertNotEqual(proj["reason"], "STAGED_OUTPUT_VERIFIED")
        return proj, real


# --- Constructeurs de fixtures ------------------------------------------------

class MissionFixtureMixin:
    """Tour mission interrompu : stage réel, magasin P0 réel, transcript réelle."""

    def build_p0_store(self, tid, mode, expected_evidence):
        name, manifest, manifest_sha, task_id = p0_missions.mission_binding(
            tid, PROJECT, COMMIT, BODY
        )
        fixtures = Path(p0_missions.store_paths(self.home)[1])
        with p0_missions.open_store(self.home) as store:
            (fixtures / name).write_bytes(manifest)
            sub = store.submit(
                PROJECT, "sha256", name, manifest_sha, manifest_sha,
                label=f"mission:{tid[:12]}",
            )
            self.assertEqual(sub, {"status": "PENDING", "task_id": task_id})
            if mode != "pending":
                lease = store.claim("jarvis-chat", seconds=300.0, available=("local",))
                self.assertIsNotNone(lease, "bail P0 non obtenu pour la fixture")
                self.assertEqual(lease["id"], task_id)
                term = store.finish(lease, p0_missions.observe(fixtures, "sha256", name))
                self.assertEqual(term["status"], "DONE_VERIFIED")
        if mode == "corrupt":
            (fixtures / name).write_bytes(b"manifeste corrompu\n")
        observation = observe_p0_store(self.home, task_id, name)
        self.assertIsNotNone(observation)
        if mode == "done":
            self.assertEqual(observation["fixture_sha256"], manifest_sha)
            self.assertEqual(observation["task"]["evidence"], expected_evidence)
            self.assertEqual(observation["task"]["status"], "DONE_VERIFIED")
            self.assertEqual(observation["task"]["attempts"], 1)
            self.assertEqual(observation["task"]["receipt_generation"],
                             observation["task"]["generation"])
        elif mode == "pending":
            self.assertEqual(observation["task"]["status"], "PENDING")
        elif mode == "corrupt":
            self.assertNotEqual(observation["fixture_sha256"], manifest_sha)
        else:
            raise AssertionError(f"mode de magasin inconnu : {mode!r}")
        return observation

    def make_mission_turn(
        self,
        *,
        store="done",
        answer_mode="intact",
        stage=_UNSET,
        receipt_patch=None,
        attempts=1,
        with_transcript=True,
    ):
        tid = self.next_id()
        cid = self.next_id()
        name, manifest, manifest_sha, task_id = p0_missions.mission_binding(
            tid, PROJECT, COMMIT, BODY
        )
        expected_evidence = chat.canonical(
            {
                "op": "sha256",
                "input": name,
                "expected": manifest_sha,
                "result": manifest_sha,
                "source_sha256": manifest_sha,
                "source_bytes": len(manifest),
            }
        )
        receipt = mission_receipt(
            tid,
            cid,
            task_id=task_id,
            p0_status="DONE_VERIFIED",
            p0_receipt_sha256=chat.sha(expected_evidence),
        )
        if receipt_patch:
            receipt.update(receipt_patch)
        if stage is _UNSET:
            stage = chat.canonical({"receipt": receipt, "docs": DOCS_RECORDS})
        p0_store = self.build_p0_store(tid, store, expected_evidence) if store != "missing" else None
        row = {
            "tid": tid,
            "cid": cid,
            "epoch": EPOCH,
            "question": QUESTION,
            "docs": chat.canonical([]),
            "status": "running",
            "created": CREATED,
            "finished": None,
            "receipt": None,
            "attempts": attempts,
            "mission_project": PROJECT,
            "mission_commit": COMMIT,
            "p0_task_id": task_id,
            "receipt_stage": stage,
        }
        return SimpleNamespace(
            row=row,
            transcript=mission_messages(tid, cid, answer_mode=answer_mode) if with_transcript else [],
            p0_store=p0_store,
            receipt=receipt,
            answer=ANSWER_TEXT,
            tid=tid,
            cid=cid,
            task_id=task_id,
        )

    def make_plain_turn(self, *, stage=_UNSET, **overrides):
        tid = self.next_id()
        cid = self.next_id()
        row = {
            "tid": tid,
            "cid": cid,
            "epoch": EPOCH,
            "question": PLAIN_QUESTION,
            "docs": chat.canonical([]),
            "status": "running",
            "created": CREATED,
            "finished": None,
            "receipt": None,
            "attempts": 0,
            "mission_project": None,
            "mission_commit": None,
            "p0_task_id": None,
            "receipt_stage": None if stage is _UNSET else stage,
        }
        row.update(overrides)
        return SimpleNamespace(
            row=row, tid=tid, cid=cid, transcript=[], p0_store=None, receipt=None,
            answer=None,
        )

    def make_plain_done_turn(self, *, cid=None):
        tid = self.next_id()
        cid = cid or self.next_id()
        text = "État local ligne 1\nÉtat local ligne 2\n"
        docs = [{"name": "notes.md", "text": text, "sha256": chat.sha(text)}]
        receipt = {
            "conversation": cid,
            "request": tid,
            "question_sha256": chat.sha(PLAIN_QUESTION),
            "answer_sha256": chat.sha(PLAIN_ANSWER),
            "documents": [{"name": "notes.md", "sha256": chat.sha(text)}],
            "citations": [],
            "usage": {},
            "seconds": 0.42,
            "created": CREATED,
            "completed": CREATED + 3,
            "attempts": 1,
            "model": "Qwen3.5-4B-Q4_K_M",
            "model_evidence": "local_peer_and_mapped_file",
            "model_calls": 1,
        }
        row = {
            "tid": tid,
            "cid": cid,
            "epoch": EPOCH,
            "question": PLAIN_QUESTION,
            "docs": chat.canonical(docs),
            "status": "done",
            "created": CREATED,
            "finished": receipt["completed"],
            "receipt": chat.canonical(receipt),
            "attempts": 1,
            "mission_project": None,
            "mission_commit": None,
            "p0_task_id": None,
            "receipt_stage": None,
        }
        transcript = [
            {
                "id": chat.digest(("user" + tid).encode())[:32],
                "session_id": cid,
                "message_uid": "u" + tid,
                "role": "user",
                "content": PLAIN_QUESTION,
            },
            {
                "id": chat.digest(("assistant" + tid).encode())[:32],
                "session_id": cid,
                "message_uid": "a" + tid,
                "role": "assistant",
                "content": PLAIN_ANSWER,
            },
        ]
        return SimpleNamespace(
            row=row, transcript=transcript, receipt=receipt, answer=PLAIN_ANSWER,
            tid=tid, cid=cid,
        )


# --- 1. Differential : projection == vraie reconcile_interrupted --------------

class TestProjectionVersusRealReconcile(RealLogicHarness, MissionFixtureMixin):
    """Les trois branches de la vraie logique, vérifiées deux fois : écriture
    réelle (``chat.reconcile_interrupted``) et projection du candidat."""

    def _run(self, fixture, *, resume, expected):
        self.insert_turn(fixture.row)
        return self.assert_matches_real(
            row=fixture.row,
            transcript=fixture.transcript,
            p0_store=fixture.p0_store,
            resume=resume,
            expected=expected,
        )

    def test_mission_result_disponible_service_interrupte(self):
        fx = self.make_mission_turn(store="done")
        proj, real = self._run(fx, resume=False, expected="done")
        self.assertEqual(proj["answer"], ANSWER_TEXT)
        self.assertEqual(proj["receipt"]["hermes_message"], fx.transcript[1]["id"])
        self.assertEqual(proj["receipt"]["request"], fx.tid)
        self.assertEqual(proj["quarantine"], False)
        self.assertEqual(real["quarantine"], [])

    def test_mission_result_disponible_reprise_demarrage(self):
        fx = self.make_mission_turn(store="done")
        proj, _ = self._run(fx, resume=True, expected="done")
        self.assertEqual(proj["state"], "result_available")

    def test_mission_sans_stage_resta_toujours_interrompu(self):
        # Un tour mission sans stage ne peut jamais redevenir queued :
        # la vraie logique tombe au bas de la fonction (+ quarantine).
        fx = self.make_mission_turn(store="missing", stage=None, attempts=0,
                                    with_transcript=False)
        proj, real = self._run(fx, resume=True, expected="unknown")
        self.assertEqual(proj["reason"], "RESTART_BOUNDARY_NOT_ELIGIBLE")
        self.assertEqual(proj["detail"], "tour mission : jamais remis en file")
        self.assertEqual(proj["quarantine"], True)
        self.assertEqual(len(real["quarantine"]), 1)

    def test_interrompu_magasin_p0_absent(self):
        fx = self.make_mission_turn(store="missing")
        proj, _ = self._run(fx, resume=False, expected="unknown")
        self.assertEqual(proj["reason"], "STAGED_OUTPUT_NOT_VERIFIABLE")
        self.assertEqual(proj["detail"], "Reçu de mission incomplet ou incohérent")
        self.assertEqual(proj["cause"], "Données P0 absentes.")
        self.assertEqual(proj["quarantine"], True)

    def test_interrompu_magasin_p0_non_terminal(self):
        fx = self.make_mission_turn(store="pending")
        proj, _ = self._run(fx, resume=False, expected="unknown")
        self.assertEqual(proj["detail"], "Reçu de mission incomplet ou incohérent")
        self.assertEqual(proj["cause"], "Admission P0 non concordante.")
        self.assertEqual(proj["quarantine"], True)

    def test_interrompu_manifeste_archive_corrompu(self):
        fx = self.make_mission_turn(store="corrupt")
        proj, _ = self._run(fx, resume=False, expected="unknown")
        self.assertEqual(proj["detail"], "Reçu de mission incomplet ou incohérent")
        self.assertEqual(proj["cause"], "Manifeste archivé incohérent.")
        self.assertEqual(proj["quarantine"], True)

    def test_interrompu_transcript_sans_sortie(self):
        fx = self.make_mission_turn(store="done", answer_mode="missing_answer")
        proj, _ = self._run(fx, resume=False, expected="unknown")
        self.assertEqual(proj["detail"], "Messages natifs non concordants")
        self.assertEqual(proj["quarantine"], True)

    def test_interrompu_uid_reponse_duplique(self):
        fx = self.make_mission_turn(store="done", answer_mode="duplicate_answer")
        proj, _ = self._run(fx, resume=False, expected="unknown")
        self.assertEqual(proj["detail"], "Messages natifs non concordants")

    def test_interrompu_session_etrangere(self):
        fx = self.make_mission_turn(store="done", answer_mode="foreign_session")
        proj, _ = self._run(fx, resume=False, expected="unknown")
        self.assertEqual(proj["detail"], "Messages natifs non concordants")

    def test_interrompu_reu_lie_a_un_autre_tour(self):
        other = self.next_id()
        fx = self.make_mission_turn(store="done", receipt_patch={"request": other})
        proj, _ = self._run(fx, resume=False, expected="unknown")
        self.assertEqual(proj["detail"], "Messages natifs non concordants")

    def test_interrompu_sortie_de_tour_substituee(self):
        fx = self.make_mission_turn(store="done", answer_mode="answer_altered")
        proj, _ = self._run(fx, resume=False, expected="unknown")
        self.assertEqual(proj["detail"], "Messages natifs non concordants")

    def test_interrompu_stage_inlisible(self):
        fx = self.make_mission_turn(store="missing", stage='{"receipt":')
        proj, real = self._run(fx, resume=False, expected="unknown")
        self.assertEqual(proj["reason"], "STAGED_OUTPUT_NOT_VERIFIABLE")
        self.assertTrue(proj["detail"])
        self.assertEqual(len(real["quarantine"]), 1)

    def test_interrompu_stage_sans_cle(self):
        fx = self.make_mission_turn(store="missing", stage=chat.canonical({"docs": []}))
        proj, _ = self._run(fx, resume=False, expected="unknown")
        self.assertEqual(proj["reason"], "STAGED_OUTPUT_NOT_VERIFIABLE")
        self.assertIn("receipt", proj["detail"])

    def test_tour_simple_attente_frontiere_de_reprise(self):
        fx = self.make_plain_turn()
        proj, real = self._run(fx, resume=True, expected="queued")
        self.assertEqual(proj["reason"], "RESTART_BOUNDARY_NOTHING_ATTEMPTED")
        self.assertEqual(proj["label"], "En attente")
        self.assertEqual(real["quarantine"], [])

    def test_tour_simple_interrompu_sans_reprise(self):
        fx = self.make_plain_turn()
        proj, _ = self._run(fx, resume=False, expected="unknown")
        self.assertEqual(proj["reason"], "RESTART_BOUNDARY_NOT_ELIGIBLE")
        self.assertEqual(proj["detail"], "reprise non demandée")

    def test_tour_simple_deja_tente_interrompu(self):
        fx = self.make_plain_turn(attempts=1)
        proj, _ = self._run(fx, resume=True, expected="unknown")
        self.assertEqual(proj["detail"], "attempts déjà engagé")

    def test_stage_sur_tour_non_mission_interrompu(self):
        fx = self.make_plain_turn(stage=chat.canonical({"receipt": {}, "docs": []}))
        proj, _ = self._run(fx, resume=True, expected="unknown")
        self.assertEqual(proj["reason"], "STAGE_WITHOUT_MISSION")
        self.assertEqual(proj["quarantine"], False)


# --- 2. Un état interrompu n'affiche ni succès ni sortie étrangère ------------

class TestInterruptedNeverShowsSuccessOrForeignOutput(
    RealLogicHarness, MissionFixtureMixin
):
    """Acceptation 2 : ni faux succès, ni sortie d'un autre tour."""

    def test_tous_les_etats_interrompus_refusent_succes_et_reponse(self):
        fixtures = [
            # (fixture, resume) : chaque cas doit résoudre en interrompu —
            # un tour simple non tenté sous resume=True est une frontière
            # d'attente légitime, couverte à part par le test dédié.
            (self.make_mission_turn(store="missing"), True),
            (self.make_mission_turn(store="done", answer_mode="missing_answer"), True),
            (self.make_mission_turn(store="done", answer_mode="answer_altered"), True),
            (self.make_plain_turn(), False),
            (self.make_plain_turn(attempts=1), True),
        ]
        for fx, resume in fixtures:
            with self.subTest(row=fx.row["tid"], resume=resume):
                proj = self.project(fx.row, fx.transcript, resume=resume, p0_store=fx.p0_store)
                self.assertEqual(proj["state"], "interrupted")
                self.assertEqual(proj["status"], "unknown")
                self.assertNotEqual(proj["status"], "done")
                self.assertIsNone(proj["answer"])
                self.assertIsNone(proj["receipt"])
                self.assertEqual(proj["label"], cand.APP_STATUS_FALLBACK["unknown"])
                self.assertNotIn("réponse", (proj["label"] or "").lower())

    def test_sortie_d_un_autre_tour_du_meme_fil_jamais_reutilisee(self):
        # Fil mixte : tour 1 terminé (réponse déjà affichable), tour 2 mission
        # interrompu dont la sortie native est absente, malgré un stage complet
        # et un magasin P0 valide.
        mission = self.make_mission_turn(store="done", answer_mode="missing_answer")
        done = self.make_plain_done_turn(cid=mission.cid)
        self.assertNotEqual(done.tid, mission.tid)
        self.insert_turn(done.row)
        self.insert_turn(mission.row)
        mixed = done.transcript + mission.transcript  # u1, a1, u2 (a2 absent)
        proj2 = self.project(mission.row, mixed, resume=False, p0_store=mission.p0_store)
        self.assertEqual(proj2["state"], "interrupted")
        self.assertEqual(proj2["status"], "unknown")
        self.assertIsNone(proj2["answer"], "la réponse du tour 1 a fuité dans le tour 2")
        self.assertIsNone(proj2["receipt"])
        proj1 = self.project(done.row, mixed)
        self.assertEqual(proj1["state"], "result_available")
        self.assertEqual(proj1["answer"], PLAIN_ANSWER)
        self.assertEqual(proj1["receipt"]["request"], done.tid)
        # Et la vraie logique écrit bien unknown pour ce tour 2.
        self.transcript = list(mixed)
        real = self.run_real_reconcile(mission.tid, resume=False)
        self.assertEqual(real["status"], "unknown")
        self.assertEqual(real["receipt"], None)
        self.assertEqual(real["quarantine"], [(mission.tid, mission.row["p0_task_id"])])
        self.assertEqual(proj2["quarantine"], True)

    def test_reu_d_une_autre_conversation_rejete(self):
        other_cid = self.next_id()
        fx = self.make_mission_turn(
            store="done",
            receipt_patch={"conversation": other_cid},
        )
        # La session des messages natifs reste sur le cid du tour : échec natif.
        self.insert_turn(fx.row)
        proj = self.project(fx.row, fx.transcript, resume=False, p0_store=fx.p0_store)
        self.assertEqual(proj["state"], "interrupted")
        self.assertIsNone(proj["answer"])
        self.transcript = list(fx.transcript)
        real = self.run_real_reconcile(fx.tid, resume=False)
        self.assertEqual(real["status"], "unknown")

    def test_etats_stockes_unknown_et_stopped_restants_interrompus(self):
        unknown = self.make_plain_turn(status="unknown", finished=CREATED + 9)
        stopped = self.make_plain_turn(status="stopped", finished=CREATED + 11)
        mission_unknown = self.make_plain_turn(
            status="unknown",
            question=QUESTION,
            mission_project=PROJECT,
            mission_commit=COMMIT,
            p0_task_id="0" * 64,
        )
        for fx, label in (
            (unknown, cand.APP_STATUS_FALLBACK["unknown"]),
            (stopped, cand.APP_STATUS_FALLBACK["stopped"]),
        ):
            proj = self.project(fx.row, [])
            self.assertEqual(proj["state"], "interrupted")
            self.assertEqual(proj["status"], fx.row["status"])
            self.assertEqual(proj["label"], label)
            self.assertIsNone(proj["answer"])
            self.assertIsNone(proj["receipt"])
            self.assertEqual(proj["finished"], fx.row["finished"])
        proj = self.project(mission_unknown.row, [])
        self.assertEqual(proj["state"], "interrupted")
        self.assertEqual(proj["quarantine"], True)
        self.assertIsNone(proj["answer"])

    def test_statut_inconnu_echec_ferme_vers_interrompu(self):
        fx = self.make_plain_turn(status="weird")
        proj = self.project(fx.row, [])
        self.assertEqual(proj["state"], "interrupted")
        self.assertEqual(proj["reason"], "UNRECOGNISED_STATUS")
        self.assertEqual(proj["label"], cand.APP_STATUS_FALLBACK["unknown"])
        self.assertIsNone(proj["answer"])


# --- 3. Parité avec la vraie display -----------------------------------------

class TestStoredTerminalProjectionVsDisplay(RealLogicHarness, MissionFixtureMixin):
    """Les tours terminés projettent exactement ce que ``display`` affiche, et
    le cas d'écran ``running`` stale est résolu sans changer l'état réel."""

    def test_tour_done_affiche_identique_a_la_vraie_display(self):
        fx = self.make_plain_done_turn()
        self.insert_turn(fx.row)
        self.transcript = list(fx.transcript)
        proj = self.project(fx.row, fx.transcript)
        status, payload = self.run_display(fx.cid)
        self.assertEqual(status, "ok", payload)
        turns = [t for t in payload["turns"] if t["tid"] == fx.tid]
        self.assertEqual(len(turns), 1)
        turn = turns[0]
        self.assertEqual(proj["status"], "done")
        self.assertEqual(turn["status"], "done")
        self.assertEqual(proj["state"], "result_available")
        self.assertEqual(proj["answer"], turn["answer"])
        self.assertEqual(chat.canonical(proj["receipt"]), chat.canonical(turn["receipt"]))
        self.assertEqual(proj["finished"], turn["finished"])

    def test_done_falsifie_refuse_et_par_display_et_par_projection(self):
        fx = self.make_plain_done_turn()
        tampered = dict(fx.row)
        receipt = json.loads(fx.row["receipt"])
        receipt["answer_sha256"] = "0" * 64
        tampered["receipt"] = chat.canonical(receipt)
        self.insert_turn(tampered)
        self.transcript = list(fx.transcript)
        with self.assertRaises(cand.ProjectionRefusal) as caught:
            self.project(tampered, fx.transcript)
        self.assertEqual(str(caught.exception), "Incohérence de révision")
        status, kind, message = self.run_display(fx.cid)
        self.assertEqual(status, "refused")
        self.assertEqual(kind, "Reject")
        self.assertEqual(message, "Incohérence de révision")

    def test_running_stale_display_ment_interrompu_attente_ou_resultat(self):
        fx = self.make_plain_turn()
        self.insert_turn(fx.row)
        self.transcript = []
        status, payload = self.run_display(fx.cid)
        self.assertEqual(status, "ok", payload)
        turn = payload["turns"][0]
        # La vraie UI, sur le seul état stocké, dirait encore « en cours » :
        self.assertEqual(turn["status"], "running")
        self.assertEqual(
            cand.APP_STATUS_FALLBACK["running"],
            "Réponse en cours… Tu peux fermer cet écran.",
        )
        waiting = self.project(fx.row, [], resume=True)
        interrupted = self.project(fx.row, [], resume=False)
        self.assertEqual(waiting["state"], "waiting")
        self.assertEqual(waiting["status"], "queued")
        self.assertEqual(waiting["label"], "En attente")
        self.assertEqual(interrupted["state"], "interrupted")
        self.assertEqual(interrupted["status"], "unknown")
        self.assertNotIn(turn["status"], (waiting["status"], interrupted["status"]))
        # Aucune écriture réelle n'a eu lieu entre-temps.
        self.assertEqual(self.row_of(fx.tid)["status"], "running")

    def test_tour_queue_stoque_affiche_attente(self):
        fx = self.make_plain_turn(status="queued")
        proj = self.project(fx.row, [])
        self.assertEqual(proj["state"], "waiting")
        self.assertEqual(proj["label"], cand.APP_STATUS_FALLBACK["queued"])
        self.assertIsNone(proj["answer"])


# --- 4. Aucun changement d'état réel ------------------------------------------

class TestNoRealStateChange(RealLogicHarness, MissionFixtureMixin):
    """Acceptation 2 (seconde clause) : la projection ne touche rien."""

    def test_projections_ne_modifient_ni_base_ni_entrees_ni_quarantine(self):
        running = self.make_plain_turn()
        done = self.make_plain_done_turn()
        mission = self.make_mission_turn(store="done")
        for fx in (running, done, mission):
            self.insert_turn(fx.row)
        db_path = self.home / "control.db"
        rows_before = self.all_rows()
        bytes_before = db_path.read_bytes()
        self.project(running.row, [], resume=True)
        self.project(running.row, [], resume=False)
        self.project(done.row, done.transcript)
        self.project(mission.row, mission.transcript, resume=True, p0_store=mission.p0_store)
        cand.reconcile_projection(mission.row, mission.transcript, resume=True,
                                  p0_store=mission.p0_store)
        self.assertEqual(db_path.read_bytes(), bytes_before,
                         "la projection a modifié control.db")
        self.assertEqual(self.all_rows(), rows_before,
                        "la projection a modifié une ligne de turns")
        self.assertEqual(self.quarantine_calls, [],
                         "la projection a appelé quarantine_wait")

    def all_rows(self):
        with closing(
            sqlite3.connect(
                (self.home / "control.db").resolve().as_uri() + "?mode=ro", uri=True
            )
        ) as db:
            db.row_factory = sqlite3.Row
            return [dict(r) for r in db.execute("SELECT * FROM turns ORDER BY n")]

    def test_module_pur_stdlib_sans_io(self):
        source = Path(cand.__file__).read_text(encoding="utf-8")
        tree = ast.parse(source)
        imports = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imports.add((node.module or "").split(".")[0])
        self.assertEqual(imports - {"__future__"}, {"json", "hashlib", "re"},
                         f"imports interdits dans le candidat : {imports}")
        for token in ("sqlite3", "subprocess", "urllib", "socket", "tempfile",
                      "pathlib", ".execute(", "open(", "connect(", "time.time(",
                      "os.replace", "write_text", "write_bytes"):
            self.assertNotIn(token, source, f"surface d'état interdite : {token}")


# --- 5. Fidélité aux sources versionnées -------------------------------------

class TestVersionedContractFidelity(RealLogicHarness, MissionFixtureMixin):
    """Parité structurelle avec chat.py / p0_missions.py / app.js versionnés."""

    @staticmethod
    def _function_source(path, name):
        text = path.read_text(encoding="utf-8")
        tree = ast.parse(text)
        fn = next(
            node
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == name
        )
        return ast.get_source_segment(text, fn)

    def test_libelles_de_repli_identiques_a_app_js(self):
        app_js = APP_JS.read_text(encoding="utf-8")
        match = re.search(r"\|\|\((\{.*?\})\)\[t\.status\]", app_js, re.S)
        self.assertIsNotNone(match, "carte de repli introuvable dans app.js")
        pairs = dict(re.findall(r"(queued|running|unknown|stopped):'([^']*)'", match.group(1)))
        self.assertEqual(set(pairs), {"queued", "running", "unknown", "stopped"})
        self.assertEqual(pairs, dict(cand.APP_STATUS_FALLBACK))

    def test_branches_de_reconcile_projection_meme_ordre_que_chat_py(self):
        real_src = self._function_source(CHAT_PY, "reconcile_interrupted")
        cand_src = inspect.getsource(cand.reconcile_projection)
        # Prédicats de la vraie branche stage+mission :
        self.assertIn(
            'row["receipt_stage"] is not None and p0_missions.is_mission(row["question"])',
            real_src,
        )
        self.assertIn(
            'row["receipt_stage"] is not None and is_mission(row["question"])',
            cand_src,
        )
        # Prédicats de la vraie frontière de reprise (elif) :
        for marker in ('resume', 'row["receipt_stage"] is None', 'not row["attempts"]'):
            self.assertIn(marker, real_src)
            self.assertIn(marker, cand_src)
        # Ordre des branches conservé dans les deux sources :
        for src in (real_src, cand_src):
            first = src.index('receipt_stage"] is not None')
            second = src.index('receipt_stage"] is None')
            self.assertLess(first, second, "ordre des branches altéré")
        # Les états visés par la vraie écriture sont ceux du plan retourné :
        real_consts = {
            c.value
            for c in ast.walk(ast.parse(real_src))
            if isinstance(c, ast.Constant) and isinstance(c.value, str)
        }
        cand_consts = {
            c.value
            for c in ast.walk(ast.parse(cand_src))
            if isinstance(c, ast.Constant) and isinstance(c.value, str)
        }
        for status in ("done", "queued", "unknown"):
            # La vraie écriture nomme l'état dans son SQL (status='done'…).
            self.assertTrue(
                any(status in c for c in real_consts), f"état {status!r} absent du SQL réel"
            )
            self.assertIn(status, cand_consts)
        self.assertIn("quarantine_wait", real_src)

    def test_recouvrement_recover_pour_unknown_et_stopped(self):
        # Justifie le champ ``quarantine`` de la projection sur les états stockés.
        recover_src = self._function_source(CHAT_PY, "recover")
        self.assertIn("('unknown','stopped')", recover_src)
        self.assertIn("p0_missions.is_mission(row[\"question\"])", recover_src)
        self.assertIn("quarantine_wait", recover_src)

    def test_messages_de_refus_proviennent_des_sources_versionnees(self):
        chat_src = CHAT_PY.read_text(encoding="utf-8")
        p0_src = P0_MISSIONS_PY.read_text(encoding="utf-8")
        versioned = chat_src + p0_src
        for message in (
            "Accès refusé",
            "Messages natifs non concordants",
            "Citations archivées non concordantes",
            "Extrait archivé non concordant",
            "Reçu de mission incomplet ou incohérent",
            "Incohérence de révision",
            "Données P0 absentes.",
            "Manifeste archivé incohérent.",
            "Admission P0 non concordante.",
            "État terminal P0 non concordant.",
            "Identité P0 non concordante.",
            "Révision archivée incohérente.",
            "Révision différente de l'admission.",
            "Refus déterministe incohérent.",
            "Reçu P0 non concordant.",
            "Reçu P0 inattendu.",
            "Syntaxe : /mission <projet>[@<sha40>] <question>",
            "Projet ou question invalide.",
            "Le SHA doit comporter exactement 40 caractères hexadécimaux.",
        ):
            self.assertIn(message, versioned, f"message non versionné : {message}")

    def test_regex_et_bindings_identiques_a_p0_missions(self):
        self.assertEqual(cand.MISSION_RE.pattern, p0_missions.MISSION_RE.pattern)
        self.assertEqual(cand.HEX40_RE.pattern, p0_missions.HEX40_RE.pattern)
        self.assertEqual(
            cand.MUTATION_REQUEST_RE.pattern, p0_missions.MUTATION_REQUEST_RE.pattern
        )
        self.assertEqual(
            cand.ANALYTICAL_FRAME_RE.pattern, p0_missions.ANALYTICAL_FRAME_RE.pattern
        )
        self.assertEqual(cand.SAFE_NAME.pattern, p0_core.SAFE_NAME.pattern)
        sample = ("t" * 32, PROJECT, COMMIT, BODY)
        self.assertEqual(cand.mission_binding(*sample), p0_missions.mission_binding(*sample))
        for question in (
            QUESTION,
            "  " + QUESTION,
            "/missions demo x y",
            "/jalon M05",
            "",
            42,
        ):
            self.assertEqual(
                cand.is_mission(question), p0_missions.is_mission(question), question
            )
        for question in (BODY, "git push sur main", "Analyse : faut-il modifer ?"):
            self.assertEqual(
                cand.is_mutation_request(question),
                p0_missions.is_mutation_request(question),
                question,
            )

    def test_p0_store_absent_refuse_comme_un_magasin_reel_absent(self):
        # Vraie logique avec magasin réel absent :
        fx = self.make_mission_turn(store="missing")
        self.insert_turn(fx.row)
        proj = self.project(fx.row, fx.transcript, resume=False, p0_store=None)
        self.assertEqual(proj["state"], "interrupted")
        self.assertEqual(proj["detail"], "Reçu de mission incomplet ou incohérent")
        self.assertEqual(proj["cause"], "Données P0 absentes.")
        self.transcript = list(fx.transcript)
        real = self.run_real_reconcile(fx.tid, resume=False)
        self.assertEqual(real["status"], "unknown")
        self.assertEqual(real["quarantine"], [(fx.tid, fx.row["p0_task_id"])])


if __name__ == "__main__":
    unittest.main()
