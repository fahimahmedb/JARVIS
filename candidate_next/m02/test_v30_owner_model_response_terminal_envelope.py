"""Tests V30 — enveloppe terminale de réponse modèle (route d'inférence locale M02).

Tout est synthétique et en mémoire : transport injectable, aucun réseau,
aucun socket, aucune écriture, aucun appel de modèle réel. Exécution depuis
la racine du dépôt :

    python3 -m unittest discover -s candidate_next/m02 -p test_v30_owner_model_response_terminal_envelope.py
"""

from __future__ import annotations

import inspect
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v30_owner_model_response_terminal_envelope as envelope  # noqa: E402
import chat  # noqa: E402  contrat de base réel, consultation en lecture seule

TEXT = "Bonjour — voici la réponse synthétique Éé 汉字 🚀.\nSeconde ligne [1]."
USAGE = {"prompt_tokens": 21, "completion_tokens": 13, "total_tokens": 34}
ATTESTED = {
    "model": chat.MODEL,
    "model_evidence": "local_peer_and_mapped_file",
    "expected_model_sha256": chat.MODEL_SHA,
}
UNVERIFIED = {"model": None, "model_evidence": "unverified"}
MESSAGES = [{"role": "user", "content": "Bonjour"}]


def stop_choice(content=TEXT, finish_reason="stop"):
    return {
        "index": 0,
        "message": {"role": "assistant", "content": content},
        "finish_reason": finish_reason,
    }


def valid_body(**overrides):
    body = {
        "id": "chatcmpl-v30-synthetic",
        "object": "chat.completion",
        "created": 0,
        "model": chat.MODEL,
        "choices": [stop_choice()],
        "usage": dict(USAGE),
    }
    for key, value in overrides.items():
        body[key] = value
    return body


def payload(body=None):
    return chat.canonical(body if body is not None else valid_body()).encode("utf-8")


class TerminalEnvelopeTests(unittest.TestCase):
    maxDiff = None

    def generate_with(self, outcome, **kwargs):
        record = []

        def transport(request):
            record.append(request)
            return outcome

        response = envelope.generate(MESSAGES, transport=transport, **kwargs)
        return response, record

    def refuse(self, outcome, fragment=None, **kwargs):
        def transport(request):
            return outcome

        with self.assertRaises(chat.Reject) as caught:
            envelope.generate(MESSAGES, transport=transport, **kwargs)
        if fragment:
            self.assertIn(fragment, str(caught.exception))

    # --- chemin nominal generate() -> validation, sans réseau ---

    def test_valid_stop_response_preserves_unicode_text_and_distinct_proof(self):
        response, record = self.generate_with((200, payload(), True))
        self.assertEqual(len(record), 1)
        text, usage, identity = response  # triplet compatible chat.generate()
        self.assertEqual(text, TEXT)
        self.assertIn("汉字", text)
        self.assertIn("🚀", text)
        self.assertEqual(usage, USAGE)
        self.assertEqual(identity, ATTESTED)
        self.assertTrue(response.qualified)
        self.assertEqual(envelope.m02_qualification(response), ATTESTED)

    def test_valid_stop_response_accepts_textual_payload_with_multibyte_intact(self):
        response, _ = self.generate_with((200, chat.canonical(valid_body()), True))
        self.assertEqual(response.text, TEXT)
        self.assertEqual(response.usage, USAGE)
        self.assertEqual(response.identity, ATTESTED)

    def test_generate_request_mirrors_base_generate_contract(self):
        _, record = self.generate_with((200, payload(), True))
        request = record[0]
        self.assertEqual(request.path, "/v1/chat/completions")
        self.assertEqual(request.headers, {"Content-Type": "application/json"})
        body = json.loads(request.body)
        self.assertEqual(
            sorted(body),
            [
                "chat_template_kwargs",
                "max_tokens",
                "messages",
                "model",
                "stream",
                "temperature",
            ],
        )
        self.assertEqual(body["model"], chat.MODEL)
        self.assertEqual(body["temperature"], 0.2)
        self.assertIs(body["stream"], False)
        self.assertEqual(body["chat_template_kwargs"], {"enable_thinking": False})
        self.assertEqual(body["max_tokens"], envelope.PLAIN_BUDGET_TOKENS)
        self.assertEqual(request.max_completion_tokens, envelope.PLAIN_BUDGET_TOKENS)

    def test_request_body_is_canonical_and_keeps_unicode_unescaped(self):
        record = []

        def transport(request):
            record.append(request)
            return 200, payload(), True

        envelope.generate(
            [{"role": "user", "content": "Résumé Éé 汉字"}], transport=transport
        )
        body = record[0].body
        self.assertIn("Éé 汉字", body)
        self.assertEqual(body, chat.canonical(json.loads(body)))

    def test_schema_and_explicit_budgets_match_base_budgeting(self):
        cases = (
            ({"response_schema": {"type": "object"}}, envelope.SCHEMA_BUDGET_TOKENS),
            ({"max_tokens": 77}, 77),
        )
        for kwargs, expected in cases:
            with self.subTest(kwargs=kwargs):
                _, record = self.generate_with((200, payload(), True), **kwargs)
                self.assertEqual(json.loads(record[0].body)["max_tokens"], expected)
                self.assertEqual(record[0].max_completion_tokens, expected)
        _, record = self.generate_with(
            (200, payload(), True), response_schema={"type": "object"}
        )
        body = json.loads(record[0].body)
        self.assertEqual(
            body["response_format"],
            {"type": "json_object", "schema": {"type": "object"}},
        )

    def test_constants_and_semantics_are_pinned_to_base_source(self):
        source = inspect.getsource(chat.generate)
        self.assertIn('"/v1/chat/completions"', source)
        self.assertIn("temperature=0.2", source)
        self.assertIn("160 if response_schema else 900", source)
        self.assertIn("res.read(262144)", source)
        self.assertIn('choice["finish_reason"] == "stop"', source)
        record_source = inspect.getsource(chat.model_record)
        self.assertIn('"local_peer_and_mapped_file"', record_source)
        self.assertEqual(envelope.MAX_PAYLOAD_BYTES, 262144)
        self.assertEqual(envelope.SCHEMA_BUDGET_TOKENS, 160)
        self.assertEqual(envelope.PLAIN_BUDGET_TOKENS, 900)
        self.assertEqual(envelope.MODEL, chat.MODEL)
        self.assertEqual(envelope.MODEL_SHA, chat.MODEL_SHA)
        self.assertEqual(envelope.TEMPERATURE, 0.2)

    def test_identity_proof_is_produced_by_base_model_record(self):
        self.assertEqual(chat.model_record(True, chat.MODEL), ATTESTED)
        self.assertEqual(chat.model_record(False, chat.MODEL), UNVERIFIED)
        self.assertEqual(chat.model_record(True, "autre-modele"), UNVERIFIED)

    def test_missing_usage_normalizes_to_empty_dict(self):
        body = valid_body()
        body.pop("usage")
        response, _ = self.generate_with((200, payload(body), True))
        self.assertEqual(response.usage, {})

    def test_default_transport_never_opens_the_network(self):
        with self.assertRaises(chat.Reject) as caught:
            envelope.generate(MESSAGES)
        self.assertIn("réseau", str(caught.exception))

    def test_candidate_module_has_no_transport_primitives(self):
        for primitive in ("socket", "http", "ssl", "subprocess", "urllib"):
            self.assertNotIn(primitive, vars(envelope))

    # --- refus d'enveloppe : aucune sortie qualifiée ---

    def test_malformed_transport_outcome_refused(self):
        for outcome in (None, 200, ("200", b"{}", True), [200, b"{}", True]):
            with self.subTest(outcome=outcome):
                self.refuse(outcome)

    def test_http_error_status_refused(self):
        for status in (404, 500, 200.0):
            with self.subTest(status=status):
                self.refuse((status, payload(), True), fragment="Code HTTP")

    def test_truncated_length_finish_reason_refused(self):
        body = valid_body(choices=[stop_choice(finish_reason="length")])
        self.refuse((200, payload(body), True), fragment="finish_reason")

    def test_tool_calls_finish_reason_refused(self):
        body = valid_body(choices=[stop_choice(finish_reason="tool_calls")])
        self.refuse((200, payload(body), True), fragment="finish_reason")

    def test_missing_finish_reason_refused(self):
        body = valid_body(choices=[stop_choice(finish_reason=None)])
        self.refuse((200, payload(body), True), fragment="finish_reason")

    def test_empty_choices_refused(self):
        self.refuse((200, payload(valid_body(choices=[])), True), fragment="Choix")

    def test_ambiguous_two_choices_refused(self):
        body = valid_body(choices=[stop_choice(), stop_choice()])
        self.refuse((200, payload(body), True), fragment="Choix")

    def test_missing_choices_refused(self):
        body = valid_body()
        body.pop("choices")
        self.refuse((200, payload(body), True), fragment="Choix")

    def test_non_object_choice_refused(self):
        self.refuse((200, payload(valid_body(choices=["stop"])), True), fragment="Choix")

    def test_message_missing_refused(self):
        body = valid_body(choices=[{"index": 0, "finish_reason": "stop"}])
        self.refuse((200, payload(body), True), fragment="Message")

    def test_blank_or_non_textual_content_refused(self):
        for content in ("", "   \n\t ", None, 42, {"text": TEXT}):
            with self.subTest(content=content):
                body = valid_body(choices=[stop_choice(content=content)])
                self.refuse((200, payload(body), True), fragment="Réponse vide")

    def test_payload_not_json_refused(self):
        self.refuse((200, b"not json", True), fragment="non JSON")

    def test_json_non_object_top_level_refused(self):
        self.refuse((200, chat.canonical([valid_body()]).encode("utf-8"), True), fragment="non objet")
        self.refuse((200, chat.canonical("chaîne").encode("utf-8"), True), fragment="non objet")

    def test_undecodable_payload_refused(self):
        self.refuse((200, b"\xff\xfe{\x00", True), fragment="UTF-8")

    def test_oversized_json_refused(self):
        big = valid_body(pad="x" * (envelope.MAX_PAYLOAD_BYTES + 16))
        wire = chat.canonical(big).encode("utf-8")
        self.assertGreater(len(wire), envelope.MAX_PAYLOAD_BYTES)
        self.refuse((200, wire, True), fragment="surdimensionné")

    def test_non_object_usage_refused(self):
        self.refuse((200, payload(valid_body(usage=[1, 2])), True), fragment="non objet")

    def test_negative_usage_refused(self):
        for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
            with self.subTest(key=key):
                usage = dict(USAGE)
                usage[key] = -1
                self.refuse((200, payload(valid_body(usage=usage)), True), fragment="négatif")

    def test_non_integer_usage_refused(self):
        for value in ("12", 12.5, True, None):
            with self.subTest(value=value):
                usage = dict(USAGE)
                usage["prompt_tokens"] = value
                self.refuse((200, payload(valid_body(usage=usage)), True), fragment="non entier")

    def test_completion_usage_over_budget_refused(self):
        usage = dict(
            USAGE,
            completion_tokens=envelope.PLAIN_BUDGET_TOKENS + 1,
            total_tokens=USAGE["prompt_tokens"] + envelope.PLAIN_BUDGET_TOKENS + 1,
        )
        self.refuse((200, payload(valid_body(usage=usage)), True), fragment="borné")
        over = dict(USAGE, completion_tokens=51, total_tokens=USAGE["prompt_tokens"] + 51)
        self.refuse(
            (200, payload(valid_body(usage=over)), True),
            fragment="borné",
            max_tokens=50,
        )

    def test_inconsistent_total_usage_refused(self):
        usage = {"prompt_tokens": 21, "completion_tokens": 13, "total_tokens": 999}
        self.refuse((200, payload(valid_body(usage=usage)), True), fragment="incohérent")

    # --- identité de modèle : réponse lisible distincte du résultat qualifié ---

    def test_unattested_identity_stays_readable_but_refuses_qualification(self):
        response, _ = self.generate_with((200, payload(), False))
        self.assertEqual(response.text, TEXT)
        self.assertEqual(response.usage, USAGE)
        self.assertEqual(response.identity, UNVERIFIED)
        self.assertFalse(response.qualified)
        with self.assertRaises(chat.Reject) as caught:
            envelope.m02_qualification(response)
        self.assertIn("non attestée", str(caught.exception))

    def test_reported_model_mismatch_not_qualified(self):
        body = valid_body(model="impostor-8B")
        response, _ = self.generate_with((200, payload(body), True))
        self.assertEqual(response.text, TEXT)
        self.assertEqual(response.identity, UNVERIFIED)
        self.assertFalse(response.qualified)
        with self.assertRaises(chat.Reject):
            envelope.m02_qualification(response.identity)

    def test_attested_identity_is_the_only_qualified_proof(self):
        self.assertTrue(envelope.is_qualified_identity(ATTESTED))
        self.assertFalse(envelope.is_qualified_identity(UNVERIFIED))
        self.assertEqual(envelope.m02_qualification(ATTESTED), ATTESTED)
        with self.assertRaises(chat.Reject):
            envelope.m02_qualification(None)
        with self.assertRaises(chat.Reject):
            envelope.m02_qualification({"model": chat.MODEL})


if __name__ == "__main__":
    unittest.main()
