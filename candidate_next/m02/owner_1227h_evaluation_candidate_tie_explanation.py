"""Adaptateur local compatible ``compare`` (``deploy/conversation/evaluate_skill.py``).

Ce que la fonction versionnée fait réellement : ``compare(plan, baseline)`` charge
les deux documents figés M05, en extrait trois valeurs (``criterion`` côté
Roadmap, ``observed``/``remaining`` côté bilan), dérive les critères attendus
selon ``plan["target"]`` (``remaining`` toujours ; ``observed`` sauf pour
``suite`` ; ``criterion`` aussi pour ``preuves``), obtient la réponse candidate
par exécution du runtime, applique le contrôle de fidélité
``score(candidate) == len(expected)`` et ``baseline`` non vide, puis renvoie
``reference_fields``/``candidate_fields``/``expected_fields``,
``reference_calls=1``, ``candidate_calls=0`` et les digests SHA-256 des deux
réponses. La comparaison porte sur la réponse seule, jamais sur l'interface.

Cet adaptateur conserve cette signature positionnelle ``(plan, baseline)`` et
tout ce contrat de sortie, mais reçoit les mesures injectées au lieu d'accéder
au runtime versionné :

- ``fields`` : les trois valeurs que ``compare`` lirait dans les documents
  figés (mêmes noms de variables que dans la source) ;
- ``candidate`` : la réponse candidate que ``compare`` obtiendrait par
  exécution.

L'analyse des documents n'est pas dupliquée : l'injection se fait au niveau des
valeurs déjà extraites. Seuls ``hashlib``, ``json`` et ``sys`` sont importés :
aucun import du runtime versionné, aucun appel de modèle, aucun accès fichier,
réseau, déploiement ni qualification produit.

Le rapport ajoute au dictionnaire de ``compare`` :

- ``delta`` : écart exact ``candidate_fields - reference_fields`` ;
- ``common_criteria`` : critères attendus présents des deux côtés, dans l'ordre
  des critères attendus ;
- ``verdict`` : ``EX_AEQUO``, ``AMELIORATION``, ``REGRESSION`` ou
  ``CRITERE_MANQUANT``, avec ``tie`` et ``improvement`` strictement dérivés du
  verdict.

Règles non négociables : un ex aequo n'est jamais rapporté amélioration
(écart nul strict), et un critère manquant côté candidat l'emporte toujours sur
un écart positif — ``CRITERE_MANQUANT`` en mode ``strict=False``, refus
``ValueError("Champs non fidèles")`` exactement comme ``compare()`` en mode
strict. Une baseline vide reste refusée dans les deux modes : elle ne devient
jamais un score nul déguisé en amélioration.
"""

from __future__ import annotations

import hashlib
import json
import sys

EX_AEQUO = "EX_AEQUO"
AMELIORATION = "AMELIORATION"
REGRESSION = "REGRESSION"
CRITERE_MANQUANT = "CRITERE_MANQUANT"

FIDELITY_MESSAGE = "Champs non fidèles"
FIELD_KEYS = ("criterion", "observed", "remaining")


class InvalidMeasurement(ValueError):
    """Mesure injectée invalide : échec fermé, aucun score partiel."""


def _digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def expected_criteria(target, fields):
    """Critères attendus dans l'ordre exact de ``compare``.

    ``compare`` n'appelle pas ``runtime.validate`` : toute cible différente de
    ``suite`` ajoute ``observed``, seule ``preuves`` ajoute ``criterion``.
    """
    expected = [fields["remaining"]]
    if target != "suite":
        expected.append(fields["observed"])
    if target == "preuves":
        expected.append(fields["criterion"])
    return expected


def score(expected, answer):
    """Score identique à ``compare`` : présence de chaque critère attendu."""
    return sum(text in answer for text in expected)


def classify(delta):
    """Direction d'un écart : amélioration strictement positive, ex aequo à zéro."""
    if type(delta) is not int:
        raise InvalidMeasurement("écart non entier")
    if delta > 0:
        return AMELIORATION
    if delta < 0:
        return REGRESSION
    return EX_AEQUO


def _clean_fields(fields):
    """Valide les trois valeurs extraites des documents figés.

    Le jeu de clés est exact, comme ``runtime.validate`` : une clé en plus ou en
    moins est refusée. Une valeur vide rendrait ``text in answer`` toujours vrai
    et falsifierait la fidélité, donc elle est refusée.
    """
    if type(fields) is not dict or set(fields) != set(FIELD_KEYS):
        raise InvalidMeasurement("jeu de mesures inattendu")
    cleaned = {}
    for key in FIELD_KEYS:
        value = fields[key]
        if type(value) is not str or not value.strip():
            raise InvalidMeasurement(f"mesure {key} invalide")
        cleaned[key] = value.strip()
    return cleaned


def compare(plan, baseline, *, fields, candidate, strict=True):
    """Rapport d'évaluation compatible ``compare`` avec mesures injectées.

    ``plan`` et ``baseline`` ont le sens de ``compare`` ; seul ``plan["target"]``
    est lu, accès direct identique (``KeyError`` si absent). ``fields`` remplace
    la lecture des documents figés et ``candidate`` l'exécution du runtime.

    ``strict=False`` substitue au refus ``ValueError`` du candidat non fidèle le
    verdict ``CRITERE_MANQUANT``, qui n'est jamais ``AMELIORATION`` ; l'écart
    exact reste rapporté. Une baseline vide est refusée dans tous les cas.
    """
    fields = _clean_fields(fields)
    if type(candidate) is not str:
        raise InvalidMeasurement("réponse candidate invalide")
    if type(baseline) is not str:
        raise InvalidMeasurement("baseline invalide")

    target = plan["target"]
    expected = expected_criteria(target, fields)
    candidate_fields = score(expected, candidate)
    reference_fields = score(expected, baseline)
    expected_fields = len(expected)
    faithful = candidate_fields == expected_fields

    if not baseline.strip() or (strict and not faithful):
        raise ValueError(FIDELITY_MESSAGE)

    delta = candidate_fields - reference_fields
    verdict = classify(delta) if faithful else CRITERE_MANQUANT
    common = [text for text in expected if text in candidate and text in baseline]
    return dict(
        reference_fields=reference_fields,
        candidate_fields=candidate_fields,
        expected_fields=expected_fields,
        reference_calls=1,
        candidate_calls=0,
        reference_digest=_digest(baseline),
        candidate_digest=_digest(candidate),
        delta=delta,
        verdict=verdict,
        tie=verdict == EX_AEQUO,
        improvement=verdict == AMELIORATION,
        common_criteria=common,
        common_fields=len(common),
        candidate_missing=[text for text in expected if text not in candidate],
        reference_missing=[text for text in expected if text not in baseline],
        target=target,
    )


__all__ = [
    "AMELIORATION",
    "CRITERE_MANQUANT",
    "EX_AEQUO",
    "FIDELITY_MESSAGE",
    "FIELD_KEYS",
    "REGRESSION",
    "InvalidMeasurement",
    "classify",
    "compare",
    "expected_criteria",
    "score",
]


if __name__ == "__main__":
    request = json.loads(sys.stdin.buffer.read(32768))
    print(
        json.dumps(
            compare(
                request["plan"],
                request["baseline"],
                fields=request["fields"],
                candidate=request["candidate"],
                strict=request.get("strict", True),
            ),
            ensure_ascii=False,
            sort_keys=True,
        )
    )
