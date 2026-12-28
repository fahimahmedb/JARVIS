"""Candidat M05 (OWNER-20261227-G) — adaptateur de présentation des réponses de ``Handler.reply``.

Mission : lire ``Handler.reply`` dans la source versionnée
``deploy/conversation/chat.py`` puis rendre le **type de réponse** et sa
**longueur** dans un client de conversation, sur réponses HTTP *synthétiques*.

Contrat réel réutilisé (``Handler.reply``, deploy/conversation/chat.py) :

* corps     : ``data`` déjà ``bytes``, sinon ``canonical(data).encode()`` ;
* type      : ``Content-Type: <mime>; charset=utf-8`` (toujours ``utf-8``) ;
* longueur  : ``Content-Length: str(len(body))`` — octets observés, pas de caractère ;
* garde-fous : ``Cache-Control: no-store``, ``X-Content-Type-Options: nosniff``,
  ``Referrer-Policy: no-referrer`` et ``Content-Security-Policy: default-src 'self'; ...`` ;
* statut    : ligne ``HTTP/1.0 <code> <phrase>`` (BaseHTTPRequestHandler) ;
* cookies   : ``Set-Cookie`` ``jarvis`` / ``jarvis_out``, ``; Secure`` seulement
  pour ``effective_host == DOMAIN``.

Deux surfaces, aucune incompatibilité inventée :

``render_reply(status, data, mime=..., ...)``
    Cadre synthétique produit en exécutant la **vraie** ``Handler.reply``
    versionnée sur un enregistreur de transport en mémoire (``send_response``,
    ``send_header``, ``end_headers``, ``wfile``). Aucune socket, aucun fichier,
    aucune session : ``Server``/``Date`` (ajoutés par le vrai handler) sont hors
    périmètre de présentation et ne sont pas émis.

``present(raw_frame)``
    Adaptateur de présentation : décode un cadre et rend un ``PresentedMessage``
    portant ``kind`` (``json`` vs ``text``), ``media_type``, ``charset``,
    ``declared_length``/``observed_length`` (octets) et la charge utile décodée.
    ``Set-Cookie`` est ignoré : la présentation ne consomme aucune session.

Refus (``Refusal.reason``), jugés du plus structural au plus contenu ; le premier
rencontré est rapporté. Un doublon d'en-tête singleton est jugé ``AMBIGUOUS_HEADER``
au moment où cet en-tête est examiné (type, garde-fou ou longueur) :

 1. ``INPUT_INVALID``         - argument non octet (ou ``render_reply`` avec une
                                 valeur non sérialisable : NaN, objet) ;
 2. ``MALFORMED_FRAME``       - séparateur ``\\r\\n\\r\\n``, ligne de statut ou
                                 ligne d'en-tête illisible ;
 3. ``MISSING_MEDIA_TYPE``    - ``Content-Type`` absent ;
 4. ``UNEXPECTED_CHARSET``    - ``charset`` absent, dupliqué ou != ``utf-8`` ;
 5. ``UNEXPECTED_MEDIA``      - ni ``application/json`` ni ``text/*`` (image, binaire…) ;
 6. ``MISSING_REPLY_GUARD``   - garde-fou ``reply`` absent ou modifié ;
 7. ``MISSING_LENGTH``        - ``Content-Length`` absent ou non numérique ;
 8. ``TRUNCATED_BODY`` / ``EXCESS_BODY`` - octets observés != octets déclarés ;
 9. ``INVALID_JSON`` / ``NONCANONICAL_JSON`` / ``INVALID_TEXT`` - corps non
    interprétable, non canonique (donc jamais émis par ``reply``) ou non utf-8.

Hors périmètre : réseau, session/cookie réels, ``Server``/``Date``, production,
déploiement, toute qualification produit. Standard lib uniquement, déterministe,
local, exécutable seul (voir ``test_owner_1227g_conversation_handler_response_media_fixture.py``).
"""

from __future__ import annotations

import io
import json
import os
import re
import sys
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path
from typing import Any

SCHEMA = "M05-OWNER-1227G-HANDLER-REPLY-PRESENTATION/1"

JSON_MIME = "application/json"
CHARSET = "utf-8"
#: Membre de ``chat.HOSTS`` hors ``chat.DOMAIN`` : ``reply`` n'ajoute pas ``; Secure``.
REPLY_HOST = "localhost:18765"

#: Valeurs exactes émises par ``Handler.reply`` (source versionnée).
REPLY_GUARDS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": (
        "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; "
        "form-action 'self'; object-src 'none'"
    ),
}

# --- refus -----------------------------------------------------------------
INPUT_INVALID = "INPUT_INVALID"
MALFORMED_FRAME = "MALFORMED_FRAME"
AMBIGUOUS_HEADER = "AMBIGUOUS_HEADER"
MISSING_MEDIA_TYPE = "MISSING_MEDIA_TYPE"
UNEXPECTED_CHARSET = "UNEXPECTED_CHARSET"
UNEXPECTED_MEDIA = "UNEXPECTED_MEDIA"
MISSING_REPLY_GUARD = "MISSING_REPLY_GUARD"
MISSING_LENGTH = "MISSING_LENGTH"
TRUNCATED_BODY = "TRUNCATED_BODY"
EXCESS_BODY = "EXCESS_BODY"
INVALID_JSON = "INVALID_JSON"
NONCANONICAL_JSON = "NONCANONICAL_JSON"
INVALID_TEXT = "INVALID_TEXT"
VERSIONED_SOURCE_MISSING = "VERSIONED_SOURCE_MISSING"
VERSIONED_SOURCE_UNAVAILABLE = "VERSIONED_SOURCE_UNAVAILABLE"
VERSIONED_SOURCE_MISMATCH = "VERSIONED_SOURCE_MISMATCH"

__all__ = [
    "SCHEMA",
    "JSON_MIME",
    "CHARSET",
    "REPLY_HOST",
    "REPLY_GUARDS",
    "Refusal",
    "PresentedMessage",
    "versioned_chat",
    "render_reply",
    "present",
    "INPUT_INVALID",
    "MALFORMED_FRAME",
    "AMBIGUOUS_HEADER",
    "MISSING_MEDIA_TYPE",
    "UNEXPECTED_CHARSET",
    "UNEXPECTED_MEDIA",
    "MISSING_REPLY_GUARD",
    "MISSING_LENGTH",
    "TRUNCATED_BODY",
    "EXCESS_BODY",
    "INVALID_JSON",
    "NONCANONICAL_JSON",
    "INVALID_TEXT",
    "VERSIONED_SOURCE_MISSING",
    "VERSIONED_SOURCE_UNAVAILABLE",
    "VERSIONED_SOURCE_MISMATCH",
]


class Refusal(RuntimeError):
    """Refus déterministe : ``reason`` identifie la cause jugée, ``detail`` la valeur."""

    def __init__(self, reason: str, detail: str = "") -> None:
        self.reason = reason
        self.detail = str(detail)
        super().__init__(reason + ((":" + self.detail) if self.detail else ""))


@dataclass(frozen=True)
class PresentedMessage:
    """Rendu déterministe d'une réponse ``reply`` pour un client de conversation."""

    schema: str
    status: int
    media_type: str
    charset: str
    kind: str                 # "json" | "text"
    declared_length: int      # en-tête Content-Length, en octets
    observed_length: int      # octets réellement présents dans le cadre
    payload: Any              # objet/liste JSON, ou texte utf-8
    error: bool               # status >= 400


_CONVERSATION_DIR = Path(__file__).resolve().parents[2] / "deploy" / "conversation"
_VERSIONED = None


def versioned_chat():
    """Charge ``deploy/conversation/chat.py`` (source versionnée) sans écriture ni réseau.

    REUSE : ``render_reply`` exécute la fonction ``Handler.reply`` réelle et
    ``present`` compare le corps à la sérialisation ``canonical`` réelle.
    ``chat.py`` ne crée aucun fichier à l'import ; le ``umask`` qu'il impose est
    restauré, et l'entrée ``sys.path`` ajoutée est retirée après l'import.
    """
    global _VERSIONED
    if _VERSIONED is not None:
        return _VERSIONED
    expected = (_CONVERSATION_DIR / "chat.py").resolve()
    if not expected.is_file():
        raise Refusal(VERSIONED_SOURCE_MISSING, str(expected))
    previous_umask = os.umask(0o077)
    entry = str(_CONVERSATION_DIR)
    added = entry not in sys.path
    try:
        if added:
            sys.path.insert(0, entry)
        import chat as versioned
    except Exception as exc:
        raise Refusal(
            VERSIONED_SOURCE_UNAVAILABLE, f"{type(exc).__name__}: {exc}"
        ) from exc
    finally:
        if added and entry in sys.path:
            sys.path.remove(entry)
        os.umask(previous_umask)
    loaded = Path(getattr(versioned, "__file__", "") or "").resolve()
    if loaded != expected:
        raise Refusal(VERSIONED_SOURCE_MISMATCH, str(loaded))
    _VERSIONED = versioned
    return versioned


class _ReplyRecorder:
    """Transport mémoire pour ``Handler.reply`` : ni socket, ni fichier, ni session.

    ``reply`` n'utilise que ``send_response``/``send_header``/``end_headers`` et
    ``wfile`` : l'ordre réel (ligne de statut, en-têtes dans l'ordre d'appel,
    séparateur, corps) est conservé ; ``Server``/``Date`` du vrai
    ``BaseHTTPRequestHandler`` restent hors périmètre.
    """

    protocol_version = "HTTP/1.0"

    def __init__(self, effective_host: str) -> None:
        self.effective_host = effective_host
        self.wfile = io.BytesIO()
        self._status = None
        self._headers = []

    def send_response(self, status, message=None):
        self._status = int(status)

    def send_header(self, name, value):
        self._headers.append((name, value))

    def end_headers(self):
        pass

    def frame(self) -> bytes:
        if self._status is None:
            raise Refusal(MALFORMED_FRAME, "aucune réponse émise")
        try:
            phrase = HTTPStatus(self._status).phrase
        except ValueError:
            phrase = ""
        lines = ["{} {} {}\r\n".format(self.protocol_version, self._status, phrase)]
        lines += ["{}: {}\r\n".format(name, value) for name, value in self._headers]
        return "".join(lines).encode("latin-1") + b"\r\n" + self.wfile.getvalue()


def render_reply(
    status,
    data,
    mime=JSON_MIME,
    *,
    cookie=None,
    out_cookie=None,
    effective_host=REPLY_HOST,
):
    """Cadre HTTP synthétique produit par la **vraie** ``Handler.reply`` versionnée.

    ``data`` suit le contrat ``reply`` : octets déjà formés, sinon
    ``canonical(data)``. ``cookie``/``out_cookie`` suivent aussi ``reply``
    (``; Secure`` seulement si ``effective_host`` vaut ``chat.DOMAIN``).
    Aucune socket, aucun fichier, aucune session réelle.
    """
    chat = versioned_chat()
    recorder = _ReplyRecorder(effective_host)
    try:
        chat.Handler.reply(recorder, status, data, mime, cookie, out_cookie)
    except (TypeError, ValueError) as exc:
        raise Refusal(INPUT_INVALID, f"{type(exc).__name__}: {exc}") from exc
    return recorder.frame()


def present(raw) -> PresentedMessage:
    """Rend le type et la longueur d'un cadre ``reply`` synthétique, ou refuse.

    Voir le module pour l'ordre de jugement des refus ; ``observed_length`` est
    toujours le nombre d'octets réellement présents dans le cadre.
    """
    if not isinstance(raw, (bytes, bytearray, memoryview)):
        raise Refusal(INPUT_INVALID, type(raw).__name__)
    frame = bytes(raw)
    separator = frame.find(b"\r\n\r\n")
    if separator < 0:
        raise Refusal(MALFORMED_FRAME, "separateur d'en-tetes absent")
    head, body = frame[:separator], frame[separator + 4 :]
    lines = head.split(b"\r\n")
    status = _status(lines[0])
    headers = _headers(lines[1:])
    media_type, charset = _media(headers)
    _guards(headers)
    declared = _length(headers)
    observed = len(body)
    if observed < declared:
        raise Refusal(TRUNCATED_BODY, f"obs={observed} decl={declared}")
    if observed > declared:
        raise Refusal(EXCESS_BODY, f"obs={observed} decl={declared}")
    kind = "json" if media_type == JSON_MIME else "text"
    return PresentedMessage(
        schema=SCHEMA,
        status=status,
        media_type=media_type,
        charset=charset,
        kind=kind,
        declared_length=declared,
        observed_length=observed,
        payload=_payload(kind, body),
        error=status >= 400,
    )


# --- décodage (jugement dans l'ordre documenté du module) -------------------


def _status(line: bytes) -> int:
    text = line.decode("latin-1")
    match = re.fullmatch(r"HTTP/1\.\d (\d{3})(?: .*)?", text)
    if not match:
        raise Refusal(MALFORMED_FRAME, text or "ligne de statut vide")
    return int(match.group(1))


def _headers(lines) -> dict:
    parsed = {}
    for line in lines:
        text = line.decode("latin-1")
        if ":" not in text:
            raise Refusal(MALFORMED_FRAME, text or "ligne vide")
        name, value = text.split(":", 1)
        name = name.strip()
        if not name or any(ch in name for ch in " \t"):
            raise Refusal(MALFORMED_FRAME, text)
        parsed.setdefault(name.lower(), []).append(value.strip())
    return parsed


def _single(headers: dict, key: str, missing: str, label: str | None = None) -> str:
    values = headers.get(key)
    if not values:
        raise Refusal(missing, label or key)
    if len(values) > 1:
        raise Refusal(AMBIGUOUS_HEADER, label or key)
    return values[0]


def _media(headers: dict):
    raw = _single(headers, "content-type", MISSING_MEDIA_TYPE)
    parts = [part.strip() for part in raw.split(";")]
    media = parts[0].lower()
    charsets = []
    for parameter in parts[1:]:
        if "=" not in parameter:
            raise Refusal(UNEXPECTED_CHARSET, parameter)
        name, value = parameter.split("=", 1)
        if name.strip().lower() == "charset":
            charsets.append(value.strip())
    if len(charsets) != 1 or charsets[0].lower() != CHARSET:
        raise Refusal(UNEXPECTED_CHARSET, charsets[0].lower() if charsets else "absent")
    if media != JSON_MIME and not media.startswith("text/"):
        raise Refusal(UNEXPECTED_MEDIA, media or "vide")
    return media, charsets[0].lower()


def _guards(headers: dict) -> None:
    for name, expected in REPLY_GUARDS.items():
        actual = _single(headers, name.lower(), MISSING_REPLY_GUARD, name)
        if actual != expected:
            raise Refusal(MISSING_REPLY_GUARD, name)


def _length(headers: dict) -> int:
    raw = _single(headers, "content-length", MISSING_LENGTH)
    if not re.fullmatch(r"\d+", raw):
        raise Refusal(MISSING_LENGTH, raw)
    return int(raw)


def _payload(kind: str, body: bytes):
    if kind == "text":
        try:
            return body.decode(CHARSET)
        except UnicodeDecodeError as exc:
            raise Refusal(INVALID_TEXT, "octets non utf-8") from exc
    try:
        text = body.decode(CHARSET)
    except UnicodeDecodeError as exc:
        raise Refusal(INVALID_JSON, "octets non utf-8") from exc
    try:
        value = json.loads(text)
    except ValueError as exc:
        raise Refusal(INVALID_JSON, str(exc)) from exc
    try:
        canonical = versioned_chat().canonical(value)
    except ValueError as exc:
        # json.loads admet NaN/Infinity, canonical(refus allow_nan=False) ne l'est pas.
        raise Refusal(INVALID_JSON, "valeur non finie") from exc
    if canonical != text:
        raise Refusal(NONCANONICAL_JSON, "corps non emis par canonical")
    return value
