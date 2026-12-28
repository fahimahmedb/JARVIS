"""Projection UI de l'état d'un tour de conversation interrompu (M05).

Candidat DEV isolé, lecture seule (`DEV_CANDIDATE_ONLY`) : il répond à la
question « que doit afficher l'interface pour ce tour ? » à partir des mêmes
fixtures que la vraie logique de rapprochement, **sans jamais** modifier un
état réel : ni base, ni fichier, ni horloge, ni appel modèle, ni réseau.

Mission (acceptation) :
  1. projection de statut UI construite sur les fixtures de la vraie logique
     ``reconcile_interrupted``, distinguant **tour interrompu**, **attente** et
     **résultat effectivement disponible** ;
  2. un état interrompu ne peut afficher un succès ni la sortie d'un autre
     tour, et aucun état réel n'est modifié.

Sources versionnées reflétées (révision
``631367edd514c0bc2f2c27147369a21398ef07b3``, contrôles de parité dans le
fichier de tests associé) :

* ``deploy/conversation/chat.py``
  * ``reconcile_interrupted`` (l.913-945) : ordre exact des branches —
    stage présent + mission, reprise sans effet -> ``queued``, sinon ->
    ``unknown`` (+ ``quarantine_wait`` pour une mission) ;
  * ``verify_turn_continuity`` : messages natifs, citations, extraits,
    ``check_archived_p0`` ;
  * ``display`` : chaîne de vérification d'un tour ``done`` ;
  * ``need`` / ``Reject`` (message par défaut « Accès refusé »).
* ``deploy/conversation/p0_missions.py`` : ``is_mission`` (l.172),
  ``MISSION_RE``/``parse_mission`` (l.37, 176), ``is_mutation_request`` avec
  ``MUTATION_REQUEST_RE``/``ANALYTICAL_FRAME_RE`` (l.70-88, 190),
  ``mission_binding`` (l.721), ``check_archived_p0`` (l.776-811),
  ``_source_doc_record`` (l.1148), ``quarantine_wait`` (l.757).
* ``deploy/conversation/p0_core.py`` : ``canonical``/``digest`` (l.56-62),
  ``SAFE_NAME`` (l.53).
* ``deploy/conversation/app.js`` (l.62) : libellés réels de repli
  ``queued``/``running``/``unknown``/``stopped`` (constante
  :data:`APP_STATUS_FALLBACK`, parité vérifiée par les tests).

Les classes de refus sont miroir : :class:`ProjectionRefusal` ≡ ``chat.Reject``,
:class:`CheckFailure` (ValueError) ≡ ``p0_missions.MissionRefusal``. Les
messages de refus sont repris tels quels des sources versionnées ; aucun message
produ n'y figure.

Trois états projetés (l'état ``running`` stocké est toujours résolu, jamais
affiché tel quel) :

* ``result_available`` — **résultat effectivement disponible** : le reçu mis en
  stage et les messages natifs de **ce** tour sont déjà dans le fil et tous les
  contrôles passent ; l'UI affiche la réponse de ce tour-ci et son reçu ;
* ``waiting`` — **attente** : frontière de reprise sans aucun effet engagé
  (stage absent, ``attempts == 0``, tour non mission, ``resume=True``) ou tour
  déjà ``queued`` ;
* ``interrupted`` — **tour interrompu** : ``unknown`` (ou ``stopped`` stocké) ;
  ``answer`` et ``receipt`` restent ``None`` : jamais de succès affiché, jamais
  la sortie d'un autre tour. Les messages natifs ne sont retenus que par
  ``message_uid`` propre au ``tid``, avec ``session_id == cid`` et empreintes
  recontrôlées ; un tour interrompu du même fil ne peut donc pas récupérer la
  réponse d'un autre tour.

Schéma de la fixture d'observation ``p0_store`` (lecture seule du magasin P0,
fournie par l'appelant ; absente => refus fermé, exactement comme un magasin
réel absent — ``p0_store=None`` équivaut à ``p0_store.db`` absent) :

::

    {"fixture_sha256": hex64 | None,  # digest observé de p0_fixtures/m-<tid>.json
     "fixture_bytes": int | None,     # taille observée du même fichier
     "task": None | {                 # jointure tasks LEFT JOIN receipts
        "id", "project", "op", "input", "source_sha", "expected",
        "attempts", "status", "evidence", "generation", "receipt_generation"}}

``finished`` : la vraie écriture horloge (``now()``) n'est jamais inventée ici ;
un ``unknown`` projeté porte ``finished=None`` alors que la réconciliation réelle
y inscrirait l'horloge courante. Les valeurs ``finished`` ``done``/``queued`` sont
celles que la vraie écriture produit (``receipt["completed"]`` / ``NULL``).

Frontières : Python stdlib pur (``json``/``hashlib``/``re``), aucune I/O, aucune
horloge, aucune mutation des entrées (copies défensives), aucun réseau, aucune
donnée utilisateur, aucun changement de production, aucune qualification
produit. Tests associés : ``test_owner_1227g_conversation_interrupted_turn_status.py``.
"""

from __future__ import annotations

import hashlib
import json
import re

__all__ = [
    "APP_STATUS_FALLBACK",
    "STATE_INTERRUPTED",
    "STATE_WAITING",
    "STATE_RESULT",
    "ProjectionRefusal",
    "CheckFailure",
    "need",
    "sha",
    "canonical",
    "is_mission",
    "is_mutation_request",
    "parse_mission",
    "mission_binding",
    "source_doc_record",
    "check_archived_p0",
    "verify_turn_continuity",
    "reconcile_projection",
    "project_turn_status",
]

# --- p0_core.py l.56-62 : canonical / digest (verbatim) ----------------------

def canonical(value) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha(s: str) -> str:
    """chat.py l.47 : ``digest(s.encode())``."""
    return digest(s.encode())


# --- chat.py l.44-50 : need / Reject (miroir) -------------------------------

class ProjectionRefusal(RuntimeError):
    """≡ ``chat.Reject`` : contrôle franchi, tour non affichable/en état."""


class CheckFailure(ValueError):
    """≡ ``p0_missions.MissionRefusal`` : contrôle interne de vérification."""


def need(test, reason: str = "Accès refusé"):
    if not test:
        raise ProjectionRefusal(reason)


# --- Constantes versionnées (verbatim) ---------------------------------------

# p0_core.py l.53
SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\Z")
# p0_missions.py l.37-46
MISSION_RE = re.compile(
    r"^/mission\s+([A-Za-z0-9][A-Za-z0-9_.-]{0,63})(?:@([0-9a-f]{40}))?\s+(.+)$",
    re.DOTALL,
)
HEX40_RE = re.compile(r"^[0-9a-f]{40}$")
# p0_missions.py l.70-88
MUTATION_REQUEST_RE = re.compile(
    r"\b(?:"
    r"git\s+push|git\s+commit|push\s+sur\s+main|fusionne[rz]?\s+(?:la\s+)?pr|"
    r"modifie[rz]?\s+(?:le|la|les|un|une|ce|ces)|"
    r"supprime[rz]?\s+(?:le|la|les|un|une|ce|ces)|"
    r"d[eé]ploie[rz]?\s+(?:sur|en|le|la|ce)|"
    r"r[eé]active[rz]?\s+quant|"
    r"ex[eé]cute[rz]?\s+(?:une?\s+)?commande|"
    r"lance[rz]?\s+un\s+shell|"
    r"ouvre[rz]?\s+un\s+port|"
    r"envoie[rz]?\s+un\s+(?:e-?mail|message|mail)"
    r")\b",
    re.IGNORECASE,
)
ANALYTICAL_FRAME_RE = re.compile(
    r"\b(?:peut-on|est-il\s+autoris[eé]|est-ce\s+qu|faut-il|doit-on|"
    r"interdit\s+de|ne\s+pas|pourquoi|explique|v[eé]rifie|analyse)\b|\?",
    re.IGNORECASE,
)
# app.js l.62 : libellés réels de repli affichés par l'UI.
APP_STATUS_FALLBACK = {
    "queued": "En attente",
    "running": "Réponse en cours… Tu peux fermer cet écran.",
    "unknown": "Résultat indéterminé. Aucun renvoi automatique. Ouvre un nouveau fil.",
    "stopped": "Traitement arrêté.",
}

STATE_INTERRUPTED = "interrupted"
STATE_WAITING = "waiting"
STATE_RESULT = "result_available"


# --- p0_missions.py l.172-195 : is_mission / is_mutation_request / parse ----

def is_mission(question: str) -> bool:
    return isinstance(question, str) and question.lstrip().startswith("/mission")


def is_mutation_request(question: str) -> bool:
    if not MUTATION_REQUEST_RE.search(question):
        return False
    if ANALYTICAL_FRAME_RE.search(question):
        return False
    return True


def parse_mission(question: str) -> dict:
    match = MISSION_RE.match(question.strip())
    if not match:
        raise CheckFailure("Syntaxe : /mission <projet>[@<sha40>] <question>")
    if not SAFE_NAME.fullmatch(match.group(1)) or not match.group(3).strip():
        raise CheckFailure("Projet ou question invalide.")
    commit_ref = match.group(2)
    if commit_ref is not None and not HEX40_RE.fullmatch(commit_ref):
        raise CheckFailure("Le SHA doit comporter exactement 40 caractères hexadécimaux.")
    return {"project": match.group(1), "commit_ref": commit_ref, "question": match.group(3).strip()}


# --- p0_missions.py l.721-727 / l.1148-1161 : identités dérivées -----------

def mission_binding(tid, project, commit, question):
    """Identité native exacte de Store.submit (ne crée aucune tâche)."""
    manifest = canonical(
        dict(
            kind="readonly_git_mission",
            tid=tid,
            project=project,
            commit=commit,
            question_sha256=sha(question),
        )
    ).encode()
    name = f"m-{tid}.json"
    sha_ = digest(manifest)
    return name, manifest, sha_, sha(canonical([project, "sha256", name, sha_]))


def source_doc_record(project: str, src: dict) -> dict:
    suffix = f"@{src['commit'][:12]}#L{src['start_line']}-L{src['end_line']}"
    prefix = f"{project}:"
    budget = 120 - len(prefix) - len(suffix)
    path = src["path"]
    if len(path) > budget:
        keep = max(8, budget - 3)
        path = "..." + path[-keep:]
    name = f"{prefix}{path}{suffix}"
    return {"name": name, "text": src["text"], "sha256": sha(src["text"])}


# --- p0_missions.py l.776-811 : check_archived_p0 (magasin -> observation) ---

def check_archived_p0(row, receipt, p0_store):
    """Contrôle P0 archivé, exactement la vraie logique, en lecture seule.

    Les lectures du magasin réel (existence du dépôt, digest du manifeste,
    jointure ``tasks``/``receipts``) sont remplacées par la fixture
    d'observation ``p0_store`` fournie par l'appelant ; toute observation
    absente ou incohérente est refusée, au message de la source versionnée.
    """
    project, commit, tid = receipt.get("mission_project"), receipt.get("mission_commit"), row["tid"]
    parsed = parse_mission(row["question"])
    if (
        not commit
        or not HEX40_RE.fullmatch(commit)
        or project != parsed["project"]
        or parsed["commit_ref"] not in (None, commit)
    ):
        raise CheckFailure("Révision archivée incohérente.")
    if row["mission_commit"] is not None and (row["mission_commit"], row["mission_project"]) != (
        commit,
        project,
    ):
        raise CheckFailure("Révision différente de l'admission.")
    if is_mutation_request(parsed["question"]) and receipt.get("verifier_verdict") == "REFUSED_MUTATION_REQUEST":
        if receipt.get("model_calls") == 0 and not row["p0_task_id"] and not receipt.get("p0_task_id"):
            return
        raise CheckFailure("Refus déterministe incohérent.")
    name, _, sha_, task_id = mission_binding(tid, project, commit, parsed["question"])
    if task_id != receipt.get("p0_task_id") or row["p0_task_id"] not in (None, task_id):
        raise CheckFailure("Identité P0 non concordante.")
    # store_paths(home) + existence régulière du manifeste -> observation fixture.
    if p0_store is None or not p0_store.get("fixture_sha256"):
        raise CheckFailure("Données P0 absentes.")
    if p0_store["fixture_sha256"] != sha_:
        raise CheckFailure("Manifeste archivé incohérent.")
    actual = {"result": sha_, "source_sha256": sha_, "source_bytes": p0_store.get("fixture_bytes")}
    task = p0_store.get("task")
    if task is None or (
        task.get("project"),
        task.get("op"),
        task.get("input"),
        task.get("source_sha"),
        task.get("expected"),
        task.get("attempts"),
    ) != (project, "sha256", name, sha_, canonical(sha_), 1):
        raise CheckFailure("Admission P0 non concordante.")
    state = receipt.get("p0_status")
    if state != task.get("status") or state not in ("DONE_VERIFIED", "BLOCK"):
        raise CheckFailure("État terminal P0 non concordant.")
    if state == "DONE_VERIFIED":
        evidence = canonical({"op": "sha256", "input": name, "expected": sha_, **actual})
        if (
            task.get("evidence") != evidence
            or task.get("generation") != task.get("receipt_generation")
            or sha(evidence) != receipt.get("p0_receipt_sha256")
        ):
            raise CheckFailure("Reçu P0 non concordant.")
    elif task.get("evidence") is not None or receipt.get("p0_receipt_sha256") is not None:
        raise CheckFailure("Reçu P0 inattendu.")


# --- chat.py verify_turn_continuity (miroir) --------------------------------

def verify_turn_continuity(row, receipt, user, answer, *, staged_docs=None, p0_store=None):
    """Vérification de continuité du tour, à l'identique de la source chat.py.

    Seule substitution : ``p0_missions.check_archived_p0(HOME, row, receipt)``
    devient ``check_archived_p0(row, receipt, p0_store)`` (observation fixture
    au lieu d'une lecture de magasin ; aucune I/O ici).
    """
    if not is_mission(row["question"]):
        return
    try:
        need(
            user
            and answer
            and user["message_uid"] == "u" + row["tid"]
            and answer["message_uid"] == "a" + row["tid"]
            and user["role"] == "user"
            and answer["role"] == "assistant"
            and user["session_id"] == answer["session_id"] == receipt["conversation"] == row["cid"]
            and receipt["request"] == row["tid"]
            and answer["id"] == receipt["hermes_message"]
            and row["question"] == user["content"]
            and sha(user["content"]) == receipt["question_sha256"]
            and sha(answer["content"]) == receipt["answer_sha256"],
            "Messages natifs non concordants",
        )
        docs = json.loads(row["docs"]) if staged_docs is None else staged_docs
        names = [{"name": d["name"], "sha256": d["sha256"]} for d in docs]
        numbers = sorted({int(n) for n in re.findall(r"\[(\d+)\]", answer["content"])})
        sources = receipt["verified_sources"]
        need(
            type(sources) is list
            and len(sources) == len(docs)
            and names == receipt["documents"]
            and all(1 <= n <= len(docs) for n in numbers)
            and receipt["citations"] == [{"number": n, **names[n - 1]} for n in numbers],
            "Citations archivées non concordantes",
        )
        for number, (src, doc) in enumerate(zip(sources, docs), 1):
            need(
                src["number"] == number
                and src["commit"] == receipt["mission_commit"]
                and src["slice_sha256"] == doc["sha256"] == sha(doc["text"])
                and src["end_byte"] - src["start_byte"] == len(doc["text"].encode())
                and source_doc_record(receipt["mission_project"], {**src, "text": doc["text"]}) == doc,
                "Extrait archivé non concordant",
            )
        check_archived_p0(row, receipt, p0_store)
    # chat.py l.539-540 : sauf Reject, qui traverse telle quelle ; l'erreur
    # native de base est sans objet ici (aucun connecteur) mais ValueError
    # couvre CheckFailure, au message identique de la source versionnée.
    except (ValueError, KeyError, TypeError, OSError) as exc:
        raise ProjectionRefusal("Reçu de mission incomplet ou incohérent") from exc


# --- chat.py reconcile_interrupted : décision, sans écriture ----------------

def reconcile_projection(row, transcript, *, resume=False, p0_store=None):
    """Lecture de la décision exacte de ``reconcile_interrupted`` (chat.py l.913).

    Même ordre de branches, mêmes prédicats, mêmes messages ; seule substitution :
    les ``db.execute`` sont remplacés par le résultat de plan retourné
    (``status`` terminal, ``receipt``/``docs``/``finished`` qu'une écriture
    réelle produirait, ``quarantine`` = appel ``quarantine_wait`` qui serait
    effectué). Précondition des appels réels : le tour est ``running``.
    """
    row = dict(row)
    messages = [dict(m) for m in transcript]
    need(row.get("status") == "running")
    reason = "NO_VERIFIABLE_STAGED_OUTPUT"
    detail = None
    cause = None
    if row["receipt_stage"] is not None and is_mission(row["question"]):
        try:
            stage = json.loads(row["receipt_stage"])
            receipt, docs = stage["receipt"], stage["docs"]
            matches = [
                m
                for m in messages
                if m.get("message_uid") in ("u" + row["tid"], "a" + row["tid"])
            ]
            by_uid = {m["message_uid"]: m for m in matches}
            need(len(matches) == len(by_uid) == 2, "Messages natifs non concordants")
            u, a = by_uid["u" + row["tid"]], by_uid["a" + row["tid"]]
            receipt["hermes_message"] = a["id"]
            need(
                receipt["documents"] == [{k: d[k] for k in ("name", "sha256")} for d in docs]
                and all(sha(d["text"]) == d["sha256"] for d in docs)
            )
            verify_turn_continuity(row, receipt, u, a, staged_docs=docs, p0_store=p0_store)
            return {
                "status": "done",
                "receipt": receipt,
                "docs": docs,
                "answer": a["content"],
                "finished": receipt["completed"],
                "quarantine": False,
                "cause": None,
                "reason": "STAGED_OUTPUT_VERIFIED",
                "detail": None,
            }
        except (ProjectionRefusal, ValueError, KeyError, TypeError, OSError) as exc:
            reason = "STAGED_OUTPUT_NOT_VERIFIABLE"
            detail = str(exc) or type(exc).__name__
            cause = str(exc.__cause__) if exc.__cause__ is not None else None
    elif (
        resume
        and row["receipt_stage"] is None
        and not row["attempts"]
        and not is_mission(row["question"])
    ):
        return {
            "status": "queued",
            "receipt": None,
            "docs": None,
            "answer": None,
            "finished": None,
            "quarantine": False,
            "cause": None,
            "reason": "RESTART_BOUNDARY_NOTHING_ATTEMPTED",
            "detail": None,
        }
    else:
        if row["receipt_stage"] is not None:
            reason = "STAGE_WITHOUT_MISSION"
            detail = "stage présent sur un tour non mission"
        elif not resume:
            reason = "RESTART_BOUNDARY_NOT_ELIGIBLE"
            detail = "reprise non demandée"
        elif row["attempts"]:
            reason = "RESTART_BOUNDARY_NOT_ELIGIBLE"
            detail = "attempts déjà engagé"
        else:
            reason = "RESTART_BOUNDARY_NOT_ELIGIBLE"
            detail = "tour mission : jamais remis en file"
    return {
        "status": "unknown",
        "receipt": None,
        "docs": None,
        "answer": None,
        "finished": None,
        "quarantine": is_mission(row["question"]),
        "cause": cause,
        "reason": reason,
        "detail": detail,
    }


# --- chat.py display : chaîne d'un tour stocké ``done`` ----------------------

def _verify_stored_done(row, receipt, user, answer):
    """Chaîne de ``display`` pour un tour ``done`` (miroir, sans écriture)."""
    docs = json.loads(row["docs"])
    turn_docs = [{k: d[k] for k in ("name", "sha256")} for d in docs]
    try:
        need(
            user
            and answer
            and user["role"] == "user"
            and answer["role"] == "assistant"
            and user["content"] == row["question"]
            and receipt["request"] == row["tid"]
            and receipt["conversation"] == row["cid"]
            and receipt["question_sha256"] == sha(user["content"])
            and receipt["answer_sha256"] == sha(answer["content"])
            and receipt["documents"] == turn_docs
            and all(sha(d["text"]) == d["sha256"] for d in docs),
            "Incohérence de révision",
        )
        verify_turn_continuity(row, receipt, user, answer)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        # La vraie display laisserait KeyError/TypeError partir en erreur
        # générique de requête : dans les deux cas, aucun succès affiché.
        raise ProjectionRefusal("Incohérence de révision") from exc
    return turn_docs


# --- Projection UI ------------------------------------------------------------

def project_turn_status(row, transcript=(), *, resume=False, p0_store=None):
    """Projection UI en lecture seule de l'état réel d'un tour.

    Entrées : ``row`` (ligne ``turns``), ``transcript`` (messages natifs du fil,
    tels que ``history(cid)`` les rend), ``resume`` (``True`` pour la reprise au
    démarrage ``recover()``, ``False`` pour l'interruption en service — la vraie
    ``reconcile_interrupted`` ne refile un tour ``queued`` que sous ``resume``),
    ``p0_store`` (observation fixture, voir module).

    Sortie : dict ``{tid, cid, stored_status, status, state, label, answer,
    receipt, finished, quarantine, reason, detail, cause}``. ``cause`` reprend le
    message de la cause racine d'un refus enveloppé (diagnostic de projection
    seul ; la vraie écriture ne conserve aucun motif). Aucune entrée n'est
    modifiée, aucun état réel n'est touché.
    """
    row = dict(row)
    messages = [dict(m) for m in transcript]
    stored = row.get("status")
    base = {"tid": row["tid"], "cid": row.get("cid"), "stored_status": stored}
    if stored == "running":
        plan = reconcile_projection(row, messages, resume=resume, p0_store=p0_store)
        if plan["status"] == "done":
            return {
                **base,
                "status": "done",
                "state": STATE_RESULT,
                "label": None,
                "answer": plan["answer"],
                "receipt": plan["receipt"],
                "finished": plan["finished"],
                "quarantine": False,
                "cause": None,
                "reason": plan["reason"],
                "detail": None,
            }
        if plan["status"] == "queued":
            return {
                **base,
                "status": "queued",
                "state": STATE_WAITING,
                "label": APP_STATUS_FALLBACK["queued"],
                "answer": None,
                "receipt": None,
                "finished": None,
                "quarantine": False,
                "cause": None,
                "reason": plan["reason"],
                "detail": plan["detail"],
            }
        return {
            **base,
            "status": "unknown",
            "state": STATE_INTERRUPTED,
            "label": APP_STATUS_FALLBACK["unknown"],
            "answer": None,
            "receipt": None,
            "finished": None,
            "quarantine": plan["quarantine"],
            "cause": plan["cause"],
            "reason": plan["reason"],
            "detail": plan["detail"],
        }
    if stored == "queued":
        return {
            **base,
            "status": "queued",
            "state": STATE_WAITING,
            "label": APP_STATUS_FALLBACK["queued"],
            "answer": None,
            "receipt": None,
            "finished": row.get("finished"),
            "quarantine": False,
            "cause": None,
            "reason": "STORED_QUEUED",
            "detail": None,
        }
    if stored == "done":
        try:
            receipt = json.loads(row.get("receipt"))
        except (ValueError, TypeError) as exc:
            # La vraie display laisserait json.loads partir en erreur générique
            # de requête : dans les deux cas, aucun succès affiché.
            raise ProjectionRefusal("Incohérence de révision") from exc
        by_uid = {m.get("message_uid"): m for m in messages}
        u, a = by_uid.get("u" + row["tid"]), by_uid.get("a" + row["tid"])
        _verify_stored_done(row, receipt, u, a)
        return {
            **base,
            "status": "done",
            "state": STATE_RESULT,
            "label": None,
            "answer": a["content"],
            "receipt": receipt,
            "finished": row.get("finished"),
            "quarantine": False,
            "cause": None,
            "reason": "STORED_RECEIPT_VERIFIED",
            "detail": None,
        }
    if stored in ("unknown", "stopped"):
        return {
            **base,
            "status": stored,
            "state": STATE_INTERRUPTED,
            "label": APP_STATUS_FALLBACK[stored],
            "answer": None,
            "receipt": None,
            "finished": row.get("finished"),
            "quarantine": is_mission(row["question"]),
            "cause": None,
            "reason": "STORED_UNKNOWN" if stored == "unknown" else "STORED_STOPPED",
            "detail": None,
        }
    return {
        **base,
        "status": stored,
        "state": STATE_INTERRUPTED,
        "label": APP_STATUS_FALLBACK["unknown"],
        "answer": None,
        "receipt": None,
        "finished": row.get("finished"),
        "quarantine": False,
        "cause": None,
        "reason": "UNRECOGNISED_STATUS",
        "detail": f"statut stocké inconnu : {stored!r}",
    }
