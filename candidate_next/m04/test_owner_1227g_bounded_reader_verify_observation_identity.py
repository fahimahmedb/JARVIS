"""Positive and negative tests for the M04 observation-identity concordance report.

Run:
    python3 -m unittest discover -s candidate_next/m04 \
        -p test_owner_1227g_bounded_reader_verify_observation_identity.py

Fictitious in-memory fixtures only: no filesystem read, no network, no model,
no production effect. Negative evidence is asserted, not waived: a receipt
produced for another request or another lease must never be concordant, and the
comparator must reach that verdict without any private read.
"""
import ast
import hashlib
import pathlib
import sys
import unittest
from unittest.mock import patch

_HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))
sys.path.insert(0, str(_HERE.parents[1]))

from jarvis.authorized_document_reader import (
    BoundedDocumentAdapter, V1_PUBLIC, V1_OBSERVATION, as_bytes, freeze,
)
from jarvis.core import digest

import owner_1227g_bounded_reader_verify_observation_identity as subject

_DEFAULT = object()

TASK_A = "a" * 64
TASK_B = "b" * 64
COMMIT = "c" * 40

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
    return hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\x00" + raw).hexdigest()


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


def make_adapter(docs, calls=None, running=True):
    def load_exact(path, blob):
        if calls is not None:
            calls.append(path)
        return docs[path][0]

    return BoundedDocumentAdapter(load_exact, lambda lease: running)


def reseal(observation):
    """Recompute observation_sha256 so only the content can expose a forgery."""
    resealed = dict(observation)
    resealed.pop("observation_sha256")
    resealed["observation_sha256"] = digest(as_bytes(resealed))
    return resealed


class ConcordanceObservationIdentityTests(unittest.TestCase):
    def setUp(self):
        self.request = make_request(DOCS_A)
        self.binding = make_binding(self.request, lease_id="lease-alpha")
        self.adapter = make_adapter(DOCS_A)
        self.observation = self.adapter.read(self.request, self.binding)

    def report(self, request=_DEFAULT, binding=_DEFAULT, observation=_DEFAULT,
                rescan=None):
        return subject.concordance_report(
            self.request if request is _DEFAULT else request,
            self.binding if binding is _DEFAULT else binding,
            self.observation if observation is _DEFAULT else observation,
            rescan=rescan)

    # ------------------------------------------------------------------ positive

    def test_positive_fictitious_data_is_concordant_on_all_dimensions(self):
        report = self.report(rescan=self.adapter.read)
        self.assertEqual(report["verdict"], subject.CONCORDANT)
        self.assertEqual(report["reason"], subject.NONE)
        self.assertTrue(subject.is_concordant(report))
        for name in ("request_identity", "lease_binding", "observation", "content"):
            self.assertEqual(report["checks"][name]["status"], "MATCH", name)
        self.assertEqual(report["checks"]["request_identity"]["reason"], "IDENTITY_BOUND")
        self.assertEqual(report["checks"]["lease_binding"]["reason"], "LEASE_BOUND")
        self.assertEqual(report["checks"]["observation"]["reason"], "OBSERVATION_INTEGRAL")
        self.assertEqual(report["checks"]["content"]["reason"], "CONTENT_MATCH")

    def test_positive_agrees_with_versioned_adapter_verify(self):
        public = self.adapter.verify(self.request, self.binding, self.observation)
        self.assertEqual(public["schema"], V1_PUBLIC)
        self.assertEqual(public["status"], "LITERAL_FIELDS_RECOMPUTED")
        self.assertEqual(public["documents"], 7)
        report = self.report(rescan=self.adapter.read)
        self.assertTrue(subject.is_concordant(report))
        self.assertEqual(report["checks"]["content"]["status"], "MATCH")

    def test_without_recompute_no_false_pass_is_unverified(self):
        report = self.report(rescan=None)
        self.assertEqual(report["verdict"], subject.UNVERIFIED)
        self.assertEqual(report["reason"], "CONTENT_NOT_COMPARED")
        self.assertFalse(subject.is_concordant(report))
        for name in ("request_identity", "lease_binding", "observation"):
            self.assertEqual(report["checks"][name]["status"], "MATCH", name)
        self.assertEqual(report["checks"]["content"]["status"], "NOT_COMPARED")

    def test_identity_underivable_without_declared_sha_is_unknown_until_recompute(self):
        request = make_request(DOCS_A, declared_sha=False)
        binding = make_binding(request)
        adapter = make_adapter(DOCS_A)
        observation = adapter.read(request, binding)
        unverified = subject.concordance_report(request, binding, observation)
        self.assertEqual(unverified["verdict"], subject.UNVERIFIED)
        self.assertEqual(unverified["reason"], "REQUEST_SOURCE_VECTOR_UNDERIVABLE")
        self.assertEqual(unverified["checks"]["request_identity"]["status"], "UNKNOWN")
        concordant = subject.concordance_report(request, binding, observation,
                                                 rescan=adapter.read)
        self.assertEqual(concordant["verdict"], subject.CONCORDANT)
        self.assertEqual(concordant["checks"]["content"]["status"], "MATCH")

    # ------------------------------------------------------------------ negative

    def test_receipt_of_another_request_is_not_concordant_and_never_read(self):
        foreign_request = make_request(DOCS_B, task_id=TASK_B)
        foreign_binding = make_binding(foreign_request, lease_id="lease-beta")
        foreign_adapter = make_adapter(DOCS_B)
        foreign_observation = foreign_adapter.read(foreign_request, foreign_binding)
        reads = []

        def recording_rescan(request, binding):
            reads.append(request["task_id"])
            return self.adapter.read(request, binding)

        report = self.report(observation=foreign_observation, rescan=recording_rescan)
        self.assertEqual(report["verdict"], subject.NOT_CONCORDANT)
        self.assertEqual(report["checks"]["request_identity"]["status"], "MISMATCH")
        self.assertEqual(report["checks"]["request_identity"]["reason"],
                         "SOURCE_VECTOR_MISMATCH")
        self.assertEqual(report["checks"]["lease_binding"]["status"], "MISMATCH")
        self.assertEqual(report["checks"]["lease_binding"]["reason"], "LEASE_MISMATCH")
        self.assertEqual(report["checks"]["observation"]["status"], "MATCH")
        self.assertEqual(report["checks"]["content"]["status"], "SKIPPED")
        self.assertEqual(reads, [], "no private read for a foreign receipt")
        with self.assertRaises(Exception) as refused:
            self.adapter.verify(self.request, self.binding, foreign_observation)
        self.assertEqual(type(refused.exception).__name__, "Refusal")

    def test_receipt_of_another_lease_keeps_identity_but_breaks_lease(self):
        other_binding = make_binding(self.request, lease_id="lease-gamma",
                                     generation=7)
        other_observation = self.adapter.read(self.request, other_binding)
        reads = []
        report = self.report(binding=self.binding, observation=other_observation,
                             rescan=lambda rq, bnd: reads.append(1))
        self.assertEqual(report["verdict"], subject.NOT_CONCORDANT)
        self.assertEqual(report["reason"], "LEASE_MISMATCH")
        self.assertEqual(report["checks"]["request_identity"]["status"], "MATCH")
        self.assertEqual(report["checks"]["lease_binding"]["status"], "MISMATCH")
        self.assertEqual(report["checks"]["lease_binding"]["fields"],
                         ["generation", "lease_id"])
        self.assertEqual(report["checks"]["observation"]["status"], "MATCH")
        self.assertEqual(report["checks"]["content"]["status"], "SKIPPED")
        self.assertEqual(reads, [], "no private read for a foreign lease")

    def test_receipt_of_another_lease_is_refused_by_versioned_verify_too(self):
        other_binding = make_binding(self.request, lease_id="lease-gamma")
        other_observation = self.adapter.read(self.request, other_binding)
        reads = []
        counting = make_adapter(DOCS_A, calls=reads)
        with self.assertRaises(Exception) as refused:
            counting.verify(self.request, self.binding, other_observation)
        self.assertEqual(type(refused.exception).__name__, "Refusal")
        self.assertEqual(reads, [], "versioned verify refuses before any read")

    def test_copied_lease_fields_cannot_mask_a_foreign_source_vector(self):
        foreign_request = make_request(DOCS_B, task_id=TASK_B)
        foreign_binding = make_binding(foreign_request, lease_id="lease-beta")
        foreign_adapter = make_adapter(DOCS_B)
        foreign_observation = foreign_adapter.read(foreign_request, foreign_binding)
        forged = dict(foreign_observation, lease=dict(self.binding))
        forged.pop("observation_sha256")
        forged["observation_sha256"] = digest(as_bytes(forged))
        reads = []
        report = self.report(observation=forged,
                             rescan=lambda rq, bnd: reads.append(1))
        self.assertEqual(report["verdict"], subject.NOT_CONCORDANT)
        self.assertEqual(report["checks"]["observation"]["status"], "MATCH",
                         "resealed digest is structurally valid")
        self.assertEqual(report["checks"]["lease_binding"]["status"], "MATCH",
                         "attacker copied the expected lease fields")
        self.assertEqual(report["checks"]["request_identity"]["status"], "MISMATCH")
        self.assertEqual(report["checks"]["request_identity"]["reason"],
                         "SOURCE_VECTOR_MISMATCH")
        self.assertEqual(report["checks"]["content"]["status"], "SKIPPED")
        self.assertEqual(reads, [], "no private read once identity fails")

    def test_tampered_counts_with_resealed_digest_caught_by_recompute(self):
        tampered = dict(self.observation)
        tampered["found"] = dict(self.observation["found"])
        tampered["found"]["total_occurrences"] += 5
        resealed = reseal(tampered)
        reads = []

        def rescan(request, binding):
            reads.append(1)
            return self.adapter.read(request, binding)

        report = self.report(observation=resealed, rescan=rescan)
        self.assertEqual(report["verdict"], subject.NOT_CONCORDANT)
        self.assertEqual(report["reason"], "CONTENT_MISMATCH")
        self.assertEqual(report["checks"]["observation"]["status"], "MATCH")
        self.assertEqual(report["checks"]["content"]["status"], "MISMATCH")
        self.assertEqual(len(reads), 1)

    def test_tampered_counts_with_stale_digest_never_reaches_recompute(self):
        tampered = dict(self.observation)
        tampered["found"] = dict(self.observation["found"])
        tampered["found"]["documents"] = 1
        reads = []
        report = self.report(observation=tampered,
                             rescan=lambda rq, bnd: reads.append(1))
        self.assertEqual(report["verdict"], subject.NOT_CONCORDANT)
        self.assertEqual(report["reason"], "OBSERVATION_DIGEST_MISMATCH")
        self.assertEqual(report["checks"]["content"]["status"], "SKIPPED")
        self.assertEqual(reads, [])

    def test_extra_field_is_refused(self):
        report = self.report(observation=dict(self.observation, extra=1))
        self.assertEqual(report["verdict"], subject.NOT_CONCORDANT)
        self.assertEqual(report["checks"]["observation"]["reason"],
                         "OBSERVATION_KEYS_INVALID")

    def test_wrong_schema_is_refused(self):
        observation = dict(self.observation, schema="forged/1")
        report = self.report(observation=observation)
        self.assertEqual(report["verdict"], subject.NOT_CONCORDANT)
        self.assertEqual(report["checks"]["observation"]["reason"],
                         "OBSERVATION_SCHEMA_INVALID")

    def test_noninteger_counts_refused_without_exception(self):
        observation = dict(self.observation)
        observation["found"] = dict(observation["found"], queries=float("nan"))
        report = self.report(observation=observation)
        self.assertEqual(report["verdict"], subject.NOT_CONCORDANT)
        self.assertEqual(report["checks"]["observation"]["reason"],
                         "OBSERVATION_FOUND_INVALID")
        self.assertEqual(report["checks"]["content"]["status"], "SKIPPED")

    def test_non_object_observation_refused_without_exception(self):
        for observation in (None, [], "receipt", 7):
            report = self.report(observation=observation)
            self.assertEqual(report["verdict"], subject.NOT_CONCORDANT)
            self.assertEqual(report["checks"]["observation"]["reason"],
                             "OBSERVATION_NOT_OBJECT")

    def test_binding_of_another_task_is_reported_as_identity_mismatch(self):
        other = dict(self.binding, task_id=TASK_B)
        report = self.report(binding=other)
        self.assertEqual(report["verdict"], subject.NOT_CONCORDANT)
        identity = report["checks"]["request_identity"]
        self.assertEqual(identity["status"], "MISMATCH")
        self.assertEqual(identity["reason"], "BINDING_NOT_FOR_REQUEST")
        self.assertIn("BINDING_NOT_FOR_REQUEST", identity["issues"])

    def test_wrong_request_digest_is_reported_as_identity_mismatch(self):
        other = dict(self.binding, request_sha256="0" * 64)
        report = self.report(binding=other)
        identity = report["checks"]["request_identity"]
        self.assertEqual(identity["status"], "MISMATCH")
        self.assertEqual(identity["reason"], "REQUEST_DIGEST_MISMATCH")
        self.assertEqual(report["verdict"], subject.NOT_CONCORDANT)

    def test_malformed_request_is_reported_not_raised(self):
        broken = dict(self.request, files=self.request["files"][:3])
        report = subject.concordance_report(broken, self.binding, self.observation)
        identity = report["checks"]["request_identity"]
        self.assertEqual(identity["status"], "MISMATCH")
        self.assertIn("REQUEST_FILE_COUNT_INVALID", identity["issues"])
        self.assertEqual(report["verdict"], subject.NOT_CONCORDANT)

    def test_refused_recompute_is_unavailable_not_concordant(self):
        inactive = make_adapter(DOCS_A, running=False)
        report = subject.concordance_report(self.request, self.binding,
                                            self.observation,
                                            rescan=inactive.read)
        self.assertEqual(report["verdict"], subject.UNVERIFIED)
        self.assertEqual(report["reason"], "CONTENT_UNAVAILABLE")
        self.assertEqual(report["checks"]["content"]["status"], "UNAVAILABLE")
        self.assertFalse(subject.is_concordant(report))

    # ------------------------------------------------------------------ hygiene

    def test_report_format_exposes_verdict_reason_and_dimensions(self):
        text = subject.format_report(self.report(rescan=self.adapter.read))
        self.assertIn(f"concordance {subject.CONCORDANCE_SCHEMA}", text)
        self.assertIn("verdict: CONCORDANT", text)
        self.assertIn("reason: NONE", text)
        for name in ("request_identity", "lease_binding", "observation", "content"):
            self.assertIn(f"- {name}: MATCH", text)
        negative = subject.format_report(self.report(observation=None))
        self.assertIn("verdict: NOT_CONCORDANT", negative)
        self.assertIn("observation: MISMATCH (OBSERVATION_NOT_OBJECT)", negative)

    def test_comparator_performs_no_network_access(self):
        with patch("socket.socket.connect",
                   side_effect=AssertionError("network forbidden")):
            positive = self.report(rescan=self.adapter.read)
            negative = self.report(observation=None)
        self.assertEqual(positive["verdict"], subject.CONCORDANT)
        self.assertEqual(negative["verdict"], subject.NOT_CONCORDANT)

    def test_candidate_imports_only_the_versioned_contract_and_stdlib_regex(self):
        tree = ast.parse(pathlib.Path(__file__).with_name(
            "owner_1227g_bounded_reader_verify_observation_identity.py"
        ).read_text(encoding="utf-8"))
        roots = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                roots.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                roots.add(node.module.split(".")[0])
        self.assertTrue(roots <= {"__future__", "re", "jarvis", "hashlib"}, roots)

    def test_observation_schema_constant_matches_versioned_contract(self):
        self.assertEqual(subject.CONCORDANCE_SCHEMA,
                         "JARVIS-M04-LEASE-DOCUMENT-CONCORDANCE/1")
        self.assertEqual(self.observation["schema"], V1_OBSERVATION)
        self.assertEqual(self.observation["lease"], self.binding)


if __name__ == "__main__":
    unittest.main()
