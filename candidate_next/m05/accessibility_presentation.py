"""B47-M05 — data-only accessibility projection for the native UI (fixture source).

Pure, stateless, standard-library-only. Maps one authorized view-state snapshot
(Conversation / Projets / Atelier / Profil, or the immersive status view) to a
JSON-serializable French accessibility presentation fixture consumed by the
native Swift UI. This module is NOT the app, NOT a runtime, and NOT an iPhone
qualification; the Swift side renders this data.

Boundaries honored here:
- B22 owns the voice-session state reducer. This projection never reduces
  voice transitions; it only consumes the already-reduced boolean
  ``lecture_active`` to decide whether the playback STOP control is shown.
- B46 owns mission progress data. Progress is passed through ONLY when its
  declared source is exactly ``b46`` with a valid integer percentage; it is
  never computed, interpolated, or invented here (no fake progress).
- Unknown engine states project to an explicit "inconnu" label with the raw
  value preserved as untrusted data; no guessed label.
- Elements marked hidden never reach the output, in any mode, even granted.
- The playback STOP control ("Arrêter la lecture") is always a distinct label
  and a distinct control identifier from the mission STOP
  ("Arrêter la mission"); the two semantics are never merged.
- Revoked access projects a single assertive banner: no engine state, no
  progress, no tab content.

Sources: PRODUCT:F20, PRODUCT:F21, PRODUCT:F22, INT:INT07.
Consumers: M05 native UI (M06 recipe oracle). Scope: DEV_CANDIDATE_ONLY.
"""

from __future__ import annotations

import json

SCHEMA = "jarvis.m05.accessibilite.v1"

# Authorized views: the four tabs plus the immersive status view.
VUES = {
    "conversation": {"libelle": "Conversation", "identifiant": "onglet.conversation"},
    "projets": {"libelle": "Projets", "identifiant": "onglet.projets"},
    "atelier": {"libelle": "Atelier", "identifiant": "onglet.atelier"},
    "profil": {"libelle": "Profil", "identifiant": "onglet.profil"},
    "statut": {"libelle": "État en cours", "identifiant": "vue.statut_immersif"},
}

ACCES = {"accorde", "revoque"}
PROVENANCES = {"observe", "inconnu"}

# Frozen engine allowlist: only these known states get a French label.
# Any other value is projected as explicit "inconnu", never guessed.
ETATS_MOTEUR = {
    "veille": "En attente",
    "en_cours": "En cours",
    "terminee": "Terminée",
    "bloquee": "Bloquée",
    "arrete_mission": "Arrêtée — mission stoppée",
}
INCONNU_LABEL = "État du moteur : inconnu (aucune source vérifiée)"

BANDEAU_REVOQUE = {
    "libelle": "Accès révoqué — données non disponibles",
    "zone_dynanique": "assertive",
}

# The two STOP semantics are distinct labels AND distinct control ids.
CONTROLE_ARRET_MISSION = {
    "identifiant": "controle.arret-mission",
    "libelle": "Arrêter la mission",
    "zone_dynanique": "assertive",
}
CONTROLE_ARRET_LECTURE = {
    "identifiant": "controle.arret-lecture",
    "libelle": "Arrêter la lecture",
    "zone_dynanique": "assertive",
}

_VUE_CLES = frozenset({"vue", "acces", "reglages", "moteur",
                       "progression", "elements", "lecture_active"})
_REGLAGES_CLES = frozenset({"motion_reduite", "texte_seul"})
_MOTEUR_CLES = frozenset({"etat", "provenance"})
_PROGRESSION_CLES = frozenset({"pourcentage", "source"})
_ELEMENT_CLES = frozenset({"texte", "visibilite", "media"})


class PresentationRefusal(Exception):
    """Fail-closed refusal: the snapshot cannot be trusted for presentation."""


def _require_mapping(value, context):
    if type(value) is not dict:
        raise PresentationRefusal(f"{context}: mapping required")
    return value


def _require_bool(value, context):
    if type(value) is not bool:
        raise PresentationRefusal(f"{context}: boolean required")
    return value


def project_accessibility(snapshot):
    """Project one authorized view-state snapshot to an accessibility fixture.

    Pure function: same input yields byte-identical JSON, no hidden reducer
    state, input never mutated. Raises PresentationRefusal on any malformed
    or out-of-contract snapshot (fail-closed).
    """
    snap = dict(_require_mapping(snapshot, "snapshot"))
    unknown = set(snap) - _VUE_CLES
    if unknown:
        raise PresentationRefusal(
            "snapshot: unexpected keys " + ",".join(sorted(unknown))
        )

    vue = snap.get("vue")
    if vue not in VUES:
        raise PresentationRefusal("vue: view outside the authorized five")
    acces = snap.get("acces")
    if acces not in ACCES:
        raise PresentationRefusal("acces: must be 'accorde' or 'revoque'")

    reglages_in = _require_mapping(snap.get("reglages", {}), "reglages")
    extra = set(reglages_in) - _REGLAGES_CLES
    if extra:
        raise PresentationRefusal(
            "reglages: unexpected keys " + ",".join(sorted(extra))
        )
    motion_reduite = _require_bool(reglages_in.get("motion_reduite", False),
                                   "reglages.motion_reduite")
    texte_seul = _require_bool(reglages_in.get("texte_seul", False),
                               "reglages.texte_seul")

    presentation = {
        "schema": SCHEMA,
        "vue": {"cle": vue, **VUES[vue]},
        "acces": acces,
        "presentation": {
            # iOS Reduce Motion => fully static presentation, no transitions.
            "animations": "statique" if motion_reduite else "anime",
            "mode": "texte_seul" if texte_seul else "standard",
            # Status refresh: static text under Reduce Motion, live otherwise.
            "rafraichissement": "statique" if motion_reduite else "dynanique",
        },
    }

    if acces == "revoque":
        # Revoked: banner only. No engine state, no progress, no content,
        # no controls beyond the banner itself.
        presentation["bandeau"] = dict(BANDEAU_REVOQUE)
        presentation["moteur"] = None
        presentation["progression"] = None
        presentation["contenu_visible"] = []
        presentation["commandes"] = []
        return presentation

    presentation["bandeau"] = None
    presentation["moteur"] = _projecter_moteur(snap.get("moteur"))
    presentation["progression"] = _projecter_progression(
        snap.get("progression"), presentation["moteur"]
    )
    presentation["contenu_visible"] = _projecter_elements(
        snap.get("elements", []), texte_seul
    )

    commandes = [dict(CONTROLE_ARRET_MISSION)]
    if _require_bool(snap.get("lecture_active", False), "lecture_active"):
        commandes.append(dict(CONTROLE_ARRET_LECTURE))
    presentation["commandes"] = commandes
    return presentation


def _projecter_moteur(moteur_in):
    if moteur_in is None:
        return None
    moteur = _require_mapping(moteur_in, "moteur")
    extra = set(moteur) - _MOTEUR_CLES
    if extra:
        raise PresentationRefusal(
            "moteur: unexpected keys " + ",".join(sorted(extra))
        )
    etat_brut = moteur.get("etat")
    provenance = moteur.get("provenance")
    if type(etat_brut) is not str or not etat_brut:
        raise PresentationRefusal("moteur.etat: non-empty string required")
    if provenance not in PROVENANCES:
        # Status provenance is mandatory: unprovenanced claims are refused.
        raise PresentationRefusal("moteur.provenance: 'observe' or 'inconnu' required")
    known = etat_brut in ETATS_MOTEUR and provenance == "observe"
    return {
        # The raw value is carried as untrusted data, never rendered as a label.
        "etat_brut": etat_brut,
        "etat_projete": etat_brut if known else "inconnu",
        "libelle": ETATS_MOTEUR[etat_brut] if known else INCONNU_LABEL,
        "provenance": provenance,
    }


def _projecter_progression(progression_in, moteur):
    if progression_in is None:
        return None
    prog = _require_mapping(progression_in, "progression")
    extra = set(prog) - _PROGRESSION_CLES
    if extra:
        raise PresentationRefusal(
            "progression: unexpected keys " + ",".join(sorted(extra))
        )
    pourcentage = prog.get("pourcentage")
    source = prog.get("source")
    if type(pourcentage) is not int or type(pourcentage) is bool \
            or not 0 <= pourcentage <= 100:
        raise PresentationRefusal("progression.pourcentage: integer 0..100 required")
    # No fake progress: pass through only real B46 data attached to an
    # observed, known engine state; anything else projects as no progress.
    if source != "b46":
        return None
    if moteur is None or moteur["etat_projete"] == "inconnu" \
            or moteur["provenance"] != "observe":
        return None
    return {"pourcentage": pourcentage, "source": "b46"}


def _projecter_elements(elements_in, texte_seul):
    if type(elements_in) is not list:
        raise PresentationRefusal("elements: list required")
    visibles = []
    for index, element_in in enumerate(elements_in):
        element = _require_mapping(element_in, f"elements[{index}]")
        extra = set(element) - _ELEMENT_CLES
        if extra:
            raise PresentationRefusal(
                f"elements[{index}]: unexpected keys " + ",".join(sorted(extra))
            )
        texte = element.get("texte")
        visibilite = element.get("visibilite")
        if type(texte) is not str:
            raise PresentationRefusal(f"elements[{index}].texte: string required")
        if visibilite not in {"visible", "masque"}:
            raise PresentationRefusal(
                f"elements[{index}].visibilite: 'visible' or 'masque' required"
            )
        if visibilite == "masque":
            # Hidden data stays hidden in every mode, even granted.
            continue
        projected = {"texte": texte}
        media = element.get("media")
        if media is not None and not texte_seul:
            # Media descriptions are dropped entirely in text-only mode.
            if type(media) is not str:
                raise PresentationRefusal(
                    f"elements[{index}].media: string or null required"
                )
            projected["media"] = media
        visibles.append(projected)
    return visibles


def render_fixture(snapshot, *, sort_keys=True):
    """Canonical UTF-8 JSON bytes of the projection (Swift fixture bytes)."""
    return json.dumps(
        project_accessibility(snapshot),
        ensure_ascii=False, sort_keys=sort_keys, separators=(",", ":"),
    ).encode("utf-8")
