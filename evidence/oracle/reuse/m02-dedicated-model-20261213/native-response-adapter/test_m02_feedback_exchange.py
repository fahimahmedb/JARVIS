"""Local MockTransport test; exact existing Astra functions and response parser.
No network, provider/model, token, native claim, STOP, or runtime admission.
Use --pins-dir only for existing verified excerpts; no downloading objects.
"""
import argparse
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import unittest
import httpx
import test_m02_astra_feedback_connection as astra
from m02_feedback_exchange import capture_request, bind_feedback_exchange, check_revision_request, IDENTITY

URL = "https://mock.invalid/fixture/completions"
MODEL = "jarvis-qwen35-4b"
ROWS = {"X": (1, 1, (), True, True, False),
        "Y": (1, 6, ("X",), True, True, False),
        "Z": (1, 5, (), True, True, False)}


def digest(raw):
    return sha256(raw).hexdigest()


def dump(value):
    return json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode()


def response_bytes(text, **extra):
    return dump(dict(object="chat.completion", model=MODEL, choices=[
        dict(index=0, finish_reason="stop", message=dict(role="assistant", content=text))], **extra))


class ExchangeTests(unittest.TestCase):
    def setUp(self):
        self.scope = astra.seal(ROWS, 2, "v1")
        self.consumed = []
        self.sends = []

    def exchange(self, arm="E", turn=0, text=' ["Z"]\n', request_extra=None,
                 envelope=None, status=200, identity_override=None):
        messages = [{"role": "user", "content": "fixture: X Y Z"}]
        if turn:
            messages.extend([{"role": "assistant", "content": ' ["Z"]\n'},
                             {"role": "user", "content": 'REVISE: VALUE_BELOW_REFERENCE'}])
        body = dict(model=MODEL, stream=False, max_tokens=128 if not turn else 96, messages=messages)
        body.update(request_extra or {})
        raw = dump(body)
        # Fixture expectations are derived from predeclared bytes, not the
        # returned response. Native receipt persistence is deliberately absent.
        expected = astra.Attempt("fixture", "run-" + arm, "attempt", arm,
                                 self.scope, turn, digest(raw), digest(text.encode()))
        entity = envelope if envelope is not None else response_bytes(text)
        expected_entity = digest(entity)
        identity = tuple(getattr(expected, k) for k in IDENTITY)
        request = httpx.Request("POST", URL, content=raw)
        capture = capture_request(request, identity if identity_override is None else identity_override)

        def handler(req):
            self.sends.append(req)
            self.assertIs(req, request)
            self.assertEqual(req.content, raw)
            return httpx.Response(status, content=entity)
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            response = client.send(request, follow_redirects=False)
        return capture, response, expected, expected_entity

    def bind(self, exchange, **changes):
        capture, response, expected, pin = exchange
        kwargs = dict(expected_url=URL, expected_envelope_sha256=pin,
                      model=MODEL, well_formed=astra.well_formed,
                      allowed=True, dispatched=0)
        kwargs.update(changes)
        return bind_feedback_exchange(capture, response, expected, **kwargs)

    def evaluate(self, exchange, **changes):
        bound = self.bind(exchange, **changes)
        if bound["status"] != "BOUND":
            return bound
        expected = exchange[2]

        def consume(record, terminal):
            if any(record == prior for prior, _ in self.consumed):
                return False
            self.consumed.append((record, terminal))
            return True
        return astra.feedback_turn(expected, bound["delivered"], bound["text"],
                                   ROWS, 2, "v1", (self.scope, 7), astra.project_feedback,
                                   consume, allowed=changes.get("allowed", True), room=True)

    def test_exact_bytes_and_actual_request_response_identity(self):
        ex = self.exchange()
        result = self.bind(ex)
        self.assertEqual(result["status"], "BOUND")
        self.assertEqual(result["text"], b' ["Z"]\n')
        self.assertEqual(result["delivered"], ex[2])
        self.assertEqual(result["envelope_sha256"], ex[3])
        self.assertFalse(result["execution_authorized"])
        self.assertEqual(len(self.sends), 1)

    def test_binary_diagnostic_repair_and_atomic_consume_contract(self):
        b, e = self.exchange("B"), self.exchange("E")
        self.assertEqual(self.evaluate(b)["message"], {"status": "REVISE"})
        self.assertEqual(self.evaluate(e)["message"],
                         {"status": "REVISE", "codes": ["VALUE_BELOW_REFERENCE"]})
        self.assertEqual(self.evaluate(e)["status"], "UNCONFIRMED")
        revised = self.exchange("E", 1, '["X","Y"]\n')
        self.assertEqual(self.evaluate(revised), {"status": "ACCEPT", "message": None,
                                                  "execution_authorized": False})
        self.assertEqual([terminal for _, terminal in self.consumed], [False, False, True])
        self.assertEqual(len(self.sends), 3)

    def test_cross_exchange_same_body_and_text(self):
        a, b = self.exchange(), self.exchange()
        self.assertEqual(a[0].body, b[0].body)
        self.assertEqual(a[1].content, b[1].content)
        swapped = (a[0], b[1], a[2], a[3])
        # Execute the old composition with the incorrectly paired object;
        # it cannot distinguish the exchange because it is not passed to it.
        # This is an omitted caller check, not a bug in Astra's stated API.
        from m02_native_response import completion_text
        old = completion_text(b[1].content, model=MODEL, http_status=200)
        old_consumed = []
        def old_consume(record, terminal):
            old_consumed.append(record)
            return True
        verdict = astra.feedback_turn(a[2], a[2], old["text"], ROWS, 2, "v1",
                                      (self.scope, 7), astra.project_feedback,
                                      old_consume, allowed=True, room=True)
        self.assertEqual(verdict["status"], "REVISE")
        self.assertEqual(len(old_consumed), 1)
        print("RED_OLD_CALLER_CANNOT_DISTINGUISH_SWAPPED_EXCHANGE", flush=True)
        # The new bridge refuses this mismatched exchange before evaluation.
        self.assertEqual(self.evaluate(swapped)["status"], "EXCHANGE_DRIFT")
        self.assertEqual(self.consumed, [])
        print("GREEN_EXCHANGE_IDENTITY_MISMATCH_REFUSED", flush=True)

    def test_cross_attempt_and_wrong_pin(self):
        ex = self.exchange()
        for field, value in [("run", "other-run"), ("arm", "B"), ("turn", 1),
                             ("scope", "a" * 64), ("attempt", "other-attempt")]:
            altered = (ex[0], ex[1], replace(ex[2], **{field: value}), ex[3])
            self.assertEqual(self.evaluate(altered)["status"], "ATTEMPT_DRIFT")
        altered = (ex[0], ex[1], replace(ex[2], prompt_sha256="a" * 64), ex[3])
        self.assertEqual(self.evaluate(altered)["status"], "REQUEST_PIN_DRIFT")
        altered = (ex[0], ex[1], replace(ex[2], response_sha256="b" * 64), ex[3])
        self.assertEqual(self.evaluate(altered)["status"], "RESPONSE_PIN_DRIFT")
        self.assertEqual(self.evaluate(ex, expected_envelope_sha256="c" * 64)["status"],
                         "ENVELOPE_PIN_DRIFT")
        self.assertEqual(self.consumed, [])

    def test_modified_request_url_method_and_body(self):
        for field, value in [("url", httpx.URL("https://other.invalid/fixture")),
                             ("method", "GET"), ("_content", b"{}")]:
            ex = self.exchange()
            setattr(ex[0].request, field, value)
            self.assertEqual(self.evaluate(ex)["status"], "EXCHANGE_DRIFT")
        self.assertEqual(self.consumed, [])

    def test_provider_error_and_http_failure(self):
        ex = self.exchange(status=503)
        self.assertEqual(self.evaluate(ex)["status"], "HTTP_FAILURE")
        ex = self.exchange(envelope=response_bytes(' ["Z"]\n', error={"message": "fixture"}))
        self.assertEqual(self.evaluate(ex)["status"], "PROVIDER_ERROR")
        self.assertEqual(self.consumed, [])

    def test_same_text_other_envelope(self):
        ex = self.exchange()
        other = httpx.Response(200, request=ex[0].request,
                               content=response_bytes(' ["Z"]\n', id="changed"))
        self.assertEqual(self.evaluate((ex[0], other, ex[2], ex[3]))["status"],
                         "ENVELOPE_PIN_DRIFT")
        self.assertEqual(self.consumed, [])

    def test_wrong_profile_even_when_body_pin_matches(self):
        for extra in [{"stream": True}, {"stream": 0}, {"tools": [{}]},
                      {"tool_choice": "auto"}, {"functions": []},
                      {"parallel_tool_calls": True}, {"model": "other"},
                      {"messages": [{"role": "tool", "content": "x"}]},
                      {"messages": [{"role": "user", "content": "x", "tool_calls": []}]}]:
            self.assertEqual(self.evaluate(self.exchange(request_extra=extra))["status"],
                             "REQUEST_PROFILE", extra)
        self.assertEqual(self.consumed, [])

    def test_stop_unknown_or_dispatched_no_feedback(self):
        ex = self.exchange()
        self.assertEqual(self.evaluate(ex, allowed=False)["status"], "STOP")
        for options in [dict(allowed=None), dict(allowed=1), dict(dispatched=True),
                        dict(dispatched=1), dict(expected_envelope_sha256=None)]:
            self.assertEqual(self.evaluate(ex, **options)["status"], "UNBOUND_EXCHANGE")
        self.assertEqual(self.consumed, [])

    def test_unbuffered_response_is_not_read(self):
        ex = self.exchange()
        events = []

        class NeverRead(httpx.SyncByteStream):
            def __iter__(self):
                events.append("READ")
                raise AssertionError("must not read")
        response = httpx.Response(200, request=ex[0].request, stream=NeverRead())
        try:
            self.assertEqual(self.evaluate((ex[0], response, ex[2], ex[3]))["status"],
                             "UNBUFFERED_RESPONSE")
            self.assertEqual(events, [])
        finally:
            response.close()

    def test_redirect_history_refused(self):
        ex = self.exchange()
        ex[1].history = [httpx.Response(302, request=ex[0].request)]
        self.assertEqual(self.evaluate(ex)["status"], "EXCHANGE_DRIFT")

    def test_capture_invalid_identity_or_stream(self):
        req = httpx.Request("POST", URL, content=b"{}")
        with self.assertRaisesRegex(ValueError, "ATTEMPT_IDENTITY"):
            capture_request(req, ("fixture", "run", "attempt", "E", self.scope, True))
        req = httpx.Request("POST", URL, content=iter([b"{} "]))
        with self.assertRaisesRegex(ValueError, "UNBUFFERED_REQUEST"):
            capture_request(req, ("fixture", "run", "attempt", "E", self.scope, 0))


    def test_revision_live_request_object_mutation_is_refused(self):
        first = self.exchange()
        bound = self.bind(first)
        feedback = "REVISE: VALUE_BELOW_REFERENCE"
        nominal = self.exchange("E", 1, '["X","Y"]\\n')

        def check(candidate):
            return check_revision_request(
                first[0], bound, candidate[0], feedback_text=feedback,
                initial_output_budget=128, final_output_budget=96)

        self.assertEqual(check(nominal)["status"], "REVISION_BODY_MATCH")

        # The frozen RequestCapture retains bytes, but the referenced Request
        # can still be changed after capture. The actual object must be checked.
        changed_body = json.loads(nominal[0].body)
        changed_body["max_tokens"] = 4096
        mutated_body = self.exchange("E", 1, '["X","Y"]\\n')
        mutated_body[0].request._content = dump(changed_body)
        self.assertEqual(check(mutated_body)["status"], "EXCHANGE_DRIFT")

        mutated_method = self.exchange("E", 1, '["X","Y"]\\n')
        mutated_method[0].request.method = "GET"
        self.assertEqual(check(mutated_method)["status"], "EXCHANGE_DRIFT")

        mutated_url = self.exchange("E", 1, '["X","Y"]\\n')
        mutated_url[0].request.url = httpx.URL("https://other.invalid/fixture")
        self.assertEqual(check(mutated_url)["status"], "EXCHANGE_DRIFT")

    def test_revision_exact_history_settings_and_budgets(self):
        first = self.exchange()
        bound = self.bind(first)
        verdict = self.evaluate(first)
        self.assertEqual(verdict["status"], "REVISE")
        # Fixture renderer, not an assertion about native Hermes formatting.
        feedback = verdict["message"]["status"] + ": " + ", ".join(verdict["message"]["codes"])
        revision = self.exchange("E", 1, '["X","Y"]\n')
        def check(candidate, **options):
            params = dict(feedback_text=feedback, initial_output_budget=128,
                          final_output_budget=96)
            params.update(options)
            return check_revision_request(first[0], bound, candidate[0], **params)
        self.assertEqual(check(revision), {"status": "REVISION_BODY_MATCH",
                                          "execution_authorized": False,
                                          "revision_prompt_sha256": revision[2].prompt_sha256})
        for changes, status in [({"temperature": 1}, "REVISION_SETTINGS_DRIFT"),
                                ({"max_tokens": True}, "REVISION_BUDGET_DRIFT"),
                                ({"max_tokens": 97}, "REVISION_BUDGET_DRIFT"),
                                ({"tools": [{}]}, "REQUEST_PROFILE"),
                                ({"messages": [{"role": "user", "content": "fixture: X Y Z"},
                                               {"role": "assistant", "content": '["Z"]'},
                                               {"role": "user", "content": feedback}]},
                                 "REVISION_HISTORY_DRIFT")]:
            ex = self.exchange("E", 1, '["X","Y"]\n', request_extra=changes)
            self.assertEqual(check(ex)["status"], status, changes)
        self.assertEqual(check(revision, feedback_text="REVISE")["status"],
                         "REVISION_HISTORY_DRIFT")
        self.assertEqual(check(self.exchange("B", 1))["status"], "REVISION_ATTEMPT_DRIFT")
        self.assertEqual(self.evaluate(revision)["status"], "ACCEPT")
        print("PASS_REVISION_LINK_EXACT_ANSWER_FEEDBACK_BUDGET_NO_TOOL", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pins-dir", type=Path)
    args = parser.parse_args()
    astra.load(args.pins_dir)
    unittest.main(argv=[__file__], verbosity=2)
