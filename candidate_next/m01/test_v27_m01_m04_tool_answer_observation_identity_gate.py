"""Positive, negative and regression tests for the M01<->M04 identity gate.

Run:
    python3 -m unittest discover -s candidate_next/m01 \
        -p test_v27_m01_m04_tool_answer_observation_identity_gate.py

Fictitious in-memory fixtures only: no filesystem read, no network, no model,
no production effect; zero skipped tests. The four acceptance points are
asserted, never waived:

1. nominal: M01 context-fixture tool-answer evidence is accepted only after
   the M04 verify-observation identity reports CONCORDANT, and the identity
   check provably runs before the answer evaluation;
2. regression: the current M01 candidate accepts a replayed observation (it
   only compares the observed tool value) while this patched path rejects it;
3. negative: no acceptance when the M04 identity is absent or mismatched;
4. negative: an identity failure yields explicit serializable negative
   evidence and skips the content dimension, never a silent byte/row equality
   pass -- even when such naive equality would succeed.
"""
from __future__ import annotations

import ast
import hashlib
import inspect
import json
import pathlib
import sys
import unittest
from unittest.mock import patch

_HERE = pathlib.Path(__file__).resolve().parent
_ROOT = _HERE.parents[1]
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import v27_m01_m04_tool_answer_observation_identity_gate as gate
import owner_1227g_context_fixture_tool_answer_evidence as current_candidate
import owner_1227g_bounded_reader_verify_observation_identity as m04_subject

from jarvis.authorized_document_reader import BoundedDocumentAdapter, as_bytes, freeze
from jarvis.core import digest

DEFAULT = object()

SEED = 'c' * 64
TOOL_INSTRUCTION = 'Use the permitted synthetic receipt lookup for G-1227.'
TOOL_VALUE = 'TOOL-ONLY-1227g'

TASK_A = 'a' * 64
TASK_B = 'b' * 64
COMMIT = 'c' * 40

# Fictitious bounded-reader fixtures: seven files per request, as the versioned
# bind() contract requires.
DOCS_A = {
    "docs/alpha.md": (b"# Alpha\nalpha beta\ngamma alpha\n", ["alpha", "beta"]),
    "docs/beta.md": (b"one\ntwo\nthree\n", ["two"]),
    "docs/gamma.md": (b"alpha\ndelta\n", ["alpha", "delta"]),
    "docs/delta.md": (b"epsilon zeta\neta\n", ["zeta"]),
    "docs/epsilon.md": (b"theta\niota\nkappa\n", ["kappa"]),
    "docs/zeta.md": (b"lambda\nmu\n", ["lambda"]),
    "docs/eta.md": (b"nu\nxi\n", ["xi", "nu"]),
}
DOCS_B = {
    "other/one.md": (b"foreign content\nwith lines\n", ["foreign"]),
    "other/two.md": (b"second\nforeign\n", ["foreign"]),
    "other/three.md": (b"third\nset\n", ["third"]),
    "other/four.md": (b"fourth\nset\n", ["fourth"]),
    "other/five.md": (b"fifth\nset\n", ["fifth"]),
    "other/six.md": (b"sixth\nset\n", ["sixth"]),
    "other/seven.md": (b"seventh\nset\n", ["seventh"]),
}


def blob_oid(raw):
    return hashlib.sha1(
        b"blob " + str(len(raw)).encode("ascii") + b"\x00" + raw).hexdigest()


def make_request(docs, task_id=TASK_A, declared_sha=True):
    files = []
    for path, (raw, terms) in sorted(docs.items()):
        doc = {"path": path, "blob_oid": blob_oid(raw), "terms": list(terms)}
        if declared_sha:
            doc["sha256"] = digest(raw)
        files.append(doc)
    return {"owner": "m04", "repository": "acme/jarvis", "commit": COMMIT,
            "task_id": task_id, "recipient": "owner-iphone", "files": files}


def make_binding(request, lease_id="lease-alpha", generation=1, attempt_count=1):
    return {"task_id": request["task_id"], "generation": generation,
            "attempt_count": attempt_count,
            "request_sha256": digest(as_bytes(freeze(request))),
            "lease_id": lease_id}


def make_adapter(docs, running=True):
    return BoundedDocumentAdapter(lambda path, blob: docs[path][0],
                                  lambda lease: running)


def reseal(observation):
    """Recompute observation_sha256 so only the content can expose a forgery."""
    resealed = dict(observation)
    resealed.pop("observation_sha256")
    resealed["observation_sha256"] = digest(as_bytes(resealed))
    return resealed


def recursive_keys(value):
    keys = set()
    if isinstance(value, dict):
        for key, item in value.items():
            keys.add(key)
            keys.update(recursive_keys(item))
    elif isinstance(value, (list, tuple)):
        for item in value:
            keys.update(recursive_keys(item))
    return keys


def module_path(module):
    """Filesystem path of a loaded module, for reuse-not-copy assertions."""
    return pathlib.Path(module.__file__)


class GateTestCase(unittest.TestCase):
    """Shared fictitious fixture state for one gate evaluation."""

    def setUp(self):
        self.fixture = current_candidate.make_fixture(
            SEED, 3, TOOL_INSTRUCTION, TOOL_VALUE)
        self.text = current_candidate.adapt_response(self.fixture)
        self.request = make_request(DOCS_A)
        self.binding = make_binding(self.request, lease_id="lease-alpha")
        self.adapter = make_adapter(DOCS_A)
        self.observation = self.adapter.read(self.request, self.binding)
        # A replay captured under another lease of the very same request.
        self.gamma_binding = make_binding(self.request, lease_id="lease-gamma")
        self.gamma_observation = self.adapter.read(self.request, self.gamma_binding)
        # A replay captured for another request entirely.
        self.foreign_request = make_request(DOCS_B, task_id=TASK_B)
        self.foreign_binding = make_binding(self.foreign_request, lease_id="lease-beta")
        self.foreign_adapter = make_adapter(DOCS_B)
        self.foreign_observation = self.foreign_adapter.read(
            self.foreign_request, self.foreign_binding)

    def evaluate(self, *, request=DEFAULT, binding=DEFAULT, observation=DEFAULT,
                 rescan=DEFAULT, response=DEFAULT, observed=DEFAULT):
        return gate.evaluate_bound_tool_answer(
            self.fixture,
            self.text if response is DEFAULT else response,
            observed_tool_value=TOOL_VALUE if observed is DEFAULT else observed,
            request=self.request if request is DEFAULT else request,
            binding=self.binding if binding is DEFAULT else binding,
            observation=self.observation if observation is DEFAULT else observation,
            rescan=self.adapter.read if rescan is DEFAULT else rescan)

    def assertNegativeIdentity(self, result, status, reason):
        """Explicit negative evidence: stable schema, serializable, fail-closed."""
        self.assertEqual(set(result), set(gate.RESULT_KEYS))
        self.assertIs(result["established"], False)
        self.assertIs(result["qualified"], False)
        self.assertEqual(result["reason"], reason)
        self.assertIsNone(result["answer"])
        identity = result["observation_identity"]
        self.assertEqual(set(identity), set(gate.IDENTITY_KEYS))
        self.assertEqual(identity["status"], status)
        json.dumps(result)
        self.assertIs(gate.is_established(result), False)


class ContractBindingTests(GateTestCase):
    """The gate binds the two existing candidates instead of copying them."""

    def test_gate_reuses_both_reference_candidates_by_identity(self):
        self.assertIs(gate.EVIDENCE, current_candidate)
        self.assertIs(gate.M04_VERIFY, m04_subject)
        self.assertEqual(module_path(gate.EVIDENCE).resolve(),
                         (_HERE / (gate.EVIDENCE_MODULE + ".py")).resolve())
        self.assertEqual(module_path(gate.M04_VERIFY).resolve(),
                         (_HERE.parents[0] / "m04" / (gate.M04_MODULE + ".py")).resolve())
        # The M01 half itself reuses the pinned versioned answer contract.
        self.assertEqual(module_path(gate.EVIDENCE.CONTRACT).resolve(),
                         (_ROOT / "tools" / "m01_context_fixture.py").resolve())
        self.assertIs(gate.EVIDENCE.answer_matches, gate.EVIDENCE.CONTRACT.answer_matches)
        # The M04 half exposes the versioned concordance vocabulary.
        self.assertEqual(gate.M04_VERIFY.CONCORDANCE_SCHEMA,
                         "JARVIS-M04-LEASE-DOCUMENT-CONCORDANCE/1")
        self.assertEqual(
            (gate.M04_VERIFY.CONCORDANT, gate.M04_VERIFY.NOT_CONCORDANT,
             gate.M04_VERIFY.UNVERIFIED),
            (gate.IDENTITY_CONCORDANT, gate.IDENTITY_NOT_CONCORDANT,
             gate.IDENTITY_UNVERIFIED))

    def test_observed_tool_value_stays_a_required_keyword_only_argument(self):
        signature = inspect.signature(gate.evaluate_bound_tool_answer)
        self.assertEqual(list(signature.parameters),
                         ["fixture", "response_text", "observed_tool_value",
                          "request", "binding", "observation", "rescan"])
        observed = signature.parameters["observed_tool_value"]
        self.assertIs(observed.kind, inspect.Parameter.KEYWORD_ONLY)
        self.assertIs(observed.default, inspect.Parameter.empty)
        for name in ("request", "binding", "observation", "rescan"):
            parameter = signature.parameters[name]
            self.assertIs(parameter.kind, inspect.Parameter.KEYWORD_ONLY)
            self.assertIsNone(parameter.default)
        # Omitting the independent tool trace raises before anything exists.
        with self.assertRaises(TypeError):
            gate.evaluate_bound_tool_answer(self.fixture, self.text)

    def test_omitted_identity_arguments_fail_closed_as_absent(self):
        result = gate.evaluate_bound_tool_answer(
            self.fixture, self.text, observed_tool_value=TOOL_VALUE)
        self.assertNegativeIdentity(
            result, gate.IDENTITY_ABSENT, "OBSERVATION_IDENTITY_ABSENT")
        self.assertEqual(result["observation_identity"]["detail"],
                         "MISSING_REQUEST_AND_BINDING_AND_OBSERVATION")
        self.assertIsNone(result["observation_identity"]["verdict"])
        self.assertIsNone(result["observation_identity"]["checks"])

    def test_gate_module_imports_only_stdlib_and_the_two_targets(self):
        source = (_HERE / (gate.__name__ + ".py")).read_text(encoding="utf-8")
        tree = ast.parse(source)
        roots = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                roots.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                roots.add(node.module.split(".")[0])
        self.assertTrue(
            roots <= {"__future__", "sys", "pathlib",
                      "owner_1227g_context_fixture_tool_answer_evidence",
                      "owner_1227g_bounded_reader_verify_observation_identity"},
            roots)


class NominalBindingTests(GateTestCase):
    """Acceptance 1: answer evidence binds to the M04 identity decision."""

    def test_concordant_identity_and_valid_answer_establish_together(self):
        result = self.evaluate()
        self.assertIs(result["established"], True)
        self.assertIs(result["qualified"], False)
        self.assertEqual(result["reason"], gate.REASON_ESTABLISHED)
        self.assertEqual(result["scope"], gate.SCOPE)
        identity = result["observation_identity"]
        self.assertEqual(identity["status"], gate.IDENTITY_CONCORDANT)
        self.assertEqual(identity["verdict"], "CONCORDANT")
        self.assertEqual(identity["reason"], "NONE")
        self.assertIsNone(identity["detail"])
        expected_reasons = {
            "request_identity": "IDENTITY_BOUND",
            "lease_binding": "LEASE_BOUND",
            "observation": "OBSERVATION_INTEGRAL",
            "content": "CONTENT_MATCH",
        }
        for name, reason in expected_reasons.items():
            with self.subTest(check=name):
                self.assertEqual(identity["checks"][name]["status"], "MATCH")
                self.assertEqual(identity["checks"][name]["reason"], reason)
        # The embedded answer evidence is exactly the current candidate's own
        # verdict: the gate sequences, it never rewrites the answer half.
        self.assertEqual(
            result["answer"],
            current_candidate.evaluate_tool_answer(
                self.fixture, self.text, observed_tool_value=TOOL_VALUE))
        self.assertIs(gate.is_established(result), True)
        self.assertIs(result["established"], gate.is_established(result))

    def test_underivable_identity_passes_only_after_exact_recompute(self):
        plain_request = make_request(DOCS_A, declared_sha=False)
        plain_binding = make_binding(plain_request)
        plain_observation = self.adapter.read(plain_request, plain_binding)
        unverified = self.evaluate(request=plain_request, binding=plain_binding,
                                   observation=plain_observation, rescan=None)
        self.assertNegativeIdentity(
            unverified, gate.IDENTITY_UNVERIFIED,
            "OBSERVATION_IDENTITY_UNVERIFIED")
        self.assertEqual(unverified["observation_identity"]["reason"],
                         "REQUEST_SOURCE_VECTOR_UNDERIVABLE")
        accepted = self.evaluate(request=plain_request, binding=plain_binding,
                                 observation=plain_observation)
        self.assertIs(accepted["established"], True)
        self.assertEqual(accepted["observation_identity"]["status"],
                         gate.IDENTITY_CONCORDANT)
        self.assertEqual(accepted["observation_identity"]["checks"]["content"]["status"],
                         "MATCH")

    def test_identity_is_verified_before_the_answer_evaluation(self):
        with patch.object(gate.EVIDENCE, "evaluate_tool_answer",
                          wraps=current_candidate.evaluate_tool_answer) as spy:
            rejected = self.evaluate(observation=self.foreign_observation)
            self.assertEqual(spy.call_count, 0,
                             "no answer evaluation before the identity decision")
            self.assertIs(rejected["established"], False)
            accepted = self.evaluate()
            self.assertEqual(spy.call_count, 1)
            self.assertIs(accepted["established"], True)
            self.assertEqual(spy.call_args.args, (self.fixture, self.text))
            self.assertEqual(spy.call_args.kwargs["observed_tool_value"],
                             TOOL_VALUE)

    def test_answer_evidence_is_necessary_even_with_concordant_identity(self):
        forged = json.dumps(dict(self.fixture.oracle, begin="forged"),
                            sort_keys=True)
        cases = (
            ("different tool value",
             dict(observed=TOOL_VALUE + "-tampered"),
             "TOOL_OBSERVATION_DIFFERENT", "DIFFERENT"),
            ("absent tool value",
             dict(observed=None),
             "TOOL_OBSERVATION_ABSENT", "ABSENT"),
            ("empty tool value",
             dict(observed=""),
             "TOOL_OBSERVATION_DIFFERENT", "DIFFERENT"),
            ("forged answer content",
             dict(response=forged),
             "ANSWER_CONTENT_MISMATCH", "MATCH"),
            ("oversized answer content",
             dict(response="x" * (gate.EVIDENCE.MAX_RESPONSE_CHARS + 1)),
             "ANSWER_CONTENT_MISMATCH", "MATCH"),
        )
        for name, kwargs, sub_reason, observation_state in cases:
            with self.subTest(name=name):
                result = self.evaluate(**kwargs)
                self.assertIs(result["established"], False)
                self.assertEqual(result["reason"],
                                 gate.REASON_ANSWER_NOT_ESTABLISHED)
                self.assertEqual(result["observation_identity"]["status"],
                                 gate.IDENTITY_CONCORDANT)
                self.assertIsNotNone(result["answer"])
                self.assertIs(result["answer"]["established"], False)
                self.assertEqual(result["answer"]["reason"], sub_reason)
                self.assertEqual(result["answer"]["tool_observation"],
                                 observation_state)


class RegressionReplayTests(GateTestCase):
    """Acceptance 2: current candidate accepts a replay; the gate rejects it."""

    def test_current_candidate_accepts_a_replayed_observation_while_the_gate_rejects(self):
        replays = (
            ("same request, other lease", self.gamma_observation),
            ("other request", self.foreign_observation),
        )
        for name, observation in replays:
            with self.subTest(replay=name):
                # The defect: the current candidate never sees the observation,
                # so a replay carrying the correct receipt value is accepted.
                accepted = current_candidate.evaluate_tool_answer(
                    self.fixture, self.text, observed_tool_value=TOOL_VALUE)
                self.assertIs(accepted["established"], True)
                self.assertEqual(accepted["reason"], "ESTABLISHED")
                # The patched path binds the M04 identity first and rejects.
                result = self.evaluate(observation=observation)
                self.assertIs(result["established"], False)
                self.assertEqual(result["reason"],
                                 gate.REASON_IDENTITY_NOT_CONCORDANT)
                self.assertEqual(result["observation_identity"]["status"],
                                 gate.IDENTITY_NOT_CONCORDANT)
                self.assertIsNone(result["answer"])
                self.assertEqual(
                    result["observation_identity"]["checks"]["content"]["status"],
                    "SKIPPED")

    def test_replay_rejection_is_not_a_byte_or_row_equality_decision(self):
        fresh = self.foreign_adapter.read(self.foreign_request, self.foreign_binding)
        # Naive byte equality and naive row equality both pass against the
        # replay's own origin...
        self.assertEqual(as_bytes(freeze(self.foreign_observation)),
                         as_bytes(freeze(fresh)))
        self.assertEqual(self.foreign_observation["found"], fresh["found"])
        # ...yet the gate rejects with explicit negative evidence and never
        # performs the content (byte) comparison once identity mismatches.
        result = self.evaluate(observation=self.foreign_observation)
        self.assertNegativeIdentity(
            result, gate.IDENTITY_NOT_CONCORDANT,
            "OBSERVATION_IDENTITY_NOT_CONCORDANT")
        checks = result["observation_identity"]["checks"]
        self.assertEqual(checks["content"]["status"], "SKIPPED")
        self.assertEqual(checks["request_identity"]["status"], "MISMATCH")
        self.assertEqual(checks["request_identity"]["reason"],
                         "SOURCE_VECTOR_MISMATCH")
        self.assertEqual(checks["lease_binding"]["status"], "MISMATCH")
        self.assertEqual(checks["lease_binding"]["fields"],
                         ["lease_id", "request_sha256", "task_id"])
        # The result carries no byte- or row-equality acceptance claim at all.
        keys = recursive_keys(result)
        self.assertFalse([key for key in keys
                          if "byte" in key or "row" in key], keys)

    def test_copied_lease_fields_cannot_mask_a_foreign_source_vector(self):
        forged = reseal(dict(self.foreign_observation,
                             lease=dict(self.binding)))
        result = self.evaluate(observation=forged)
        self.assertNegativeIdentity(
            result, gate.IDENTITY_NOT_CONCORDANT,
            "OBSERVATION_IDENTITY_NOT_CONCORDANT")
        checks = result["observation_identity"]["checks"]
        self.assertEqual(checks["observation"]["status"], "MATCH",
                         "the resealed digest is structurally valid")
        self.assertEqual(checks["lease_binding"]["status"], "MATCH",
                         "the attacker copied the expected lease fields")
        self.assertEqual(checks["request_identity"]["status"], "MISMATCH")
        self.assertEqual(checks["request_identity"]["reason"],
                         "SOURCE_VECTOR_MISMATCH")
        self.assertEqual(checks["content"]["status"], "SKIPPED")

    def test_failed_identity_never_triggers_a_private_rescan(self):
        stale = dict(self.observation,
                     found=dict(self.observation["found"], documents=1))
        scenarios = (
            dict(observation=self.foreign_observation),
            dict(observation=self.gamma_observation),
            dict(observation=stale),
        )
        calls = []

        def counting_rescan(request, binding):
            calls.append(request["task_id"])
            return self.adapter.read(request, binding)

        for kwargs in scenarios:
            with self.subTest(scenario=sorted(kwargs)):
                result = self.evaluate(rescan=counting_rescan, **kwargs)
                self.assertIs(result["established"], False)
        self.assertEqual(calls, [], "no private read for a failed identity")


class IdentityAbsentTests(GateTestCase):
    """Acceptance 3a: absent M04 identity never accepts answer evidence."""

    def test_absent_identity_never_accepts_even_a_perfect_answer(self):
        # The same answer is established by the current candidate alone...
        self.assertIs(
            current_candidate.evaluate_tool_answer(
                self.fixture, self.text, observed_tool_value=TOOL_VALUE,
            )["established"],
            True)
        cases = (
            ("missing request", dict(request=None), "MISSING_REQUEST"),
            ("missing binding", dict(binding=None), "MISSING_BINDING"),
            ("missing observation", dict(observation=None),
             "MISSING_OBSERVATION"),
            ("missing everything", dict(request=None, binding=None,
                                        observation=None),
             "MISSING_REQUEST_AND_BINDING_AND_OBSERVATION"),
        )
        for name, kwargs, detail in cases:
            with self.subTest(name=name):
                result = self.evaluate(**kwargs)
                self.assertNegativeIdentity(
                    result, gate.IDENTITY_ABSENT, "OBSERVATION_IDENTITY_ABSENT")
                self.assertEqual(result["observation_identity"]["detail"], detail)

    def test_absent_identity_skips_even_the_answer_precondition_errors(self):
        receipt_less = current_candidate.Fixture(
            prompt="p", oracle=(("begin", "b"),), rows=1)
        # Absent identity: fail closed before the fixture is ever consulted.
        result = gate.evaluate_bound_tool_answer(
            receipt_less, "{}", observed_tool_value="x",
            request=None, binding=self.binding, observation=self.observation)
        self.assertNegativeIdentity(
            result, gate.IDENTITY_ABSENT, "OBSERVATION_IDENTITY_ABSENT")
        # The very same inputs with a CONCORDANT identity surface the M01
        # fixture precondition error, proving evaluation order.
        with self.assertRaises(ValueError):
            gate.evaluate_bound_tool_answer(
                receipt_less, "{}", observed_tool_value="x",
                request=self.request, binding=self.binding,
                observation=self.observation, rescan=self.adapter.read)


class IdentityMismatchTests(GateTestCase):
    """Acceptance 3b: mismatched M04 identity never accepts answer evidence."""

    def test_mismatched_observation_variants_yield_explicit_negative_evidence(self):
        stale = dict(self.observation,
                     found=dict(self.observation["found"], documents=1))
        cases = (
            ("foreign observation", dict(observation=self.foreign_observation),
             "lease_binding", "LEASE_MISMATCH"),
            ("replay under another lease", dict(observation=self.gamma_observation),
             "lease_binding", "LEASE_MISMATCH"),
            ("copied lease forgery",
             dict(observation=reseal(dict(self.foreign_observation,
                                          lease=dict(self.binding)))),
             "request_identity", "SOURCE_VECTOR_MISMATCH"),
            ("stale observation digest", dict(observation=stale),
             "observation", "OBSERVATION_DIGEST_MISMATCH"),
            ("non object observation", dict(observation=[]),
             "observation", "OBSERVATION_NOT_OBJECT"),
            ("wrong observation schema",
             dict(observation=dict(self.observation, schema="forged/1")),
             "observation", "OBSERVATION_SCHEMA_INVALID"),
            ("observation with extra key",
             dict(observation=dict(self.observation, extra=1)),
             "observation", "OBSERVATION_KEYS_INVALID"),
        )
        for name, kwargs, check_name, check_reason in cases:
            with self.subTest(name=name):
                result = self.evaluate(**kwargs)
                self.assertNegativeIdentity(
                    result, gate.IDENTITY_NOT_CONCORDANT,
                    "OBSERVATION_IDENTITY_NOT_CONCORDANT")
                identity = result["observation_identity"]
                self.assertEqual(identity["verdict"], "NOT_CONCORDANT")
                self.assertTrue(identity["reason"], "identity reason is explicit")
                checks = identity["checks"]
                self.assertEqual(checks[check_name]["reason"], check_reason)
                self.assertEqual(checks["content"]["status"], "SKIPPED")

    def test_mismatched_request_and_binding_variants_yield_negative_evidence(self):
        cases = (
            ("empty request object", dict(request={}),
             "request_identity", "REQUEST_KEYS_INVALID"),
            ("truncated request",
             dict(request=dict(self.request,
                               files=self.request["files"][:3])),
             "request_identity", "REQUEST_FILE_COUNT_INVALID"),
            ("binding of another task",
             dict(binding=dict(self.binding, task_id=TASK_B)),
             "request_identity", "BINDING_NOT_FOR_REQUEST"),
            ("wrong request digest",
             dict(binding=dict(self.binding, request_sha256="0" * 64)),
             "request_identity", "REQUEST_DIGEST_MISMATCH"),
        )
        for name, kwargs, check_name, check_reason in cases:
            with self.subTest(name=name):
                result = self.evaluate(**kwargs)
                self.assertNegativeIdentity(
                    result, gate.IDENTITY_NOT_CONCORDANT,
                    "OBSERVATION_IDENTITY_NOT_CONCORDANT")
                check = result["observation_identity"]["checks"][check_name]
                self.assertEqual(check["status"], "MISMATCH")
                if "issues" in check:
                    self.assertIn(check_reason, check["issues"])
                else:
                    self.assertEqual(check["reason"], check_reason)
                self.assertEqual(
                    result["observation_identity"]["checks"]["content"]["status"],
                    "SKIPPED")


class UnverifiedIdentityTests(GateTestCase):
    """Acceptance: an unconfirmed identity is explicit negative evidence too."""

    def test_unverified_identity_is_never_accepted(self):
        plain_request = make_request(DOCS_A, declared_sha=False)
        plain_binding = make_binding(plain_request)
        plain_observation = self.adapter.read(plain_request, plain_binding)
        cases = (
            ("no recompute", dict(rescan=None), "CONTENT_NOT_COMPARED"),
            ("underivable source vector",
             dict(request=plain_request, binding=plain_binding,
                  observation=plain_observation, rescan=None),
             "REQUEST_SOURCE_VECTOR_UNDERIVABLE"),
            ("refused recompute",
             dict(rescan=make_adapter(DOCS_A, running=False).read),
             "CONTENT_UNAVAILABLE"),
            ("useless recompute", dict(rescan=lambda request, binding: 42),
             "CONTENT_UNAVAILABLE"),
        )
        for name, kwargs, m04_reason in cases:
            with self.subTest(name=name):
                result = self.evaluate(**kwargs)
                self.assertNegativeIdentity(
                    result, gate.IDENTITY_UNVERIFIED,
                    "OBSERVATION_IDENTITY_UNVERIFIED")
                identity = result["observation_identity"]
                self.assertEqual(identity["verdict"], "UNVERIFIED")
                self.assertEqual(identity["reason"], m04_reason)

    def test_content_mismatch_is_reported_not_waived(self):
        tampered = dict(self.observation,
                        found=dict(self.observation["found"]))
        tampered["found"]["total_occurrences"] += 5
        result = self.evaluate(observation=reseal(tampered))
        self.assertNegativeIdentity(
            result, gate.IDENTITY_NOT_CONCORDANT,
            "OBSERVATION_IDENTITY_NOT_CONCORDANT")
        identity = result["observation_identity"]
        self.assertEqual(identity["reason"], "CONTENT_MISMATCH")
        content = identity["checks"]["content"]
        self.assertEqual(content["status"], "MISMATCH")
        self.assertEqual(content["reason"], "CONTENT_MISMATCH")


class CheckFailureTests(GateTestCase):
    """An identity check that cannot complete fails closed, never raises."""

    def test_exploding_recompute_fails_closed_with_explicit_evidence(self):
        def boom(request, binding):
            raise ValueError("recompute exploded")

        result = self.evaluate(rescan=boom)
        self.assertNegativeIdentity(
            result, gate.IDENTITY_FAILED, "OBSERVATION_IDENTITY_CHECK_FAILED")
        identity = result["observation_identity"]
        self.assertEqual(identity["detail"], "ValueError")
        self.assertIsNone(identity["verdict"])
        self.assertIsNone(identity["checks"])

    def test_non_callable_recompute_fails_closed(self):
        result = self.evaluate(rescan=42)
        self.assertNegativeIdentity(
            result, gate.IDENTITY_FAILED, "OBSERVATION_IDENTITY_CHECK_FAILED")
        self.assertEqual(result["observation_identity"]["detail"], "TypeError")

    def test_malformed_identity_reports_fail_closed(self):
        cases = (
            (None, "REPORT_NOT_OBJECT"),
            ("CONCORDANT", "REPORT_NOT_OBJECT"),
            ({"verdict": "MAYBE"}, "UNEXPECTED_VERDICT"),
            ({"verdict": "CONCORDANT"}, "REPORT_CHECKS_INVALID"),
        )
        for report, detail in cases:
            with self.subTest(report=report), \
                    patch.object(gate.M04_VERIFY, "concordance_report",
                                 return_value=report):
                result = self.evaluate()
                self.assertNegativeIdentity(
                    result, gate.IDENTITY_FAILED,
                    "OBSERVATION_IDENTITY_CHECK_FAILED")
                self.assertEqual(result["observation_identity"]["detail"], detail)

    def test_failed_identity_never_runs_the_answer_evaluation(self):
        with patch.object(gate.EVIDENCE, "evaluate_tool_answer",
                          wraps=current_candidate.evaluate_tool_answer) as spy, \
                patch.object(gate.M04_VERIFY, "concordance_report",
                             side_effect=RuntimeError("boom")):
            result = self.evaluate()
        self.assertEqual(spy.call_count, 0)
        self.assertIs(result["established"], False)
        self.assertEqual(result["observation_identity"]["detail"], "RuntimeError")


class EvidenceShapeTests(GateTestCase):
    """One stable, serializable schema for every outcome."""

    def scenarios(self):
        forged = reseal(dict(self.foreign_observation,
                              lease=dict(self.binding)))
        stale = dict(self.observation,
                     found=dict(self.observation["found"], documents=1))
        tampered = dict(self.observation,
                        found=dict(self.observation["found"]))
        tampered["found"]["total_occurrences"] += 5
        plain_request = make_request(DOCS_A, declared_sha=False)
        plain_binding = make_binding(plain_request)
        plain_observation = self.adapter.read(plain_request, plain_binding)

        def boom(request, binding):
            raise ValueError("recompute exploded")

        return [
            ("nominal", {}, "CONCORDANT", "ESTABLISHED"),
            ("absent request", dict(request=None), "ABSENT",
             "OBSERVATION_IDENTITY_ABSENT"),
            ("absent binding", dict(binding=None), "ABSENT",
             "OBSERVATION_IDENTITY_ABSENT"),
            ("absent observation", dict(observation=None), "ABSENT",
             "OBSERVATION_IDENTITY_ABSENT"),
            ("foreign observation replay",
             dict(observation=self.foreign_observation), "NOT_CONCORDANT",
             "OBSERVATION_IDENTITY_NOT_CONCORDANT"),
            ("foreign lease replay",
             dict(observation=self.gamma_observation), "NOT_CONCORDANT",
             "OBSERVATION_IDENTITY_NOT_CONCORDANT"),
            ("copied lease forgery", dict(observation=forged),
             "NOT_CONCORDANT", "OBSERVATION_IDENTITY_NOT_CONCORDANT"),
            ("stale observation digest", dict(observation=stale),
             "NOT_CONCORDANT", "OBSERVATION_IDENTITY_NOT_CONCORDANT"),
            ("non object observation", dict(observation=[]),
             "NOT_CONCORDANT", "OBSERVATION_IDENTITY_NOT_CONCORDANT"),
            ("empty request object", dict(request={}), "NOT_CONCORDANT",
             "OBSERVATION_IDENTITY_NOT_CONCORDANT"),
            ("truncated request",
             dict(request=dict(self.request, files=self.request["files"][:3])),
             "NOT_CONCORDANT", "OBSERVATION_IDENTITY_NOT_CONCORDANT"),
            ("binding of another task",
             dict(binding=dict(self.binding, task_id=TASK_B)),
             "NOT_CONCORDANT", "OBSERVATION_IDENTITY_NOT_CONCORDANT"),
            ("wrong request digest",
             dict(binding=dict(self.binding, request_sha256="0" * 64)),
             "NOT_CONCORDANT", "OBSERVATION_IDENTITY_NOT_CONCORDANT"),
            ("identity without recompute", dict(rescan=None), "UNVERIFIED",
             "OBSERVATION_IDENTITY_UNVERIFIED"),
            ("underivable source vector",
             dict(request=plain_request, binding=plain_binding,
                  observation=plain_observation, rescan=None),
             "UNVERIFIED", "OBSERVATION_IDENTITY_UNVERIFIED"),
            ("refused recompute",
             dict(rescan=make_adapter(DOCS_A, running=False).read),
             "UNVERIFIED", "OBSERVATION_IDENTITY_UNVERIFIED"),
            ("useless recompute", dict(rescan=lambda request, binding: 42),
             "UNVERIFIED", "OBSERVATION_IDENTITY_UNVERIFIED"),
            ("exploding recompute", dict(rescan=boom), "FAILED",
             "OBSERVATION_IDENTITY_CHECK_FAILED"),
            ("content mismatch", dict(observation=reseal(tampered)),
             "NOT_CONCORDANT", "OBSERVATION_IDENTITY_NOT_CONCORDANT"),
            ("wrong observed tool value",
             dict(observed=TOOL_VALUE + "-tampered"), "CONCORDANT",
             "ANSWER_NOT_ESTABLISHED"),
            ("oversized answer content",
             dict(response="x" * (gate.EVIDENCE.MAX_RESPONSE_CHARS + 1)),
             "CONCORDANT", "ANSWER_NOT_ESTABLISHED"),
        ]

    def test_every_scenario_establishes_exactly_when_identity_and_answer_agree(self):
        for name, kwargs, status, reason in self.scenarios():
            with self.subTest(name=name):
                result = self.evaluate(**kwargs)
                self.assertEqual(set(result), set(gate.RESULT_KEYS))
                self.assertEqual(result["scope"], gate.SCOPE)
                self.assertIs(result["qualified"], False)
                self.assertEqual(result["observation_identity"]["status"], status)
                self.assertEqual(result["reason"], reason)
                # The binding invariant: accept iff identity CONCORDANT and
                # the M01 answer evidence itself established.
                answer = result["answer"]
                expected = (status == "CONCORDANT" and answer is not None
                            and answer.get("established") is True)
                self.assertIs(result["established"], expected)
                self.assertIs(gate.is_established(result), expected)
                if status == "CONCORDANT":
                    self.assertIsNotNone(answer)
                    self.assertIs(answer.get("established"),
                                  reason == "ESTABLISHED")
                else:
                    self.assertIsNone(answer)
                json.dumps(result)

    def test_positive_and_negative_results_share_one_stable_schema(self):
        positive = self.evaluate()
        negative = self.evaluate(observation=self.foreign_observation)
        self.assertEqual(set(positive), set(negative))
        self.assertEqual(set(positive), set(gate.RESULT_KEYS))
        self.assertEqual(set(positive["observation_identity"]),
                          set(gate.IDENTITY_KEYS))
        self.assertEqual(set(negative["observation_identity"]),
                          set(gate.IDENTITY_KEYS))
        for result in (positive, negative):
            self.assertIs(result["qualified"], False)
            self.assertEqual(json.loads(json.dumps(result)), result)
        self.assertIs(gate.is_established(positive), True)
        self.assertIs(gate.is_established(negative), False)
        self.assertIs(gate.is_established(None), False)
        self.assertIs(gate.is_established({"established": True}), False)

    def test_format_result_exposes_both_halves(self):
        positive = gate.format_result(self.evaluate())
        self.assertIn(f"gate {gate.SCOPE}", positive)
        self.assertIn("established: True", positive)
        self.assertIn("observation_identity: CONCORDANT", positive)
        self.assertIn("answer: established=True reason=ESTABLISHED", positive)
        negative = gate.format_result(
            self.evaluate(observation=self.foreign_observation))
        self.assertIn("established: False", negative)
        self.assertIn("reason: OBSERVATION_IDENTITY_NOT_CONCORDANT", negative)
        self.assertIn("m04_reason=LEASE_MISMATCH", negative)
        self.assertIn("answer: NOT_EVALUATED", negative)

    def test_no_network_access(self):
        with patch("socket.socket.connect",
                   side_effect=AssertionError("network forbidden")):
            positive = self.evaluate()
            negative = self.evaluate(observation=self.foreign_observation)
            absent = self.evaluate(request=None)
        self.assertIs(positive["established"], True)
        self.assertIs(negative["established"], False)
        self.assertIs(absent["established"], False)


if __name__ == "__main__":
    unittest.main()
