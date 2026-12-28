"""Contrat d'atomicité d'activation des leçons — candidat M02 (isolé, DEV).

Ce module est un *adaptateur candidat* réutilisable : il n'implémente pas une
seconde sémantique, il réutilise les primitives réelles de
``deploy/conversation/learning.py`` (``SCHEMA``, ``digest``, ``parse``,
``fit``, ``run`` et ``apply``) et ajoute la frontière transactionnelle du
contrat ``lessons`` de ``learning.apply``. Il ne modifie aucune source réelle,
n'appelle aucun modèle, n'ouvre aucun réseau et n'écrit aucun état de produit.

Contrat garanti (fixture SQLite temporaire, autocommît contrôlé) :

* ``activate`` s'exécute dans une transaction unique et laisse **exactement une
  ligne active par (epoch, name)**, renforcée par l'index partiel réel
  ``current_formula`` ;
* rejouer une soumission de même ``tid`` avec la même identité
  source/exemples est un no-op idempotent ; même ``tid`` avec une source ou des
  exemples différents est un ``TID_CONFLICT`` : pas de second INSERT, pas de
  succès ;
* ``retire`` ne bascule que le ``tid`` adressé, préserve la ligne historique et
  toute son empreinte (source, exemples, digest) ; un retrait d'une autre
  époque, d'un autre nom ou d'une version déjà retirée est refusé ;
* ``calculate`` est attaché au ``tid`` et au ``digest`` de la version active et
  refuse une version retirée, un inconnu ou un digest altéré ;
* toute erreur survenue entre la validation et le commit remonte la transaction
  (ROLLBACK) : ni l'état actif ni l'historique ne changent ;
* ``apply_atomic`` exécute le vrai ``learning.apply`` sous la même transaction,
  avec conversion des refus en ``LessonRefusal``.

Portée : candidat DEV isolé. Aucune prétention de déploiement, de production ni
de qualification produit. SQLSTATE lisible : ``code`` transporté par
``LessonRefusal`` (23505 équivalent -> ``TID_CONFLICT`` / ``NAME_CONFLICT``).
"""

from __future__ import annotations

import contextlib
import json
import re
import sqlite3
import sys
from pathlib import Path

CONVERSATION = Path(__file__).resolve().parents[2] / "deploy" / "conversation"
LEARNING_SOURCE = "deploy/conversation/learning.py"

# Concordance d'interface vérifiée par les tests : chat.valid_id exige
# 32 caractères hexadécimaux minuscules, learning.apply exige
# [a-z][a-z0-9_]{0,23} pour le nom.
TID_RE = re.compile(r"[a-f0-9]{32}\Z")
NAME_RE = re.compile(r"[a-z][a-z0-9_]{0,23}\Z")
MAX_SOURCE = 100
MAX_ARGUMENTS = 25
MAX_NUMBER = 1000000
MAX_ACTIVE_PER_EPOCH = 24
SAVEPOINT = "lesson_activation_atomic"

_learning = None


def learning_module():
    """Reuse the real learning module (read-only) instead of a local copy."""
    global _learning
    if _learning is None:
        if str(CONVERSATION) not in sys.path:
            sys.path.insert(0, str(CONVERSATION))
        import learning as _real_learning  # noqa: PLC0415 - lazy, read-only

        _learning = _real_learning
    return _learning


class LessonRefusal(Exception):
    """A refused state transition. Never a success and never a silent no-op."""

    def __init__(self, code, detail=""):
        self.code = code
        self.detail = detail
        super().__init__(f"{code}: {detail}" if detail else code)


def _integrity_code(exc):
    message = str(exc)
    if "lessons.epoch" in message and "lessons.tid" in message:
        return "TID_CONFLICT"
    if "current_formula" in message:
        return "NAME_CONFLICT"
    if "lessons.tid" in message or "UNIQUE constraint failed: lessons.tid" in message:
        return "TID_CONFLICT"
    if "PRIMARY KEY" in message:
        return "TID_CONFLICT"
    return "IDENTITY_CONFLICT"


@contextlib.contextmanager
def transaction(db):
    """One transaction: COMMIT/RELEASE on success, full rollback on any error.

    When the caller already owns a transaction (chat.tx pattern) a SAVEPOINT is
    used so the refusal never silently commits, and never clobbers the caller's
    own earlier writes either.
    """
    owned = not db.in_transaction
    if owned:
        db.execute("BEGIN IMMEDIATE")
    else:
        db.execute(f"SAVEPOINT {SAVEPOINT}")
    try:
        yield
    except BaseException as exc:
        if owned:
            db.rollback()
        else:
            db.execute(f"ROLLBACK TO {SAVEPOINT}")
            db.execute(f"RELEASE {SAVEPOINT}")
        if isinstance(exc, sqlite3.IntegrityError):
            raise LessonRefusal(_integrity_code(exc), str(exc)) from exc
        raise
    else:
        if owned:
            db.commit()
        else:
            db.execute(f"RELEASE {SAVEPOINT}")


def _check_identity(epoch, name, tid, source, examples):
    if type(epoch) is not int or epoch < 0:
        raise LessonRefusal("VALIDATION_FAILED", "epoch")
    if not isinstance(name, str) or not NAME_RE.fullmatch(name):
        raise LessonRefusal("VALIDATION_FAILED", "name")
    if not isinstance(tid, str) or not TID_RE.fullmatch(tid):
        raise LessonRefusal("VALIDATION_FAILED", "tid")
    if not isinstance(source, str) or not source or len(source) > MAX_SOURCE:
        raise LessonRefusal("VALIDATION_FAILED", "source")
    try:
        rows = json.loads(examples)
    except (TypeError, ValueError) as exc:
        raise LessonRefusal("VALIDATION_FAILED", "examples") from exc
    if (
        not isinstance(rows, list)
        or len(rows) != 2
        or any(not isinstance(side, list) for side in rows)
    ):
        raise LessonRefusal("VALIDATION_FAILED", "examples")


def _learned_identity(question):
    """Mirror learning.apply's /apprendre parsing with its own primitives.

    Returns (name, source, examples) or None when the request is not a valid
    /apprendre (then learning.apply itself owns the refusal message).
    """
    learning = learning_module()
    try:
        parts = question.split()
        if len(parts) < 2 or parts[0] != "/apprendre":
            return None
        name, rest = parts[1], parts[2:]
        if len(rest) > MAX_ARGUMENTS or rest.count("|") != 1:
            return None
        separator = rest.index("|")
        if separator < 4 or len(rest) - separator - 1 < 2:
            return None
        train = learning.parse(rest[:separator])
        source = learning.fit(train)
        test = learning.parse(rest[separator + 1 :])
        return name, source, json.dumps([train, test])
    except (ValueError, SyntaxError, IndexError):
        return None


class LessonContract:
    """Transactional view over the real lessons table."""

    def __init__(self, db):
        self.db = db

    # -- reads ---------------------------------------------------------
    def rows(self, epoch=None, name=None):
        sql = "SELECT epoch,name,tid,source,examples,digest,active FROM lessons"
        clause, params = [], []
        if epoch is not None:
            clause.append("epoch=?")
            params.append(epoch)
        if name is not None:
            clause.append("name=?")
            params.append(name)
        if clause:
            sql += " WHERE " + " AND ".join(clause)
        sql += " ORDER BY epoch,name,tid"
        return [dict(r) for r in self.db.execute(sql, params).fetchall()]

    def active(self, epoch, name):
        row = self.db.execute(
            "SELECT epoch,name,tid,source,examples,digest,active FROM lessons"
            " WHERE epoch=? AND name=? AND active=1",
            (epoch, name),
        ).fetchone()
        return dict(row) if row else None

    def active_count(self, epoch, name):
        return self.db.execute(
            "SELECT count(*) FROM lessons WHERE epoch=? AND name=? AND active=1",
            (epoch, name),
        ).fetchone()[0]

    def by_tid(self, tid):
        row = self.db.execute(
            "SELECT epoch,name,tid,source,examples,digest,active FROM lessons"
            " WHERE tid=?",
            (tid,),
        ).fetchone()
        return dict(row) if row else None

    # -- write: activation --------------------------------------------
    def activate(
        self,
        epoch,
        name,
        tid,
        source,
        examples,
        declared_name=None,
        declared_digest=None,
        post_validate=None,
    ):
        """Create exactly one active version, atomically.

        Idempotent for an identical (epoch, name, tid, source, examples)
        identity; CONFLICT for a reused tid with a different identity. Any
        error between validation and commit rolls the whole transaction back.
        """
        _check_identity(epoch, name, tid, source, examples)
        learning = learning_module()
        digest = learning.digest(source, examples)
        if declared_digest is not None and declared_digest != digest:
            raise LessonRefusal("ALTERED_DIGEST", "digest ne correspond pas à la source")
        if declared_name is not None and declared_name != name:
            raise LessonRefusal("PROMOTE_NAME_MISMATCH", f"{declared_name} != {name}")
        with transaction(self.db):
            existing = self.by_tid(tid)
            if existing is not None:
                identical = (
                    existing["epoch"] == epoch
                    and existing["name"] == name
                    and existing["source"] == source
                    and existing["examples"] == examples
                    and existing["digest"] == digest
                )
                if identical:
                    return {
                        "status": "IDEMPOTENT_REPLAY",
                        "tid": tid,
                        "digest": digest,
                        "active": bool(existing["active"]),
                    }
                raise LessonRefusal(
                    "TID_CONFLICT", "tid réutilisé avec une identité différente"
                )
            current = self.active(epoch, name)
            if current is not None:
                raise LessonRefusal(
                    "NAME_CONFLICT", "une version est déjà active pour ce nom"
                )
            if (
                self.db.execute(
                    "SELECT count(*) FROM lessons WHERE epoch=? AND active=1",
                    (epoch,),
                ).fetchone()[0]
                >= MAX_ACTIVE_PER_EPOCH
            ):
                raise LessonRefusal("QUOTA_ACTIVE", str(MAX_ACTIVE_PER_EPOCH))
            self.db.execute(
                "INSERT INTO lessons VALUES(?,?,?,?,?,?,1)",
                (epoch, name, tid, source, examples, digest),
            )
            if post_validate is not None:
                post_validate()
            if self.active_count(epoch, name) != 1:
                raise LessonRefusal("ATOMICITY_BROKEN", "une seule ligne active attendue")
        return {
            "status": "ACTIVATED",
            "tid": tid,
            "digest": digest,
            "active": True,
        }

    # -- write: retirement --------------------------------------------
    def retire(self, epoch, name, tid):
        """Deactivate exactly this version; the historical evidence stays."""
        row = self.by_tid(tid)
        if row is None:
            raise LessonRefusal("UNKNOWN_VERSION", tid)
        if row["epoch"] != epoch:
            raise LessonRefusal(
                "FOREIGN_EPOCH", f"version de l'époque {row['epoch']}"
            )
        if row["name"] != name:
            raise LessonRefusal("NAME_MISMATCH", row["name"])
        if not row["active"]:
            raise LessonRefusal("VERSION_NOT_ACTIVE", tid)
        with transaction(self.db):
            cursor = self.db.execute(
                "UPDATE lessons SET active=0 WHERE tid=? AND epoch=? AND name=?"
                " AND active=1",
                (tid, epoch, name),
            )
            if cursor.rowcount != 1:
                raise LessonRefusal("RETIRE_FAILED", str(cursor.rowcount))
            kept = self.by_tid(tid)
            if (
                kept is None
                or kept["active"]
                or kept["source"] != row["source"]
                or kept["examples"] != row["examples"]
                or kept["digest"] != row["digest"]
                or self.active_count(epoch, name) != 0
            ):
                raise LessonRefusal("EVIDENCE_LOST", tid)
        return {"status": "RETIRED", "tid": tid, "digest": row["digest"]}

    # -- read: calculation --------------------------------------------
    def calculate(self, epoch, name, x, y):
        """Evaluate the active version, bound to its tid and digest."""
        learning = learning_module()
        if type(x) is not int or type(y) is not int:
            raise LessonRefusal("VALIDATION_FAILED", "operands")
        if abs(x) > MAX_NUMBER or abs(y) > MAX_NUMBER:
            raise LessonRefusal("VALIDATION_FAILED", "operands")
        current = self.active(epoch, name)
        if current is None:
            if self.db.execute(
                "SELECT 1 FROM lessons WHERE epoch=? AND name=? LIMIT 1",
                (epoch, name),
            ).fetchone():
                raise LessonRefusal("RETIRED_VERSION", name)
            raise LessonRefusal("UNKNOWN_LESSON", name)
        if learning.digest(current["source"], current["examples"]) != current["digest"]:
            raise LessonRefusal("ALTERED_DIGEST", current["tid"])
        return {
            "status": "CALCULATED",
            "value": learning.run(current["source"], x, y),
            "tid": current["tid"],
            "digest": current["digest"],
        }

    # -- integration: the real learning.apply, atomically ---------------
    def apply_atomic(self, row):
        """Run the real learning.apply for one admitted turn, one transaction.

        The identity pre-check implements idempotence and tid CONFLICT, which
        the real function expresses only as a raw UNIQUE violation; everything
        else (parsing, fitting, refusal texts) stays owned by learning.apply.
        """
        question = row.get("question") if isinstance(row, dict) else None
        if not isinstance(question, str):
            raise LessonRefusal("VALIDATION_FAILED", "question")
        tid = row.get("tid")
        epoch = row.get("epoch")
        if question.split(maxsplit=1)[0] in ("/apprendre", "/retirer"):
            if type(epoch) is not int or not isinstance(tid, str) or not TID_RE.fullmatch(tid):
                raise LessonRefusal("VALIDATION_FAILED", "tid/epoch")
        with transaction(self.db):
            if question.split(maxsplit=1)[0] == "/apprendre":
                identity = _learned_identity(question)
                if identity is not None:
                    name, source, examples = identity
                    existing = self.by_tid(tid)
                    if existing is not None:
                        if (
                            existing["epoch"] == epoch
                            and existing["name"] == name
                            and existing["source"] == source
                            and existing["examples"] == examples
                        ):
                            return (
                                "Soumission déjà admise. Aucun changement.",
                                {
                                    "operation": "/apprendre",
                                    "status": "IDEMPOTENT_REPLAY",
                                    "model": None,
                                    "model_calls": 0,
                                    "model_evidence": "local_arithmetic",
                                    "program": existing["digest"],
                                    "lesson": tid,
                                },
                            )
                        raise LessonRefusal(
                            "TID_CONFLICT", "tid réutilisé avec une identité différente"
                        )
            learning = learning_module()
            return learning.apply(self.db, row)


def open_fixture(path):
    """Fresh isolated fixture: real schema, no production data."""
    learning = learning_module()
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA synchronous=FULL")
    db.executescript(learning.SCHEMA)
    return db
