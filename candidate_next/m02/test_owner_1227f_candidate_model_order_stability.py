"""Order-stability vectors for the M02 candidate adapter (OWNER 2026-12-27 F).

DEV_CANDIDATE_ONLY: local deterministic fixtures against the versioned
``jarvis.model`` contracts.  No model query, no network, no subprocess, no
user data, no product qualification.

Coverage (acceptance):

* positive -- same fields as ``candidates_checked``, order/identity/metadata
  preserved through vector, prompt envelope, JSON round trip, and proposal
  round trip, with verified (recomputed, order-sensitive) catalog digests;
* negative -- duplicate candidate identity refused (``INVALID_CANDIDATE``),
  result not proposed in the input refused (``PROPOSAL_OUTSIDE_CATALOG``),
  malformed proposals, tampered vectors, and foreign bound digests refused;
* isolation -- the whole flow runs with network, HTTP, and subprocess client
  entry points patched to raise, plus a static check that the candidate source
  contains no model client at all.
"""

from __future__ import annotations

import hashlib
import json
import sys
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

_HERE = Path(__file__).resolve().parent
_REPO_ROOT = _HERE.parents[1]
for _p in (str(_HERE), str(_REPO_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import owner_1227f_candidate_model_order_stability as cand  # noqa: E402
from jarvis.core import Refusal  # noqa: E402
from jarvis.model import (  # noqa: E402
    DeterministicBackend,
    candidates_checked,
    validate_proposal,
)


def tid(name: str) -> str:
    return hashlib.sha256(name.encode("utf-8")).hexdigest()


def entry(name: str, label: str | None = None) -> dict:
    return {"task_id": tid(name), "label": label if label is not None else f"task {name}"}


def sample() -> list:
    """Four ordered candidates with multibyte/metadata-bearing labels."""
    return [
        entry("alpha", "run alpha"),
        entry("beta", "exécuter βeta"),
        entry("gamma", "計画 gamma"),
        entry("delta", "delta \U0001F600 payload"),
    ]


def proposal(decision: str, task_id) -> dict:
    return {"decision": decision, "task_id": task_id}


class OrderIdentityMetadataTests(unittest.TestCase):
    """Positive vectors: order, identity, and prompt metadata are preserved."""

    def test_vector_preserves_input_order_identity_and_metadata(self):
        raw = sample()
        vector = cand.build_vector(raw)
        self.assertEqual(vector.size, 4)
        self.assertEqual([e.position for e in vector.entries], [0, 1, 2, 3])
        self.assertEqual([e.choice for e in vector.entries], ["C1", "C2", "C3", "C4"])
        self.assertEqual([e.task_id for e in vector.entries], [c["task_id"] for c in raw])
        for got, want in zip(vector.entries, raw):
            self.assertEqual(got.label.encode("utf-8"), want["label"].encode("utf-8"))
        self.assertEqual(vector.choices, {
            "C1": raw[0]["task_id"], "C2": raw[1]["task_id"],
            "C3": raw[2]["task_id"], "C4": raw[3]["task_id"],
        })

    def test_prompt_envelope_matches_both_versioned_prompt_shapes(self):
        raw = sample()
        env = cand.selection_prompt(raw)
        self.assertEqual(set(env), {
            "system", "candidates", "choices", "catalog", "catalog_sha256", "size",
        })
        # The instruction is verbatim from the versioned source.
        model_src = (_REPO_ROOT / "jarvis" / "model.py").read_text(encoding="utf-8")
        self.assertIn(cand.SELECTION_INSTRUCTION, model_src)
        # Shape used by the generic user message: full candidate dicts, in order.
        self.assertEqual([(c["task_id"], c["label"]) for c in env["candidates"]],
                         [(c["task_id"], c["label"]) for c in raw])
        self.assertTrue(all(set(c) == {"position", "choice", "task_id", "label"}
                             for c in env["candidates"]))
        # Shape used by the structured-output catalog: {"choice","label"} only.
        self.assertTrue(all(set(c) == {"choice", "label"} for c in env["catalog"]))
        self.assertEqual([c["choice"] for c in env["catalog"]],
                         ["C1", "C2", "C3", "C4"])
        self.assertEqual([c["label"] for c in env["catalog"]],
                         [c["label"] for c in raw])
        # Identity mapping, like jarvis.model short_choices.
        self.assertEqual(list(env["choices"].values()), [c["task_id"] for c in raw])
        self.assertEqual(env["catalog_sha256"], cand.build_vector(raw).catalog_sha256)
        self.assertEqual(env["size"], 4)

    def test_envelope_json_round_trip_is_stable_and_ordered(self):
        env = cand.selection_prompt(sample())
        again = json.loads(json.dumps(env, ensure_ascii=False))
        self.assertEqual(again, env)
        self.assertEqual(list(again["choices"]), ["C1", "C2", "C3", "C4"])
        self.assertEqual(list(again["choices"].values()),
                         [c["task_id"] for c in sample()])
        self.assertEqual(list(again["catalog"]), list(env["catalog"]))

    def test_digest_is_stable_and_order_and_content_sensitive(self):
        raw = sample()
        base = cand.build_vector(raw).catalog_sha256
        self.assertRegex(base, r"^[0-9a-f]{64}$")
        self.assertEqual(cand.build_vector(sample()).catalog_sha256, base)
        # Independent recomputation over the versioned admission result.
        blob = json.dumps(candidates_checked(raw), ensure_ascii=False,
                          sort_keys=True, separators=(",", ":")).encode("utf-8")
        self.assertEqual(hashlib.sha256(blob).hexdigest(), base)
        # Reordering or editing a label changes catalog identity.
        self.assertNotEqual(cand.build_vector(list(reversed(raw))).catalog_sha256, base)
        edited = sample()
        edited[2] = dict(edited[2], label="edited metadata")
        self.assertNotEqual(cand.build_vector(edited).catalog_sha256, base)
        self.assertEqual(cand.catalog_digest(raw), base)

    def test_proposal_round_trip_resolves_to_vector_position(self):
        raw = sample()
        vector = cand.build_vector(raw)
        admitted = cand.admit_proposal(vector, proposal("SELECT", tid("gamma")),
                                       bound_to=vector.catalog_sha256)
        self.assertEqual(admitted, {"decision": "SELECT", "task_id": tid("gamma")})
        self.assertEqual(cand.resolve_choice(vector, "C3"), tid("gamma"))
        self.assertEqual(vector.entries[2].task_id, admitted["task_id"])
        self.assertEqual(vector.entries[2].label, raw[2]["label"])
        self.assertEqual(cand.admit_proposal(vector, proposal("PARK", None)),
                         {"decision": "PARK", "task_id": None})
        self.assertEqual(cand.resolve_choice(vector, "PARK"), None)

    def test_admission_matches_versioned_validate_and_deterministic_backend(self):
        raw = sample()
        vector = cand.build_vector(raw)
        checked = candidates_checked(raw)
        for pid in (raw[0]["task_id"], raw[3]["task_id"]):
            value = proposal("SELECT", pid)
            self.assertEqual(cand.admit_proposal(vector, value),
                             validate_proposal(value, checked))
        self.assertEqual(cand.deterministic_proposal(vector),
                         DeterministicBackend().propose(raw))
        empty = cand.build_vector([])
        self.assertEqual(cand.deterministic_proposal(empty),
                         DeterministicBackend().propose([]))
        self.assertEqual(cand.deterministic_proposal(empty),
                         {"decision": "PARK", "task_id": None})

    def test_empty_catalog_parks_and_limit_is_twenty(self):
        empty = cand.selection_prompt([])
        self.assertEqual(empty["size"], 0)
        self.assertEqual(empty["candidates"], [])
        self.assertEqual(empty["choices"], {})
        self.assertEqual(cand.admit_proposal(cand.build_vector([]),
                                             proposal("PARK", None)),
                         {"decision": "PARK", "task_id": None})
        with self.assertRaisesRegex(Refusal, "PROPOSAL_OUTSIDE_CATALOG"):
            cand.admit_proposal(cand.build_vector([]), proposal("SELECT", tid("any")))

        twenty = [entry(f"t{i:02d}") for i in range(20)]
        env = cand.selection_prompt(twenty)
        self.assertEqual(env["size"], 20)
        self.assertEqual(list(env["choices"])[19], "C20")
        self.assertEqual([c["task_id"] for c in env["candidates"]],
                         [c["task_id"] for c in twenty])
        with self.assertRaisesRegex(Refusal, "CANDIDATE_LIMIT"):
            cand.selection_prompt([entry("over") for _ in range(21)])

    def test_resolve_choice_is_exact_and_bounded(self):
        vector = cand.build_vector(sample())
        for key, item in zip(["C1", "C2", "C3", "C4"], sample()):
            self.assertEqual(cand.resolve_choice(vector, key), item["task_id"])
        for bad in ("C5", "c1", "", "C0", 7, None, "PARK "):
            with self.assertRaisesRegex(Refusal, "CHOICE_OUTSIDE_CATALOG"):
                cand.resolve_choice(vector, bad)

    def test_input_is_isolated_from_the_vector(self):
        raw = sample()
        vector = cand.build_vector(raw)
        raw[0]["label"] = "mutated after build"
        raw.append(entry("injected"))
        env = cand.prompt_envelope(vector)
        self.assertEqual(env["size"], 4)
        self.assertEqual(env["candidates"][0]["label"], "run alpha")
        self.assertNotEqual(env["catalog_sha256"],
                            cand.build_vector(raw).catalog_sha256)
        self.assertEqual(cand.build_vector(raw).size, 5)


class CandidatesCheckedEquivalenceTests(unittest.TestCase):
    """The adapter accepts exactly what the versioned contract accepts."""

    def _table(self):
        good = sample()
        return [
            ("non-list-str", "not-a-list"),
            ("non-list-tuple", tuple(good)),
            ("over-limit", [entry(f"x{i}") for i in range(21)]),
            ("element-not-dict", [tid("a")]),
            ("missing-label", [{"task_id": tid("a")}]),
            ("extra-field", [{"task_id": tid("a"), "label": "l", "priority": 1}]),
            ("id-too-short", [{"task_id": "abc", "label": "l"}]),
            ("id-uppercase", [{"task_id": tid("a").upper(), "label": "l"}]),
            ("id-65-hex", [{"task_id": tid("a") + "0", "label": "l"}]),
            ("id-not-str", [{"task_id": 7, "label": "l"}]),
            ("duplicate-identity",
             [{"task_id": tid("a"), "label": "one"},
              {"task_id": tid("a"), "label": "two"}]),
            ("label-not-str", [{"task_id": tid("a"), "label": 7}]),
            ("label-513-bytes", [{"task_id": tid("a"), "label": "x" * 513}]),
            ("label-512-bytes", [{"task_id": tid("a"), "label": "x" * 512}]),
            ("duplicate-label-allowed", [entry("a", "same"), entry("b", "same")]),
            ("empty", []),
            ("nominal", good),
        ]

    def test_same_outcomes_as_candidates_checked(self):
        for name, payload in self._table():
            with self.subTest(case=name):
                try:
                    expected = ("ok", candidates_checked(payload))
                except Refusal as exc:
                    expected = ("refused", str(exc))
                try:
                    got = ("ok", cand.build_vector(payload))
                except Refusal as exc:
                    got = ("refused", str(exc))
                self.assertEqual(got[0], expected[0])
                if expected[0] == "refused":
                    self.assertEqual(got[1], expected[1])
                else:
                    self.assertEqual(
                        [(e.task_id, e.label) for e in got[1].entries],
                        [(c["task_id"], c["label"]) for c in expected[1]],
                    )
                # selection_prompt surfaces the identical refusal contract.
                if expected[0] == "refused":
                    with self.assertRaisesRegex(Refusal, expected[1]):
                        cand.selection_prompt(payload)

    def test_label_byte_boundary_is_utf8_aware(self):
        base = [{"task_id": tid("a"), "label": "é" * 256}]  # 512 UTF-8 bytes
        vector = cand.build_vector(base)
        self.assertEqual(vector.entries[0].label, "é" * 256)
        too_long = [{"task_id": tid("a"), "label": "é" * 256 + "x"}]
        with self.assertRaisesRegex(Refusal, "INVALID_CANDIDATE"):
            cand.build_vector(too_long)


class RefusalTests(unittest.TestCase):
    """Negative vectors: duplicates, unproposed results, tampered vectors."""

    def test_duplicate_candidate_identity_is_refused_without_model_query(self):
        dup = [{"task_id": tid("a"), "label": "first"},
               {"task_id": tid("a"), "label": "second"}]
        with self.assertRaisesRegex(Refusal, "INVALID_CANDIDATE"):
            cand.build_vector(dup)
        with self.assertRaisesRegex(Refusal, "INVALID_CANDIDATE"):
            cand.selection_prompt(dup)
        with self.assertRaisesRegex(Refusal, "INVALID_CANDIDATE"):
            cand.catalog_digest(dup)

    def test_result_not_proposed_in_the_input_is_refused(self):
        vector = cand.build_vector(sample())
        half = cand.build_vector(sample()[:2])
        cases = [
            proposal("SELECT", tid("omega")),          # well-formed, absent
            proposal("SELECT", None),                  # not an admitted identity
            proposal("SELECT", ""),                    # empty identity
            proposal("PARK", tid("alpha")),            # PARK must carry None
            proposal("SELECT ", tid("alpha")),         # unknown decision
            proposal("select", tid("alpha")),
        ]
        for value in cases:
            with self.subTest(value=value):
                with self.assertRaisesRegex(Refusal,
                                            "PROPOSAL_OUTSIDE_CATALOG|INVALID_PROPOSAL_FIELDS"):
                    cand.admit_proposal(vector, value)
        # Present in the batch, but not proposed in this half-catalog input.
        with self.assertRaisesRegex(Refusal, "PROPOSAL_OUTSIDE_CATALOG"):
            cand.admit_proposal(half, proposal("SELECT", tid("delta")))

    def test_proposal_field_shape_violations_are_refused(self):
        vector = cand.build_vector(sample())
        bad_values = [
            {"decision": "SELECT"},                                  # missing task_id
            {"decision": "PARK", "task_id": None, "extra": 1},        # extra field
            {"decision": "SELECT", "task_id": tid("alpha"), "why": ""},  # extra field
            ["SELECT", tid("alpha")],                                 # not a dict
            {"task_id": tid("alpha")},                                # missing decision
        ]
        for value in bad_values:
            with self.subTest(value=value):
                with self.assertRaisesRegex(Refusal, "INVALID_PROPOSAL_FIELDS"):
                    cand.admit_proposal(vector, value)

    def test_bound_digest_mismatch_is_refused(self):
        vector = cand.build_vector(sample())
        other = cand.build_vector(sample()[:2])
        good = proposal("SELECT", tid("gamma"))
        self.assertEqual(cand.admit_proposal(vector, good,
                                             bound_to=vector.catalog_sha256)["task_id"],
                         tid("gamma"))
        with self.assertRaisesRegex(Refusal, "CATALOG_DIGEST_MISMATCH"):
            cand.admit_proposal(vector, good, bound_to=other.catalog_sha256)
        with self.assertRaisesRegex(Refusal, "CATALOG_DIGEST_MISMATCH"):
            cand.verify_vector(vector, other.catalog_sha256)
        self.assertEqual(cand.verify_vector(vector, vector.catalog_sha256), vector)

    def test_tampered_vectors_fail_closed(self):
        vector = cand.build_vector(sample())
        entries = vector.entries
        head = entries[0]

        tampered_choice = cand.CandidateVector(
            entries=(cand.VectorEntry(head.position, "C99", head.task_id, head.label),
                     ) + entries[1:],
            catalog_sha256=vector.catalog_sha256)
        tampered_label = cand.CandidateVector(
            entries=(cand.VectorEntry(head.position, head.choice, head.task_id, "edited"),
                    ) + entries[1:],
            catalog_sha256=vector.catalog_sha256)
        duplicated = cand.CandidateVector(entries=entries + (entries[0],),
                                          catalog_sha256=vector.catalog_sha256)
        bad_identity = cand.CandidateVector(
            entries=(cand.VectorEntry(head.position, head.choice, "nothex", head.label),
                    ) + entries[1:],
            catalog_sha256=vector.catalog_sha256)
        oversized_label = cand.CandidateVector(
            entries=(cand.VectorEntry(head.position, head.choice, head.task_id,
                                      "x" * 513),) + entries[1:],
            catalog_sha256=vector.catalog_sha256)
        bad_digest = cand.CandidateVector(entries=entries, catalog_sha256="0" * 64)

        for tampered, reason in [
            (tampered_choice, "VECTOR_INCONSISTENT"),
            (duplicated, "VECTOR_INCONSISTENT"),
            (bad_identity, "VECTOR_INCONSISTENT"),
            (oversized_label, "VECTOR_INCONSISTENT"),
            (tampered_label, "CATALOG_DIGEST_MISMATCH"),
            (bad_digest, "CATALOG_DIGEST_MISMATCH"),
        ]:
            with self.subTest(reason=reason):
                with self.assertRaisesRegex(Refusal, reason):
                    cand.prompt_envelope(tampered)
                with self.assertRaisesRegex(Refusal, reason):
                    cand.admit_proposal(tampered, proposal("PARK", None))
                with self.assertRaisesRegex(Refusal, reason):
                    cand.deterministic_proposal(tampered)
                with self.assertRaisesRegex(Refusal, reason):
                    cand.resolve_choice(tampered, "C1")

    def test_non_vector_inputs_are_refused(self):
        for bad in (None, "vector", 3, {"entries": (), "catalog_sha256": "0" * 64}):
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(Refusal, "VECTOR_INCONSISTENT"):
                    cand.prompt_envelope(bad)


class NoModelQueryTests(unittest.TestCase):
    """The full flow is local: no network, HTTP, subprocess, or model client."""

    def test_full_flow_under_forbidden_network_http_and_subprocess(self):
        raw = sample()
        vector = None
        with patch("socket.socket.connect",
                   side_effect=AssertionError("network forbidden")), \
             patch("socket.create_connection",
                   side_effect=AssertionError("network forbidden")), \
             patch("http.client.HTTPConnection.request",
                   side_effect=AssertionError("model query forbidden")), \
             patch("subprocess.run", side_effect=AssertionError("subprocess forbidden")), \
             patch("subprocess.Popen", side_effect=AssertionError("subprocess forbidden")):
            vector = cand.build_vector(raw)
            env = cand.prompt_envelope(vector)
            self.assertEqual(env["size"], 4)
            self.assertIsNotNone(cand.verify_vector(vector))
            self.assertEqual(cand.admit_proposal(vector, proposal("SELECT", tid("beta"))),
                             {"decision": "SELECT", "task_id": tid("beta")})
            self.assertEqual(cand.admit_proposal(vector, proposal("PARK", None)),
                             {"decision": "PARK", "task_id": None})
            self.assertEqual(cand.resolve_choice(vector, "C4"), tid("delta"))
            self.assertEqual(cand.deterministic_proposal(vector),
                             DeterministicBackend().propose(raw))
            with self.assertRaisesRegex(Refusal, "INVALID_CANDIDATE"):
                cand.build_vector([{"task_id": tid("a"), "label": "l"},
                                   {"task_id": tid("a"), "label": "l2"}])
            with self.assertRaisesRegex(Refusal, "PROPOSAL_OUTSIDE_CATALOG"):
                cand.admit_proposal(vector, proposal("SELECT", tid("omega")))

    def test_candidate_source_contains_no_model_client(self):
        """AST check: no network/HTTP/subprocess identifier is used in code."""
        import ast

        source = Path(cand.__file__).read_text(encoding="utf-8")
        tree = ast.parse(source)
        identifiers = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                identifiers.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                identifiers.add(node.module or "")
            elif isinstance(node, ast.Name):
                identifiers.add(node.id)
            elif isinstance(node, ast.Attribute):
                identifiers.add(node.attr)
        forbidden = ("socket", "subprocess", "http", "urllib", "requests",
                     "model_transport", "LocalBackend", "_transport",
                     "HTTPConnection", "create_connection")
        for token in forbidden:
            with self.subTest(forbidden=token):
                self.assertFalse(any(i == token or i.startswith(token + ".")
                                    for i in identifiers),
                                 f"{token} used as code identifier: {identifiers}")
        for reused in ("candidates_checked", "validate_proposal", "strict_json"):
            with self.subTest(reused=reused):
                self.assertIn(reused, identifiers)
                self.assertIn(reused, source)

    def test_cli_demo_is_deterministic_and_local(self):
        payload = json.dumps(sample(), ensure_ascii=False)
        out = StringIO()
        with redirect_stdout(out):
            rc = cand.main(["prog", payload])
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(out.getvalue()),
                         cand.selection_prompt(sample()))
        # Idempotent: same argument, byte-identical output.
        out2 = StringIO()
        with redirect_stdout(out2):
            self.assertEqual(cand.main(["prog", payload]), 0)
        self.assertEqual(out2.getvalue(), out.getvalue())
        # Malformed/duplicate input fails closed with a refusal on stdout.
        bad = json.dumps([{"task_id": tid("a"), "label": "l"},
                          {"task_id": tid("a"), "label": "l2"}])
        out3 = StringIO()
        with redirect_stdout(out3):
            rc = cand.main(["prog", bad])
        self.assertEqual(rc, 3)
        self.assertEqual(json.loads(out3.getvalue()),
                         {"refusal": "INVALID_CANDIDATE"})


if __name__ == "__main__":
    unittest.main()
