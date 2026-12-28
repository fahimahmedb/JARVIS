#!/usr/bin/env python3
"""M05 · OWNER-20261227-H — lecture du contrat ``host_for`` versionné.

Diagnostic de provenance du libellé d'hôte affiché dans le client.

Ce candidat isolé a une seule responsabilité : lire le contrat ``host_for``
tel qu'il est réellement écrit dans la source versionnée
``deploy/conversation/chat.py`` et produire un rapport de lecture qui
distingue :

* le **libellé retourné** — la valeur d'hôte renvoyée par ``host_for`` et
  affichée côté client, et
* la **provenance du champ** — quel en-tête fictif l'a produit : ``Host``
  directement, ou la chaîne ``X-Forwarded-Host`` / ``X-Forwarded-Proto`` lors
  du renvoi local.

Le rapport est établi uniquement sur des structures d'en-têtes entièrement
factices, construites en mémoire.

Garde-fous de l'acceptation OWNER-20261227-H :

* **Aucune connexion réseau** : aucune lecture socket, aucun appel HTTP, aucune
  authentification de connexion n'est réalisée ni simulée.
* **L'hôte d'affichage n'est pas une identité autorisée** : chaque rapport porte
  ``authentication = "not_performed"`` et
  ``identity_authorization = "not_established"``.
* **Aucun en-tête n'est corrigé** : une structure non conforme ressort
  ``accepted=False`` avec ``label=None`` et reste inchangée (mêmes paires
  en-tête/valeur après lecture) ; aucune normalisation (casse, port, schéma,
  doublons) n'est appliquée.

REUSE (REUSE > CONNECT > REPAIR > BUILD) : le contrat n'est pas réécrit. Les
nœuds ``DOMAIN``, ``HOSTS``, ``Reject``, ``need`` et ``host_for`` sont extraits
par AST de la source versionnée et exécutés tels quels. ``chat.py`` n'est ni
importé (aucun effet de bord de module, aucune dépendance du service) ni
modifié.

Usage::

    python3 candidate_next/m05/owner_1227h_conversation_host_display_vs_source.py
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import sys
from email.message import Message
from pathlib import Path

# Source versionnée lue (révision de base de la mission).
BASE_REVISION = "631367edd514c0bc2f2c27147369a21398ef07b3"
SOURCE_REL = "deploy/conversation/chat.py"
SOURCE_SHA256 = "91c561502d589f8c3ca9bbe414a28fa364dbbbcde08719baabc94801aa28ce2b"

# Noms du module source indispensables au contrat host_for, extraits tels quels.
CONTRACT_NAMES = ("DOMAIN", "HOSTS", "Reject", "need", "host_for")

# Provenance du libellé retourné, dérivée de la structure acceptée observée.
PROVENANCE_HOST = "Host"
PROVENANCE_FORWARDED = "X-Forwarded-Host"
CONTRIBUTING_FORWARDED = ["X-Forwarded-Host", "X-Forwarded-Proto"]

# Constantes du rapport : le rapport ne décide jamais d'une identité.
AUTHENTICATION = "not_performed"
IDENTITY_AUTHORIZATION = "not_established"
NETWORK = "none"

DISPLAY_HOST_NOTE = (
    "Libellé d'affichage seul : host_for n'authentifie aucune connexion ni "
    "établissement d'identité autorisée et n'ouvre aucune connexion réseau. "
    "Le même libellé DOMAIN peut provenir du champ Host ou du champ "
    "X-Forwarded-Host : le libellé retourné ne suffit pas à établir la "
    "provenance ni une autorisation."
)

HEADERS_READ = ("Host", "X-Forwarded-Host", "X-Forwarded-Proto")


def default_source_path() -> Path:
    """Chemin de la source versionnée, résolu depuis l'emplacement du candidat."""
    return Path(__file__).resolve().parents[2] / SOURCE_REL


class Contract:
    """Contrat host_for extrait de la source versionnée, sans import du module."""

    def __init__(self, path, sha256, lines, namespace):
        self.path = path
        self.sha256 = sha256
        self.lines = lines
        self.domain = namespace["DOMAIN"]
        self.hosts = namespace["HOSTS"]
        self.host_for = namespace["host_for"]
        self.reject = namespace["Reject"]
        self.need = namespace["need"]


def _assigned_name(node):
    name = getattr(node, "name", None)
    if name is None and isinstance(node, ast.Assign) and len(node.targets) == 1:
        target = node.targets[0]
        if isinstance(target, ast.Name):
            name = target.id
    return name


def load_contract(source_path=None) -> Contract:
    """Lit la source versionnée et exécute le seul contrat ``host_for``.

    Seuls les nœuds de haut niveau listés dans ``CONTRACT_NAMES`` sont compilés
    et exécutés : aucun import de ``chat.py``, aucun effet de bord du service,
    aucune écriture.
    """
    path = Path(source_path) if source_path else default_source_path()
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    tree = ast.parse(raw.decode("utf-8"), filename=str(path))
    kept, lines = [], {}
    for node in tree.body:
        name = _assigned_name(node)
        if name in CONTRACT_NAMES:
            kept.append(node)
            lines[name] = [node.lineno, node.end_lineno]
    missing = set(CONTRACT_NAMES) - set(lines)
    if missing:
        raise LookupError(
            "Contrat host_for introuvable dans %s : %s"
            % (path, ", ".join(sorted(missing)))
        )
    module = ast.fix_missing_locations(ast.Module(body=kept, type_ignores=[]))
    namespace = {"__name__": "jarvis_versioned_chat_host_for", "os": os}
    exec(compile(module, str(path), "exec"), namespace)
    return Contract(path=path, sha256=digest, lines=lines, namespace=namespace)


def fictitious_headers(*pairs) -> Message:
    """Construit une structure d'en-têtes entièrement factice en mémoire."""
    message = Message()
    for name, value in pairs:
        message[name] = value
    return message


def source_fields(headers) -> dict:
    """Photographie brute des champs lus, sans normalisation."""
    return {
        name: list(headers.get_all(name, []) or [])
        for name in HEADERS_READ
    }


def inspect_headers(contract, headers, fixture=None) -> dict:
    """Applique le contrat ``host_for`` lu à une structure factice.

    Le rapport distingue le libellé retourné de la provenance du champ, sans
    authentifier de connexion ni corriger la structure.
    """
    before = list(headers.items())
    fields = source_fields(headers)
    label = None
    refusal = None
    try:
        label = contract.host_for(headers)
    except contract.reject as exc:
        refusal = str(exc) or "Accès refusé"
    accepted = refusal is None
    host_values = fields[PROVENANCE_HOST]
    if not accepted:
        branch, provenance_field, contributing = "refused", None, []
    elif host_values == ["localhost"]:
        # Le contrat n'accepte « localhost » nu qu'après X-Forwarded-* exacts.
        branch = "forwarded"
        provenance_field = PROVENANCE_FORWARDED
        contributing = list(CONTRIBUTING_FORWARDED)
    else:
        branch = "direct"
        provenance_field = PROVENANCE_HOST
        contributing = [PROVENANCE_HOST]
    field_values = list(fields[provenance_field]) if provenance_field else []
    return {
        "contract": "%s::host_for" % SOURCE_REL,
        "fixture": fixture,
        "accepted": accepted,
        "label": label,
        "provenance": {
            "branch": branch,
            "field": provenance_field,
            "field_values": field_values,
            "contributing_fields": contributing,
        },
        "refusal": refusal,
        "source_fields": fields,
        "headers_unchanged": list(headers.items()) == before,
        "authentication": AUTHENTICATION,
        "identity_authorization": IDENTITY_AUTHORIZATION,
        "network": NETWORK,
    }


def contract_report(contract) -> dict:
    """Rapport de lecture statique : branches, libellé et provenance du champ."""
    return {
        "contract": "host_for",
        "source": {
            "path": SOURCE_REL,
            "base_revision": BASE_REVISION,
            "sha256": contract.sha256,
            "expected_sha256": SOURCE_SHA256,
            "matches_versioned_source": contract.sha256 == SOURCE_SHA256,
            "lines": contract.lines["host_for"],
            "extracted_names": list(CONTRACT_NAMES),
        },
        "domain": contract.domain,
        "hosts": sorted(contract.hosts),
        "branches": [
            {
                "id": "host_count",
                "condition": "exactement un en-tête Host",
                "on_refusal": "Reject('Accès refusé')",
                "label": None,
                "provenance_field": None,
                "contributing_fields": [],
            },
            {
                "id": "forwarded",
                "condition": (
                    "Host == 'localhost' et X-Forwarded-Host == [DOMAIN] et "
                    "X-Forwarded-Proto == ['https']"
                ),
                "label": contract.domain,
                "provenance_field": PROVENANCE_FORWARDED,
                "contributing_fields": list(CONTRIBUTING_FORWARDED),
            },
            {
                "id": "direct",
                "condition": "Host ∈ HOSTS (Host ≠ 'localhost')",
                "label": "valeur verbatim de l'en-tête Host",
                "provenance_field": PROVENANCE_HOST,
                "contributing_fields": [PROVENANCE_HOST],
            },
        ],
        "display_host_note": DISPLAY_HOST_NOTE,
        "authentication": AUTHENTICATION,
        "identity_authorization": IDENTITY_AUTHORIZATION,
        "network": NETWORK,
    }


def demo_headers(contract) -> dict:
    """Structures entièrement fictices : acceptées et refusées, sans réseau."""
    domain = contract.domain
    return {
        "direct_domain": (("Host", domain),),
        "direct_loopback": (("Host", "127.0.0.1:18765"),),
        "direct_localhost_port": (("Host", "localhost:18765"),),
        "forwarded_localhost": (
            ("Host", "localhost"),
            ("X-Forwarded-Host", domain),
            ("X-Forwarded-Proto", "https"),
        ),
        "refused_no_host": (),
        "refused_duplicate_host": (("Host", domain), ("Host", domain)),
        "refused_unknown_host": (("Host", "evil.invalid:18765"),),
        "refused_localhost_no_forward": (("Host", "localhost"),),
        "refused_localhost_plain_http": (
            ("Host", "localhost"),
            ("X-Forwarded-Host", domain),
            ("X-Forwarded-Proto", "http"),
        ),
        "refused_localhost_other_domain": (
            ("Host", "localhost"),
            ("X-Forwarded-Host", "evil.invalid"),
            ("X-Forwarded-Proto", "https"),
        ),
        "refused_case_fold": (("Host", "LOCALHOST"),),
        "refused_domain_with_port": (("Host", domain + ":443"),),
    }


def reading_report(contract=None) -> dict:
    """Rapport complet : lecture statique du contrat + inspection des factices."""
    contract = contract or load_contract()
    fixtures = {
        name: inspect_headers(contract, fictitious_headers(*pairs), name)
        for name, pairs in demo_headers(contract).items()
    }
    return {"report": contract_report(contract), "fixtures": fixtures}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Rapport de lecture du contrat host_for (aucune connexion réseau)."
    )
    parser.add_argument(
        "--source",
        default=None,
        help="chemin optionnel vers la source versionnée deploy/conversation/chat.py",
    )
    args = parser.parse_args(argv)
    contract = load_contract(args.source)
    json.dump(
        reading_report(contract),
        sys.stdout,
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
    )
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
