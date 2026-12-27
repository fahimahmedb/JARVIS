"""V30 — enveloppe terminale de réponse modèle pour la route d'inférence locale M02.

Adaptateur pur calqué sur deploy/conversation/chat.py::generate() : même
signature publique, même triplet de retour (texte, usage, identité), mêmes
constantes et même sémantique de refus (chat.Reject via chat.need). Aucun
réseau, aucun socket, aucune écriture : l'aller-retour HTTP est remplacé par
un transport injectable qui renvoie (code HTTP, charge utile, pair local
observé). Sans transport raccordé, generate() refuse — le candidat n'ouvre
jamais le réseau lui-même.

Enveloppe terminale contrôlée : code HTTP 200, objet JSON, exactement un
choix utile, finish_reason « stop », réponse non vide, usage normalisé et
borné, preuve de modèle observée distincte. Une réponse à l'identité non
attestée reste lisible (texte + usage normalisés) mais est refusée pour
toute qualification M02 : réponse lisible et résultat qualifié sont deux
verdicts distincts.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Callable, NamedTuple

_DIR = Path(__file__).resolve().parent
_CHAT_DIR = _DIR.parents[1] / "deploy" / "conversation"
if str(_CHAT_DIR) not in sys.path:
    sys.path.insert(0, str(_CHAT_DIR))

import chat  # noqa: E402  contrat de base réel, consultation en lecture seule

MODEL = chat.MODEL
MODEL_SHA = chat.MODEL_SHA
Reject = chat.Reject
need = chat.need

REQUEST_PATH = "/v1/chat/completions"
REQUEST_HEADERS = {"Content-Type": "application/json"}
TEMPERATURE = 0.2
SCHEMA_BUDGET_TOKENS = 160
PLAIN_BUDGET_TOKENS = 900
MAX_PAYLOAD_BYTES = 262144
MAX_PROMPT_TOKENS = 32768
USAGE_KEYS = ("prompt_tokens", "completion_tokens", "total_tokens")
LOCAL_PEER_EVIDENCE = "local_peer_and_mapped_file"


class TerminalRequest(NamedTuple):
    """Requête terminale canonique telle que la construit chat.generate()."""

    path: str
    body: str
    headers: dict
    max_completion_tokens: int


class TerminalResponse(NamedTuple):
    """Triplet (texte, usage normalisé, preuve d'identité), décomposable."""

    text: str
    usage: dict
    identity: dict

    @property
    def qualified(self) -> bool:
        return is_qualified_identity(self.identity)


Transport = Callable[[TerminalRequest], tuple]


def no_transport(request: TerminalRequest) -> tuple:
    raise Reject("Aucun transport raccordé : l'adaptateur n'ouvre jamais le réseau")


def build_request(
    messages, *, response_schema=None, max_tokens=None
) -> TerminalRequest:
    """Miroir exact du corps de requête construit par chat.generate()."""
    budget = (
        max_tokens
        if max_tokens is not None
        else (SCHEMA_BUDGET_TOKENS if response_schema else PLAIN_BUDGET_TOKENS)
    )
    body_dict = dict(
        model=MODEL,
        messages=messages,
        temperature=TEMPERATURE,
        max_tokens=budget,
        **(
            {"response_format": {"type": "json_object", "schema": response_schema}}
            if response_schema
            else {}
        ),
        stream=False,
        chat_template_kwargs={"enable_thinking": False},
    )
    try:
        body = chat.canonical(body_dict)
    except (TypeError, ValueError) as exc:
        raise Reject("Requête non sérialisable en JSON canonique") from exc
    return TerminalRequest(
        path=REQUEST_PATH,
        body=body,
        headers=dict(REQUEST_HEADERS),
        max_completion_tokens=budget,
    )


def is_qualified_identity(identity: Any) -> bool:
    """Vrai seulement pour la preuve locale attestée produite par chat.model_record."""
    return (
        isinstance(identity, dict)
        and identity.get("model") == MODEL
        and identity.get("model_evidence") == LOCAL_PEER_EVIDENCE
        and identity.get("expected_model_sha256") == MODEL_SHA
    )


def normalize_usage(usage: Any, *, max_completion_tokens: int) -> dict:
    """Usage normalisé : entiers non négatifs, bornés et cohérents, sinon refus."""
    if usage is None:
        return {}
    need(isinstance(usage, dict), "Usage de réponse non objet")
    normalized = {}
    for key in USAGE_KEYS:
        if key not in usage:
            continue
        value = usage[key]
        need(type(value) is int, f"Usage {key} non entier")
        need(value >= 0, f"Usage {key} négatif")
        normalized[key] = value
    need(
        normalized.get("completion_tokens", 0) <= max_completion_tokens,
        "Usage completion non borné par le budget de la requête",
    )
    need(
        normalized.get("prompt_tokens", 0) <= MAX_PROMPT_TOKENS,
        "Usage prompt non borné par l'enveloppe terminale",
    )
    if all(key in normalized for key in USAGE_KEYS):
        need(
            normalized["total_tokens"]
            == normalized["prompt_tokens"] + normalized["completion_tokens"],
            "Usage total incohérent avec ses composantes",
        )
    return normalized


def parse_terminal_response(
    status: Any, payload: Any, *, peer_seen: bool, max_completion_tokens: int
) -> TerminalResponse:
    """Valide une réponse transport et restitue texte, usage et preuve distincte."""
    need(
        type(status) is int and status == 200,
        f"Code HTTP {status!r} refusé par l'enveloppe terminale",
    )
    if isinstance(payload, bytes):
        try:
            payload = payload.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise Reject("Charge utile non décodable en UTF-8") from exc
    need(isinstance(payload, str), "Charge utile de transport non textuelle")
    need(
        len(payload.encode("utf-8")) <= MAX_PAYLOAD_BYTES,
        "JSON surdimensionné au-delà de la borne de lecture du transport",
    )
    try:
        result = json.loads(payload)
    except ValueError as exc:
        raise Reject("Charge utile de transport non JSON") from exc
    need(isinstance(result, dict), "Réponse JSON non objet")
    choices = result.get("choices")
    need(
        isinstance(choices, list) and len(choices) == 1,
        "Choix de réponse vide ou ambigu",
    )
    choice = choices[0]
    need(isinstance(choice, dict), "Choix de réponse non objet")
    need(
        choice.get("finish_reason") == "stop",
        f"finish_reason {choice.get('finish_reason')!r} refusé : fin non stop",
    )
    message = choice.get("message")
    need(isinstance(message, dict), "Message du choix absent")
    text = message.get("content")
    need(type(text) is str and text.strip(), "Réponse vide ou non textuelle")
    usage = normalize_usage(
        result.get("usage"), max_completion_tokens=max_completion_tokens
    )
    identity = chat.model_record(bool(peer_seen), result.get("model"))
    return TerminalResponse(text=text, usage=usage, identity=identity)


def m02_qualification(outcome: Any) -> dict:
    """Refuse toute identité non attestée ; restitue la preuve attestée sinon."""
    identity = outcome.identity if isinstance(outcome, TerminalResponse) else outcome
    need(
        is_qualified_identity(identity),
        "Identité de modèle non attestée : réponse lisible mais non qualifiée M02",
    )
    return dict(identity)


def generate(
    messages, *, response_schema=None, max_tokens=None, transport: Transport | None = None
) -> TerminalResponse:
    """Chemin generate() -> validation, sans réseau, transport injecté."""
    request = build_request(
        messages, response_schema=response_schema, max_tokens=max_tokens
    )
    outcome = (transport or no_transport)(request)
    need(
        isinstance(outcome, tuple) and len(outcome) in (2, 3),
        "Transport synthétique mal formé",
    )
    status, payload = outcome[0], outcome[1]
    peer_seen = bool(outcome[2]) if len(outcome) == 3 else False
    return parse_terminal_response(
        status,
        payload,
        peer_seen=peer_seen,
        max_completion_tokens=request.max_completion_tokens,
    )
