"""Tests OWNER-20261227-G — adaptateur de présentation des réponses de ``Handler.reply``.

Nominal et négatif pour
``candidate_next/m05/owner_1227g_conversation_handler_response_media_fixture.py``.
Déterministe, local, standard lib uniquement : aucun réseau, aucune session
réelle, aucune écriture hors de ce répertoire. Les cadres synthétiques sont
 produits par la ``Handler.reply`` versionnée elle-même, puis décodés par
 ``present``. Depuis la racine du dépôt :

    python3 -m unittest discover -s candidate_next/m05 -p test_owner_1227g_conversation_handler_response_media_fixture.py
"""
from __future__ import annotations

import ast
import sys
import unittest
from http import HTTPStatus
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import owner_1227g_conversation_handler_response_media_fixture as m  # noqa: E402

CHAT = m.versioned_chat()
SOURCE = (HERE.parents[1] / "deploy" / "conversation" / "chat.py").resolve()
GUARDS = list(m.REPLY_GUARDS.items())


def phrase(status: int) -> str:
    try:
        return HTTPStatus(status).phrase
    except ValueError:
        return ""


def frame(status=200, headers=(), body=b""):
    """Cadre HTTP minimal pour les négatifs que ``render_reply`` ne peut pas produire."""
    lines = ["HTTP/1.0 {} {}\r\n".format(status, phrase(status))]
    lines += ["{}: {}\r\n".format(name, value) for name, value in headers]
    return "".join(lines).encode("latin-1") + b"\r\n" + body


def json_frame(raw, *, content_type="application/json; charset=utf-8"):
    """Corps ``bytes`` libre, avec les en-têtes exacts que ``reply`` émettrait."""
    headers = (
        [("Content-Type", content_type)]
        + GUARDS
        + [("Content-Length", str(len(raw)))]
    )
    return frame(200, headers, raw)


def declared_of(raw: bytes) -> int:
    """Octets de corps annoncés par ``Content-Length`` du cadre ``raw``."""
    separator = raw.index(b"\r\n\r\n")
    return len(raw) - separator - 4


class Case(unittest.TestCase):
    def present(self, raw):
        return m.present(raw)

    def refusal(self, raw, reason):
        with self.assertRaises(m.Refusal) as ctx:
            m.present(raw)
        self.assertEqual(ctx.exception.reason, reason, ctx.exception)
        self.assertEqual(str(ctx.exception).split(":", 1)[0], reason)
        return ctx.exception


class VersionedContractTests(unittest.TestCase):
    """Le candidat est branché sur la source versionnée, pas sur un double reconstruit."""

    def test_loaded_module_is_the_versioned_source(self):
        self.assertTrue(SOURCE.is_file())
        self.assertEqual(Path(CHAT.__file__).resolve(), SOURCE)
        self.assertTrue(callable(CHAT.Handler.reply))
        self.assertEqual(CHAT.Handler.reply.__qualname__, "Handler.reply")

    def test_reply_contract_pins_in_versioned_source(self):
        text = SOURCE.read_text(encoding="utf-8")
        start = text.index("    def reply(self")
        end = text.index("    def do_GET(self)", start)
        reply_body = text[start:end]
        pins = (
            'def reply(self, status, data, mime="application/json", cookie=None, out_cookie=None):',
            "body = data if isinstance(data, bytes) else canonical(data).encode()",
            'self.send_header("Content-Type", mime + "; charset=utf-8")',
            'self.send_header("Cache-Control", "no-store")',
            'self.send_header("X-Content-Type-Options", "nosniff")',
            'self.send_header("Referrer-Policy", "no-referrer")',
            "\"default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'\"",
            'secure = "; Secure" if self.effective_host == DOMAIN else ""',
            'self.send_header("Content-Length", str(len(body)))',
            "self.end_headers()",
            "self.wfile.write(body)",
        )
        for pin in pins:
            with self.subTest(pin=pin):
                self.assertIn(pin, reply_body)

    def test_rendered_frame_is_the_reply_wire_format(self):
        payload = {"threads": [], "turns": [], "expires": 1767000000}
        raw = m.render_reply(200, payload)
        head, separator, body = raw.partition(b"\r\n\r\n")
        self.assertEqual(separator, b"\r\n\r\n")
        lines = head.decode("latin-1").split("\r\n")
        self.assertTrue(lines[0].startswith("HTTP/1.0 200 OK"), lines[0])
        self.assertEqual(lines[1], "Content-Type: application/json; charset=utf-8")
        for name, value in GUARDS:
            self.assertIn("{}: {}".format(name, value), lines)
        self.assertIn("Content-Length: {}".format(len(body)), lines)
        self.assertEqual(body, CHAT.canonical(payload).encode("utf-8"))
        # Aucun transport : pas de Server/Date, hors périmètre de présentation.
        self.assertFalse([line for line in lines if line.startswith(("Server:", "Date:"))])


class PositivePresentationTests(Case):
    """Réponse JSON et texte : type, longueur observée, charge utile."""

    def test_json_message_type_and_observed_length(self):
        payload = {"ok": True, "threads": []}
        msg = self.present(m.render_reply(200, payload))
        self.assertEqual(msg.schema, m.SCHEMA)
        self.assertEqual(msg.status, 200)
        self.assertEqual(msg.media_type, "application/json")
        self.assertEqual(msg.charset, "utf-8")
        self.assertEqual(msg.kind, "json")
        self.assertFalse(msg.error)
        self.assertEqual(msg.payload, payload)
        self.assertEqual(msg.declared_length, msg.observed_length)
        self.assertEqual(
            msg.observed_length, len(CHAT.canonical(payload).encode("utf-8"))
        )

    def test_json_bytes_passthrough_is_not_reserialized(self):
        body = b'{"a":1}'
        msg = self.present(m.render_reply(200, body, "application/json"))
        self.assertEqual(msg.payload, {"a": 1})
        self.assertEqual(msg.observed_length, len(body))
        self.assertEqual(msg.declared_length, len(body))

    def test_text_routes_are_distinguished_from_json(self):
        samples = {
            "text/html": "<!doctype html>\n<title>JARVIS — café</title>\n",
            "text/javascript": "export const turn = \"é\";\n",
            "text/css": "body{color:#111}\n",
        }
        for mime, text in samples.items():
            with self.subTest(mime=mime):
                data = text.encode("utf-8")  # octets déjà formés, comme handle_request
                msg = self.present(m.render_reply(200, data, mime))
                self.assertEqual(msg.kind, "text")
                self.assertEqual(msg.media_type, mime)
                self.assertEqual(msg.charset, "utf-8")
                self.assertEqual(msg.payload, text)
                self.assertEqual(msg.observed_length, len(data))
                self.assertEqual(msg.declared_length, len(data))
                self.assertFalse(msg.error)

    def test_observed_length_counts_bytes_not_characters(self):
        payload = {"t": "café ☕"}
        msg = self.present(m.render_reply(200, payload))
        self.assertEqual(msg.observed_length, len(CHAT.canonical(payload).encode("utf-8")))
        self.assertGreater(msg.observed_length, len(payload["t"]))
        self.assertEqual(msg.declared_length, msg.observed_length)

    def test_error_statuses_still_present_one_valid_json_message(self):
        cases = (
            (403, {"error": "Accès refusé"}),
            (404, {"error": "Conversation indisponible", "code": "THREAD_UNAVAILABLE"}),
            (409, {"error": "File pleine"}),
            (400, {"error": "Requête non traitée. Vérifie le fil avant de réessayer."}),
        )
        for status, payload in cases:
            with self.subTest(status=status):
                msg = self.present(m.render_reply(status, payload))
                self.assertEqual(msg.status, status)
                self.assertTrue(msg.error)
                self.assertEqual(msg.kind, "json")
                self.assertEqual(msg.payload, payload)
                self.assertEqual(msg.observed_length, msg.declared_length)

    def test_unknown_status_phrase_is_tolerated(self):
        msg = self.present(m.render_reply(599, {"error": "hors enum"}))
        self.assertEqual(msg.status, 599)
        self.assertTrue(msg.error)
        self.assertEqual(msg.payload, {"error": "hors enum"})

    def test_cookies_are_rendered_by_reply_and_ignored_by_presentation(self):
        domain_raw = m.render_reply(
            200, {"ok": True}, cookie="tok-jarvis", out_cookie="1",
            effective_host=CHAT.DOMAIN,
        )
        domain_head = domain_raw.partition(b"\r\n\r\n")[0].decode("latin-1")
        self.assertTrue(
            any(
                line.startswith(
                    "Set-Cookie: jarvis=tok-jarvis; HttpOnly; SameSite=Strict; Path=/; Max-Age="
                )
                for line in domain_head.split("\r\n")
            ),
            domain_head,
        )
        self.assertTrue(
            any(
                line.startswith(
                    "Set-Cookie: jarvis_out=1; HttpOnly; SameSite=Strict; Path=/; Max-Age=86400; Secure"
                )
                for line in domain_head.split("\r\n")
            ),
            domain_head,
        )
        # Présentation sans session : Set-Cookie n'est ni lu ni consommé.
        msg = self.present(domain_raw)
        self.assertEqual(msg.payload, {"ok": True})

        local_raw = m.render_reply(
            200, {"ok": True}, cookie="tok-jarvis", effective_host=m.REPLY_HOST
        )
        local_head = local_raw.partition(b"\r\n\r\n")[0].decode("latin-1")
        self.assertIn("Set-Cookie: jarvis=tok-jarvis;", local_head)
        self.assertNotIn("; Secure", local_head)
        self.assertEqual(self.present(local_raw).payload, {"ok": True})

    def test_header_lookup_is_case_insensitive(self):
        payload = {"ok": True}
        raw = CHAT.canonical(payload).encode()
        headers = [("content-type", "application/json; charset=utf-8")]
        headers += [(name.lower(), value) for name, value in GUARDS]
        headers += [("content-length", str(len(raw)))]
        msg = self.present(frame(200, headers, raw))
        self.assertEqual(msg.payload, payload)
        self.assertEqual(msg.observed_length, len(raw))


class NegativePresentationTests(Case):
    """Type media inattendu ou corps tronqué : jamais un message valide."""

    def test_unexpected_media_type_image_is_refused(self):
        raw = m.render_reply(200, b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR", "image/png")
        exc = self.refusal(raw, m.UNEXPECTED_MEDIA)
        self.assertEqual(exc.detail, "image/png")

    def test_unexpected_media_type_binary_is_refused(self):
        exc = self.refusal(
            m.render_reply(200, b"\x00\x01binary", "application/octet-stream"),
            m.UNEXPECTED_MEDIA,
        )
        self.assertEqual(exc.detail, "application/octet-stream")

    def test_truncated_body_is_not_a_valid_message(self):
        raw = m.render_reply(200, {"ok": True, "data": "x" * 80})
        declared = declared_of(raw)
        exc = self.refusal(raw[:-5], m.TRUNCATED_BODY)
        self.assertEqual(exc.detail, "obs={} decl={}".format(declared - 5, declared))

    def test_truncated_json_body_is_refused_even_when_consistent(self):
        # Déclaré cohérent mais contenu coupé : la longueur seule ne suffit pas.
        exc = self.refusal(json_frame(b'{"a":'), m.INVALID_JSON)
        self.assertEqual(exc.reason, m.INVALID_JSON)

    def test_missing_header_body_separator_is_refused(self):
        self.refusal(b"HTTP/1.0 200 OK\r\nContent-Length: 2", m.MALFORMED_FRAME)

    def test_excess_body_is_refused(self):
        raw = m.render_reply(200, {"ok": True})
        declared = declared_of(raw)
        exc = self.refusal(raw + b"xx", m.EXCESS_BODY)
        self.assertEqual(exc.detail, "obs={} decl={}".format(declared + 2, declared))

    def test_missing_content_length_is_refused(self):
        headers = [("Content-Type", "application/json; charset=utf-8")] + GUARDS
        exc = self.refusal(frame(200, headers, b"{}"), m.MISSING_LENGTH)
        self.assertEqual(exc.detail, "content-length")

    def test_non_numeric_content_length_is_refused(self):
        headers = [
            ("Content-Type", "application/json; charset=utf-8"),
            *GUARDS,
            ("Content-Length", "12a"),
        ]
        exc = self.refusal(frame(200, headers, b"{}"), m.MISSING_LENGTH)
        self.assertEqual(exc.detail, "12a")

    def test_missing_content_type_is_refused(self):
        headers = [*GUARDS, ("Content-Length", "2")]
        exc = self.refusal(frame(200, headers, b"{}"), m.MISSING_MEDIA_TYPE)
        self.assertEqual(exc.detail, "content-type")

    def test_duplicate_content_type_is_refused(self):
        headers = [
            ("Content-Type", "application/json; charset=utf-8"),
            ("Content-Type", "text/plain; charset=utf-8"),
            *GUARDS,
            ("Content-Length", "2"),
        ]
        exc = self.refusal(frame(200, headers, b"{}"), m.AMBIGUOUS_HEADER)
        self.assertEqual(exc.detail, "content-type")

    def test_non_utf8_charset_is_refused(self):
        exc = self.refusal(json_frame(b'{"a":1}', content_type="application/json; charset=latin-1"),
                           m.UNEXPECTED_CHARSET)
        self.assertEqual(exc.detail, "latin-1")

    def test_absent_charset_is_refused(self):
        exc = self.refusal(json_frame(b'{"a":1}', content_type="application/json"),
                           m.UNEXPECTED_CHARSET)
        self.assertEqual(exc.detail, "absent")

    def test_duplicated_charset_is_refused(self):
        self.refusal(
            json_frame(
                b'{"a":1}',
                content_type="application/json; charset=utf-8; CHARSET=UTF-8",
            ),
            m.UNEXPECTED_CHARSET,
        )

    def test_missing_reply_guard_is_refused(self):
        headers = [
            ("Content-Type", "application/json; charset=utf-8"),
            *[(n, v) for n, v in GUARDS if n != "X-Content-Type-Options"],
            ("Content-Length", "2"),
        ]
        exc = self.refusal(frame(200, headers, b"{}"), m.MISSING_REPLY_GUARD)
        self.assertEqual(exc.detail, "X-Content-Type-Options")

    def test_modified_reply_guard_is_refused(self):
        headers = [
            ("Content-Type", "application/json; charset=utf-8"),
            *[(n, "default-src *" if n == "Content-Security-Policy" else v) for n, v in GUARDS],
            ("Content-Length", "2"),
        ]
        exc = self.refusal(frame(200, headers, b"{}"), m.MISSING_REPLY_GUARD)
        self.assertEqual(exc.detail, "Content-Security-Policy")

    def test_duplicate_reply_guard_is_refused(self):
        headers = [
            ("Content-Type", "application/json; charset=utf-8"),
            *GUARDS,
            ("Cache-Control", "public"),
            ("Content-Length", "2"),
        ]
        exc = self.refusal(frame(200, headers, b"{}"), m.AMBIGUOUS_HEADER)
        self.assertEqual(exc.detail, "Cache-Control")

    def test_bad_status_line_is_refused(self):
        self.refusal(b"200 OK\r\n\r\n{}", m.MALFORMED_FRAME)

    def test_header_line_without_colon_is_refused(self):
        self.refusal(b"HTTP/1.0 200 OK\r\nBadHeader\r\n\r\n{}", m.MALFORMED_FRAME)

    def test_header_name_with_space_is_refused(self):
        self.refusal(b"HTTP/1.0 200 OK\r\nContent Type: x\r\n\r\n{}", m.MALFORMED_FRAME)

    def test_non_canonical_json_is_refused(self):
        # Valide pour un client laxiste, mais jamais émis par reply/canonical.
        exc = self.refusal(json_frame(b'{"a": 1}'), m.NONCANONICAL_JSON)
        self.assertEqual(exc.detail, "corps non emis par canonical")

    def test_duplicate_json_key_is_refused(self):
        self.refusal(json_frame(b'{"a":1,"a":2}'), m.NONCANONICAL_JSON)

    def test_non_finite_json_is_refused(self):
        self.refusal(json_frame(b"NaN"), m.INVALID_JSON)

    def test_invalid_utf8_json_is_refused(self):
        exc = self.refusal(json_frame(b'{"a":"\xff"}'), m.INVALID_JSON)
        self.assertEqual(exc.detail, "octets non utf-8")

    def test_invalid_utf8_text_is_refused(self):
        headers = [
            ("Content-Type", "text/html; charset=utf-8"),
            *GUARDS,
            ("Content-Length", "2"),
        ]
        exc = self.refusal(frame(200, headers, b"\xff\xfe"), m.INVALID_TEXT)
        self.assertEqual(exc.detail, "octets non utf-8")

    def test_input_not_bytes_is_refused(self):
        for value in ("HTTP/1.0 200 OK", None, 7, {"ok": True}, ["x"]):
            with self.subTest(value=value):
                exc = self.refusal(value, m.INPUT_INVALID)
                self.assertEqual(exc.detail, type(value).__name__)

    def test_unserializable_reply_data_is_refused(self):
        for value in (float("nan"), object()):
            with self.subTest(value=value):
                with self.assertRaises(m.Refusal) as ctx:
                    m.render_reply(200, value)
                self.assertEqual(ctx.exception.reason, m.INPUT_INVALID)


class CandidateGuardRailTests(unittest.TestCase):
    """Le candidat reste isolé : standard lib, aucun accès réseau direct."""

    BANNED_MODULES = {
        "socket",
        "socketserver",
        "ssl",
        "urllib",
        "ftplib",
        "smtplib",
        "http.client",
        "requests",
        "subprocess",
    }

    def test_candidate_imports_no_network_module(self):
        tree = ast.parse(Path(m.__file__).read_text(encoding="utf-8"))
        found = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            else:
                continue
            for name in names:
                if name in self.BANNED_MODULES or name.split(".")[0] in self.BANNED_MODULES:
                    found.add(name)
        self.assertEqual(found, set())

    def test_candidate_state_is_pure(self):
        # Aucune session, aucune mémoire de conversation : deux appels identiques
        # rendent exactement le même cadre et le même message.
        first = m.render_reply(200, {"ok": True})
        second = m.render_reply(200, {"ok": True})
        self.assertEqual(first, second)
        self.assertEqual(m.present(first), m.present(second))


if __name__ == "__main__":
    unittest.main()
