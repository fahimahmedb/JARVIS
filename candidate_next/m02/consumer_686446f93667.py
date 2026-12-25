"""Adaptateur consommateur M02 du recu local verifie B20-M02-FACTS (fixture pure).

Lot DEV isole et reversible (DEV_CANDIDATE_ONLY). Ce module est purement
calculatoire : aucune E/S, aucun reseau, aucun processus, aucune importation du
runtime JARVIS, aucun changement de runtime partage. Il ne reprend pas la tache
locale precedente (``do_not_replay_local``) et ne revendique aucune qualification
produit/native (``product_qualified`` reste False).

Tracabilite de l'acceptation (controller/evidence/t95791763472911-m02-ba-5e9c3705081b/
negative.json) :

* PRODUCT:F03 -- « Faux recu refuse, action utile poursuivie une fois,
  separation avis/effet ; comparaison au temoin a enveloppe constante ».
  ``verify_receipt`` (avis) est pur et refuse tout recu falsifie ;
  ``FixtureConsumer.consume`` (effet) n'enregistre l'action utile qu'une seule
  fois, y compris apres une tentative de faux recu, et ``compare_with_witness``
  compare au temoin a enveloppe constante (meme forme, meme longueur canonique).
* Ecart consommateur BA : M02 consomme ici le recu local deja verifie de
  B20-M02-FACTS en preservant le digest d'evidence d'origine, le perimetre
  projet/droits, l'UNKNOWN explicite et une relecture idempotente.
* Holdout : M06 reste en attente, aucun rejeu t2 ; l'ACL courante, l'arbre
  consommateur courant et le consommateur de recu natif restent non resolus et
  non revendiques (UNKNOWN explicite).

Aucune qualification produit/native n'est produite par ce module : il livre un
candidat DEV isole, consomme localement un recu fixture deja verifie.
"""

from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

# --- Perimetre fige du lot (fige avant observation) -------------------------
TASK_ID = "B20-M02-FACTS"
CONSUMER_ROLE = "M02"
PROJECT = "JARVIS"
RIGHTS: Tuple[str, ...] = ("local-fixture-read",)
EVIDENCE_SHA256 = "bad4df0098cfa6807b26474337b2f9a835a3ce450aa8f2d15f41a0585066cd86"
PROOF_LIBRARY_ID = "libfile_e0912f536a208191a6096527376a3abd"
PROOF_SCOPE = "11/11 local facts/source/tool reference shared B06/B20; no runtime effect"
BASE_SHA = "61ce3728c34bafa7499c798ceb2b5c31b3e5e39d"
SOURCE_REPO = "fahimahmedb/JARVIS"
ACK_RECEIVED = "PENDING"
ACK_LOCAL = "LOCAL_FIXTURE_ONLY"
SCOPE_STATE_RECEIVED = "DONE_LOCAL_REFERENCE"
STATE_RECEIVED = "LOCAL_HANDOFF_RECEIVED"

ROW_LEARNING_PATH = "deploy/conversation/learning.py"
ROW_WORKSHOP_PATH = "deploy/conversation/workshop.py"

ROW_LEARNING = {
    "blob_sha": "6f1a0c52bc6782f54fb088f2f352e26feae76cc3",
    "consumer_exact": "M02 verified packet and M04 Atelier",
    "limitation": (
        "historical t2 source inspected; no patch or active runtime claim. "
        "Resolve current consumer tree and ownership; V3 correction and native iOS remain separate."
    ),
    "line_range": [104, 291],
    "mapping": (
        "Existing archived claims/verified_packet source provenance; V3 current-source ACL correction "
        "separate. Mark explicit, contradiction and freshness acceptance."
    ),
    "path": ROW_LEARNING_PATH,
    "source_commit": BASE_SHA,
    "source_repo": SOURCE_REPO,
    "task_id": TASK_ID,
}

ROW_WORKSHOP = {
    "blob_sha": "862e6dcdbd7a9eb1324a7673177276fc41c6521e",
    "consumer_exact": "M04 Atelier, M06 independent",
    "limitation": (
        "historical t2 source inspected; no patch or active runtime claim. "
        "Resolve current consumer tree and ownership; V3 correction and native iOS remain separate."
    ),
    "line_range": [308, 401],
    "mapping": "verify/rollback/promote/decide distinct; preserve historical receipt; production promotion not authorized.",
    "path": ROW_WORKSHOP_PATH,
    "source_commit": BASE_SHA,
    "source_repo": SOURCE_REPO,
    "task_id": TASK_ID,
}

# Enveloppe canonique = charge utile du recu (deps[<task_id>]) + la cle task_id
# qui lie le recu a sa tache. Aucune autre normalisation.
REFERENCE_ENVELOPE: Dict[str, Any] = {
    "task_id": TASK_ID,
    "base_sha": BASE_SHA,
    "consumer_ack": ACK_RECEIVED,
    "do_not_replay_local": True,
    "product_qualified": False,
    "proofs": [
        {
            "library_id": PROOF_LIBRARY_ID,
            "proof_scope": PROOF_SCOPE,
            "sha256_reported": EVIDENCE_SHA256,
        }
    ],
    "role": CONSUMER_ROLE,
    "scope_state": SCOPE_STATE_RECEIVED,
    "source_map_rows": [copy.deepcopy(ROW_LEARNING), copy.deepcopy(ROW_WORKSHOP)],
    "state": STATE_RECEIVED,
}

# --- Etats de la vue de source (disponibilite / ACL / fraicheur fixture) ----
SOURCE_CURRENT = "CURRENT"
SOURCE_MISSING = "MISSING"
SOURCE_REVOKED = "REVOKED"
SOURCE_STALE = "STALE"

# --- Verdicts, statuts d'effet et resolutions ------------------------------
ACCEPTED = "ACCEPTED"
REFUSED = "REFUSED"
CONSUMED = "CONSUMED"
NO_CHANGE_REQUIRED = "NO_CHANGE_REQUIRED"
EFFECT_NONE = "NONE"

RESOLUTION_PRESERVED = "PRESERVED_HISTORICAL"
RESOLUTION_UNKNOWN = "UNKNOWN"

# --- Codes de raison (avis de refus) ---------------------------------------
REASON_OK = "OK"
REASON_SHAPE = "ENVELOPE_SHAPE_MISMATCH"
REASON_TASK = "TASK_MISMATCH"
REASON_ROLE = "ROLE_MISMATCH"
REASON_CLAIM = "PROHIBITED_CLAIM"
REASON_PROOF = "PROOF_MISMATCH"
REASON_DIGEST = "FALSE_RECEIPT_DIGEST"
REASON_BINDING = "FALSE_RECEIPT_BINDING"
REASON_CONTRADICTION = "CONTRADICTORY_DUPLICATE"
REASON_DUPLICATE = "DUPLICATE_NO_CHANGE"
REASON_SCOPE = "SCOPE_EXTENSION_REFUSED"
REASON_BASE_SHA = "BASE_SHA_MISMATCH"
REASON_ROW_PROVENANCE = "ROW_PROVENANCE_MISMATCH"

# --- Codes d'avis (non bloquants pour l'authenticite du recu) --------------
REASON_SOURCE_MISSING = "SOURCE_MISSING"
REASON_SOURCE_REVOKED = "SOURCE_REVOKED"
REASON_SOURCE_STALE = "SOURCE_STALE"

# --- UNKNOWN explicites et limites preserves --------------------------------
UNKNOWN_CURRENT_ACL = "CURRENT_ACL:UNKNOWN"
UNKNOWN_CURRENT_TREE = "CURRENT_CONSUMER_TREE_AND_OWNERSHIP:UNKNOWN"
UNKNOWN_NATIVE_RECEIPT = "NATIVE_RECEIPT_CONSUMER:NOT_CLAIMED"
UNKNOWN_V3_IOS = "V3_CORRECTION_AND_NATIVE_IOS:SEPARATE"
LIMIT_T2_REPLAY = "T2_REPLAY:FORBIDDEN"
LIMIT_M06_HOLDOUT = "M06_HOLDOUT:PENDING"
LIMIT_PRODUCT_QUALIFICATION = "PRODUCT_QUALIFICATION:NOT_CLAIMED"
LIMIT_DEV_SCOPE = "SCOPE:DEV_CANDIDATE_ONLY"


def canonical_bytes(value: Any) -> bytes:
    """Representation canonique et deterministe utilisee pour les digests."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def envelope_digest(value: Any) -> str:
    """SHA256 de la representation canonique (liaison de toutes les cles)."""
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def envelope_shape(value: Any) -> Any:
    """Signature de forme (cles/types) sans contenu : utilisee pour l'enveloppe constante."""
    if isinstance(value, Mapping):
        return tuple(sorted((str(key), envelope_shape(item)) for key, item in value.items()))
    if isinstance(value, (list, tuple)):
        return tuple(envelope_shape(item) for item in value)
    return type(value).__name__


def envelope_signature(value: Any) -> Tuple[Any, int]:
    """(forme, longueur canonique) : deux recus jumes ont la meme signature."""
    return envelope_shape(value), len(canonical_bytes(value))


ENVELOPE_SHAPE = envelope_shape(REFERENCE_ENVELOPE)
CANONICAL_ENVELOPE_SHA256 = envelope_digest(REFERENCE_ENVELOPE)


def reference_envelope() -> Dict[str, Any]:
    """Copie de l'enveloppe canonique (le recu local verifie de B20-M02-FACTS)."""
    return copy.deepcopy(REFERENCE_ENVELOPE)


def nominal_source_view(envelope: Optional[Mapping[str, Any]] = None) -> Dict[str, Dict[str, Any]]:
    """Vue de source nominale : chaque ligne est CURRENT au commit enregistre."""
    rows = (envelope or REFERENCE_ENVELOPE)["source_map_rows"]
    return {row["path"]: {"state": SOURCE_CURRENT, "commit": row["source_commit"]} for row in rows}


def alter_source_view(
    view: Mapping[str, Mapping[str, Any]],
    path: str,
    *,
    state: Optional[str] = None,
    commit: Optional[str] = None,
) -> Dict[str, Dict[str, Any]]:
    """Copie de la vue avec une entree alteree (manquante, revoquee ou perimee)."""
    updated: Dict[str, Dict[str, Any]] = copy.deepcopy(dict(view))
    entry = dict(updated.get(path, {}))
    if state is not None:
        entry["state"] = state
    if commit is not None:
        entry["commit"] = commit
    updated[path] = entry
    return updated


@dataclass(frozen=True)
class Scope:
    """Perimetre projet/droits du consommateur : preserve tel quel, jamais etendu."""

    project: str
    rights: Tuple[str, ...]
    role: str

    def to_dict(self) -> Dict[str, Any]:
        return {"project": self.project, "rights": list(self.rights), "role": self.role}


@dataclass(frozen=True)
class RowAvis:
    """Avis par ligne de ``source_map_rows`` (provenance, perimetre, fraicheur)."""

    path: str
    consumer_exact: str
    mapping: str
    line_range: Tuple[int, int]
    blob_sha: str
    source_commit: str
    in_right_scope: bool
    holdout: bool
    source_state: str
    source_reason: str
    resolution: str
    freshness_accepted: bool
    unknowns: Tuple[str, ...]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "path": self.path,
            "consumer_exact": self.consumer_exact,
            "mapping": self.mapping,
            "line_range": list(self.line_range),
            "blob_sha": self.blob_sha,
            "source_commit": self.source_commit,
            "in_right_scope": self.in_right_scope,
            "holdout": self.holdout,
            "source_state": self.source_state,
            "source_reason": self.source_reason,
            "resolution": self.resolution,
            "freshness_accepted": self.freshness_accepted,
            "unknowns": list(self.unknowns),
        }


@dataclass(frozen=True)
class Avis:
    """Separation avis/effet : opinion pure, sans effet et sans qualification."""

    verdict: str
    reasons: Tuple[str, ...]
    advisories: Tuple[str, ...]
    task_id: str
    evidence_sha256_reported: str
    evidence_sha256_preserved: bool
    scope: Scope
    rows: Tuple[RowAvis, ...]
    unknowns: Tuple[str, ...]
    limits: Tuple[str, ...]
    freshness_accepted: bool
    usable_as_local_reference: bool
    product_qualified: bool
    native_qualified: bool
    effect_hint: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "verdict": self.verdict,
            "reasons": list(self.reasons),
            "advisories": list(self.advisories),
            "task_id": self.task_id,
            "evidence_sha256_reported": self.evidence_sha256_reported,
            "evidence_sha256_preserved": self.evidence_sha256_preserved,
            "scope": self.scope.to_dict(),
            "rows": [row.to_dict() for row in self.rows],
            "unknowns": list(self.unknowns),
            "limits": list(self.limits),
            "freshness_accepted": self.freshness_accepted,
            "usable_as_local_reference": self.usable_as_local_reference,
            "product_qualified": self.product_qualified,
            "native_qualified": self.native_qualified,
            "effect_hint": self.effect_hint,
        }


@dataclass(frozen=True)
class Effet:
    """Effet reel du consommateur : au plus une action utile par tache."""

    status: str
    reasons: Tuple[str, ...]
    task_id: str
    handoff_id: str
    effect_count: int
    handoff: Optional[Dict[str, Any]]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "reasons": list(self.reasons),
            "task_id": self.task_id,
            "handoff_id": self.handoff_id,
            "effect_count": self.effect_count,
            "handoff": copy.deepcopy(self.handoff),
        }


def _mentions(consumer_exact: Any, role: str) -> bool:
    """Un role est dans le droit d'une ligne s'il est nomme dans ``consumer_exact``."""
    if not isinstance(consumer_exact, str):
        return False
    return any(token.strip(",.;:()") == role for token in consumer_exact.split())


def _source_lookup(
    sources: Optional[Mapping[str, Mapping[str, Any]]], row: Mapping[str, Any]
) -> Tuple[str, str]:
    """Etat de la source d'une ligne : manquant/revoque/perime ferme en UNKNOWN."""
    entry = sources.get(row.get("path")) if isinstance(sources, Mapping) else None
    if not isinstance(entry, Mapping):
        return SOURCE_MISSING, REASON_SOURCE_MISSING
    state = entry.get("state")
    commit = entry.get("commit")
    if state == SOURCE_MISSING or commit is None:
        return SOURCE_MISSING, REASON_SOURCE_MISSING
    if state == SOURCE_REVOKED:
        return SOURCE_REVOKED, REASON_SOURCE_REVOKED
    if state == SOURCE_STALE or commit != row.get("source_commit"):
        return SOURCE_STALE, REASON_SOURCE_STALE
    if state != SOURCE_CURRENT:
        return SOURCE_MISSING, REASON_SOURCE_MISSING
    return SOURCE_CURRENT, REASON_OK


def _base_unknowns_and_limits() -> Tuple[List[str], List[str]]:
    unknowns = [UNKNOWN_CURRENT_ACL, UNKNOWN_CURRENT_TREE, UNKNOWN_NATIVE_RECEIPT, UNKNOWN_V3_IOS]
    limits = [LIMIT_T2_REPLAY, LIMIT_M06_HOLDOUT, LIMIT_PRODUCT_QUALIFICATION, LIMIT_DEV_SCOPE]
    return unknowns, limits


def verify_receipt(
    envelope: Any,
    sources: Optional[Mapping[str, Mapping[str, Any]]] = None,
    *,
    scope: Optional[Scope] = None,
    consumed: Optional[Mapping[str, str]] = None,
) -> Avis:
    """Avis pur sur un recu candidat : aucun effet de bord, aucune reprise de tache.

    Un faux recu est refuse (digest d'evidence falsifie, liaison canonique
    cassee, provenance fausse, perimetre ou qualification revendiques). Les
    sources manquantes/revoqueees/perimees ne sont jamais resolues : elles
    restent en UNKNOWN explicite, sans faux succes.
    """
    scope = scope if isinstance(scope, Scope) else Scope(PROJECT, RIGHTS, CONSUMER_ROLE)
    reasons: List[str] = []
    advisories: List[str] = []
    unknowns, limits = _base_unknowns_and_limits()
    rows_av: List[RowAvis] = []

    env: Mapping[str, Any] = envelope if isinstance(envelope, Mapping) else {}
    if not isinstance(envelope, Mapping) or envelope_shape(env) != ENVELOPE_SHAPE:
        reasons.append(REASON_SHAPE)

    task_id = env.get("task_id")
    if task_id != TASK_ID:
        reasons.append(REASON_TASK)

    if env.get("role") != CONSUMER_ROLE:
        reasons.append(REASON_ROLE)

    if env.get("do_not_replay_local") is not True or env.get("product_qualified") is not False:
        reasons.append(REASON_CLAIM)
    if (
        env.get("scope_state") != SCOPE_STATE_RECEIVED
        or env.get("state") != STATE_RECEIVED
        or env.get("consumer_ack") != ACK_RECEIVED
    ):
        reasons.append(REASON_CLAIM)
    if env.get("base_sha") != BASE_SHA:
        reasons.append(REASON_BASE_SHA)

    reported = ""
    proofs = env.get("proofs")
    if (
        not isinstance(proofs, Sequence)
        or isinstance(proofs, (str, bytes))
        or len(proofs) != 1
        or not isinstance(proofs[0], Mapping)
    ):
        reasons.append(REASON_PROOF)
        proofs = []
    for proof in proofs:
        if proof.get("library_id") != PROOF_LIBRARY_ID or proof.get("proof_scope") != PROOF_SCOPE:
            reasons.append(REASON_PROOF)
        candidate_digest = proof.get("sha256_reported")
        reported = candidate_digest if isinstance(candidate_digest, str) else ""
        if reported != EVIDENCE_SHA256:
            reasons.append(REASON_DIGEST)
    evidence_preserved = reported == EVIDENCE_SHA256

    if env and envelope_digest(env) != CANONICAL_ENVELOPE_SHA256:
        reasons.append(REASON_BINDING)

    if consumed is not None and reported and consumed.get(task_id) not in (None, reported):
        reasons.append(REASON_CONTRADICTION)

    raw_rows = env.get("source_map_rows")
    if not isinstance(raw_rows, Sequence) or isinstance(raw_rows, (str, bytes)):
        raw_rows = []
    for raw in raw_rows:
        if not isinstance(raw, Mapping):
            reasons.append(REASON_SHAPE)
            continue
        if raw.get("task_id") != TASK_ID or raw.get("source_repo") != SOURCE_REPO or raw.get("source_commit") != BASE_SHA:
            reasons.append(REASON_ROW_PROVENANCE)
        limitation = raw.get("limitation")
        row_unknowns: List[str] = [str(limitation)] if isinstance(limitation, str) else []
        in_right_scope = _mentions(raw.get("consumer_exact"), scope.role)
        source_state, source_reason = _source_lookup(sources, raw)
        freshness_accepted = source_state == SOURCE_CURRENT
        if source_reason != REASON_OK:
            advisories.append("%s:%s" % (source_reason, raw.get("path")))
            row_unknowns.append("%s:%s:UNKNOWN" % (source_reason, raw.get("path")))
        if in_right_scope and freshness_accepted:
            resolution = RESOLUTION_PRESERVED
        else:
            resolution = RESOLUTION_UNKNOWN
        unknowns.extend(row_unknowns)
        line_range = raw.get("line_range")
        rows_av.append(
            RowAvis(
                path=str(raw.get("path")),
                consumer_exact=str(raw.get("consumer_exact")),
                mapping=str(raw.get("mapping")),
                line_range=(line_range[0], line_range[1]) if isinstance(line_range, Sequence) and len(line_range) == 2 else (0, 0),
                blob_sha=str(raw.get("blob_sha")),
                source_commit=str(raw.get("source_commit")),
                in_right_scope=in_right_scope,
                holdout=not in_right_scope,
                source_state=source_state,
                source_reason=source_reason,
                resolution=resolution,
                freshness_accepted=freshness_accepted,
                unknowns=tuple(row_unknowns),
            )
        )

    in_scope_rows = [row for row in rows_av if row.in_right_scope]
    freshness_accepted = bool(in_scope_rows) and all(row.freshness_accepted for row in in_scope_rows)
    verdict = ACCEPTED if not reasons else REFUSED
    usable = verdict == ACCEPTED and freshness_accepted

    if verdict == ACCEPTED:
        if consumed is not None and consumed.get(task_id) == EVIDENCE_SHA256:
            effect_hint = NO_CHANGE_REQUIRED
        else:
            effect_hint = CONSUMED
    else:
        effect_hint = EFFECT_NONE

    return Avis(
        verdict=verdict,
        reasons=tuple(dict.fromkeys(reasons)),
        advisories=tuple(dict.fromkeys(advisories)),
        task_id=str(task_id) if task_id is not None else "",
        evidence_sha256_reported=reported,
        evidence_sha256_preserved=evidence_preserved,
        scope=scope,
        rows=tuple(rows_av),
        unknowns=tuple(dict.fromkeys(unknowns)),
        limits=tuple(limits),
        freshness_accepted=freshness_accepted,
        usable_as_local_reference=usable,
        product_qualified=False,
        native_qualified=False,
        effect_hint=effect_hint,
    )


def compare_with_witness(
    candidate: Any,
    witness: Any,
    sources: Optional[Mapping[str, Mapping[str, Any]]] = None,
    *,
    scope: Optional[Scope] = None,
    consumed: Optional[Mapping[str, str]] = None,
) -> Dict[str, Any]:
    """Comparaison au temoin a enveloppe constante (PRODUCT:F03).

    Le temoin doit avoir exactement la meme enveloppe (forme et longueur
    canonique) que le candidat : seule la discrimination de contenu compte.
    """
    candidate_avis = verify_receipt(candidate, sources, scope=scope, consumed=consumed)
    witness_avis = verify_receipt(witness, sources, scope=scope, consumed=consumed)
    if isinstance(candidate, Mapping) and isinstance(witness, Mapping):
        constant = envelope_signature(candidate) == envelope_signature(witness)
    else:
        constant = False
    return {
        "envelope_constante": constant,
        "shapes_equal": envelope_shape(candidate) == envelope_shape(witness),
        "lengths_equal": len(canonical_bytes(candidate)) == len(canonical_bytes(witness)),
        "candidate_verdict": candidate_avis.verdict,
        "witness_verdict": witness_avis.verdict,
        "candidate": candidate_avis.to_dict(),
        "witness": witness_avis.to_dict(),
        "discriminant": bool(constant and candidate_avis.verdict != witness_avis.verdict),
    }


def _build_handoff(envelope: Mapping[str, Any], avis: Avis) -> Dict[str, Any]:
    """Reception locale du recu : digest d'origine, perimetre et UNKNOWN preserves."""
    handoff: Dict[str, Any] = {
        "task_id": TASK_ID,
        "consumer_role": CONSUMER_ROLE,
        "scope": avis.scope.to_dict(),
        "evidence_sha256": EVIDENCE_SHA256,
        "evidence_sha256_reported": avis.evidence_sha256_reported,
        "evidence_sha256_preserved": True,
        "proof_library_id": PROOF_LIBRARY_ID,
        "base_sha": BASE_SHA,
        "ack_received": ACK_RECEIVED,
        "ack_local": ACK_LOCAL,
        "scope_state_received": SCOPE_STATE_RECEIVED,
        "state_received": STATE_RECEIVED,
        "product_qualified": False,
        "native_qualified": False,
        "replayed_local": False,
        "usable_as_local_reference": avis.usable_as_local_reference,
        "freshness_accepted": avis.freshness_accepted,
        "rows_consumed": [row.to_dict() for row in avis.rows if row.in_right_scope],
        "rows_holdout": [row.to_dict() for row in avis.rows if not row.in_right_scope],
        "unknowns": list(avis.unknowns),
        "limits": list(avis.limits),
    }
    handoff["handoff_id"] = envelope_digest(handoff)
    return handoff


class FixtureConsumer:
    """Consommateur isole du recu local verifie : avis pur, effet unique, relecture idempotente.

    Aucune execution de tache n'existe ici (pas de rejeu local) : le consommateur
    n'enregistre que la reception du recu deja verifie, dans le perimetre
    projet/droits fige, sans qualification produit/native.
    """

    def __init__(self, project: str = PROJECT, rights: Sequence[str] = RIGHTS) -> None:
        if project != PROJECT:
            raise ValueError("perimetre projet fige: %s" % PROJECT)
        self._scope = Scope(PROJECT, tuple(rights), CONSUMER_ROLE)
        self._handoffs: Dict[str, Dict[str, Any]] = {}
        self._effects: List[Dict[str, Any]] = []

    @property
    def scope(self) -> Scope:
        return self._scope

    def _preserved_digests(self) -> Dict[str, str]:
        return {task_id: handoff["evidence_sha256"] for task_id, handoff in self._handoffs.items()}

    def advisory(self, envelope: Any, sources: Optional[Mapping[str, Mapping[str, Any]]] = None) -> Avis:
        """Avis (opinion) : aucun effet enregistre, aucune ecriture, aucun rejeu."""
        return verify_receipt(envelope, sources, scope=self._scope, consumed=self._preserved_digests())

    def consume(
        self,
        envelope: Any,
        sources: Optional[Mapping[str, Mapping[str, Any]]] = None,
        requested_scope: Optional[Mapping[str, Any]] = None,
    ) -> Effet:
        """Effet reel : l'action utile est enregistree au plus une fois par tache.

        Un faux recu est refuse sans effet ; un recu deja consomme rend
        ``NO_CHANGE_REQUIRED`` (relecture/rejeu sans effet supplementaire) ; un
        elargissement de perimetre demande est refuse sans effet.
        """
        if requested_scope is not None:
            req = requested_scope if isinstance(requested_scope, Mapping) else {}
            requested_rights = tuple(req.get("rights", ()) or ())
            if req.get("project") != self._scope.project or any(right not in self._scope.rights for right in requested_rights):
                return self._refused(envelope, (REASON_SCOPE,))
        avis = self.advisory(envelope, sources)
        if avis.verdict != ACCEPTED:
            return self._refused(envelope, avis.reasons)
        existing = self._handoffs.get(avis.task_id)
        if existing is not None:
            return Effet(
                status=NO_CHANGE_REQUIRED,
                reasons=(REASON_DUPLICATE,),
                task_id=avis.task_id,
                handoff_id=existing["handoff_id"],
                effect_count=len(self._effects),
                handoff=copy.deepcopy(existing),
            )
        handoff = _build_handoff(envelope, avis)
        self._handoffs[avis.task_id] = handoff
        self._effects.append({"task_id": handoff["task_id"], "status": CONSUMED, "handoff_id": handoff["handoff_id"]})
        return Effet(
            status=CONSUMED,
            reasons=(REASON_OK,),
            task_id=handoff["task_id"],
            handoff_id=handoff["handoff_id"],
            effect_count=len(self._effects),
            handoff=copy.deepcopy(handoff),
        )

    def _refused(self, envelope: Any, reasons: Sequence[str]) -> Effet:
        task_id = envelope.get("task_id") if isinstance(envelope, Mapping) else ""
        return Effet(
            status=REFUSED,
            reasons=tuple(dict.fromkeys(reasons)),
            task_id=str(task_id) if task_id is not None else "",
            handoff_id="",
            effect_count=len(self._effects),
            handoff=None,
        )

    def readback(self, task_id: str = TASK_ID) -> Optional[Dict[str, Any]]:
        """Relecture idempotente : lecture seule, aucun effet ajoute, aucun rejeu."""
        return copy.deepcopy(self._handoffs.get(task_id))

    def effect_log(self) -> Tuple[Dict[str, Any], ...]:
        """Journal des effets reels uniquement (au plus une entree par tache)."""
        return tuple(copy.deepcopy(entry) for entry in self._effects)
