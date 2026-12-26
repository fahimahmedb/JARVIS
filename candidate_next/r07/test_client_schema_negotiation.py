"""Nominal and negative tests for the client schema negotiation adapter (B83-R07).

Run from the repository root:
    python3 -m unittest discover -s candidate_next/r07 -p test_client_schema_negotiation.py

DEV candidate fixture only: the B76 producer contract and the live common
entrypoint source are absent from this sandbox, so every document here is an
independent synthetic fixture. Live integration stays UNKNOWN, not qualified.
"""
from __future__ import annotations

import builtins
import hashlib
import inspect
import json
from pathlib import Path
import socket
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import client_schema_negotiation as csn


def wire(document, *, sort_keys=True, order=None):
    """Serialize one fixture entrypoint to exact wire bytes (its own source)."""
    if order is not None:
        document = {key: document[key] for key in order}
    return json.dumps(document, sort_keys=sort_keys, separators=(",", ":"), allow_nan=False).encode()


def pin(raw):
    return hashlib.sha256(raw).hexdigest()


def entry(ref, **metadata):
    return {"ref": ref, **metadata}


CAP_M01 = entry("cap:m01.platform", owner="M01", status="active")
CAP_M05 = entry("cap:m05.surface", owner="M05", status="active")
REL_25 = entry("rel:2026-12-25.native-release", sha256="a" * 64, channel="dev")

V2 = {
    "schema_version": "2",
    "capabilities": [CAP_M01, CAP_M05],
    "releases": [REL_25],
}

PROJECTION = {
    "capability_refs": ["cap:m01.platform", "cap:m05.surface"],
    "release_refs": ["rel:2026-12-25.native-release"],
}

PUBLIC_SURFACE = {
    "Refusal",
    "Negotiation",
    "negotiate",
    "SCHEMA_VERSION",
    "SUPPORTED_SCHEMA_VERSIONS",
    "LEGACY_SCHEMA_VERSIONS",
}


class ClientSchemaNegotiationTests(unittest.TestCase):
    def negotiate(self, document, **dump):
        raw = wire(document, **dump)
        return csn.negotiate(raw, expected_source_sha256=pin(raw)), raw

    def refuses(self, document, code, *, raw=None, expected=None):
        if raw is None:
            raw = wire(document) if isinstance(document, dict) else document
        if expected is None:
            expected = pin(raw)
        with self.assertRaisesRegex(csn.Refusal, code) as caught:
            csn.negotiate(raw, expected_source_sha256=expected)
        return caught.exception

    # ------------------------------------------------------------- nominal

    def test_nominal_projection_is_exact_scope_and_read_only(self):
        outcome, raw = self.negotiate(V2)
        self.assertEqual(outcome.schema_version, "2")
        self.assertEqual(outcome.projection(), PROJECTION)
        self.assertEqual(set(outcome.projection()), {"capability_refs", "release_refs"})
        self.assertEqual(raw, wire(V2))
        first = outcome.projection()
        first["capability_refs"].append("cap:attacker.injected")
        first.clear()
        self.assertEqual(outcome.projection(), PROJECTION)

    def test_nominal_negotiation_binds_exact_source(self):
        outcome, raw = self.negotiate(V2)
        self.assertEqual(outcome.source_sha256, pin(raw))
        self.assertEqual(len(outcome.source_sha256), 64)

    def test_stable_a_b_identical_canonical_projection(self):
        reordered = {
            "releases": [REL_25],
            "capabilities": [CAP_M05, CAP_M01],
            "schema_version": "2",
        }
        a, raw_a = self.negotiate(V2)
        b, raw_b = self.negotiate(reordered, sort_keys=False,
                                  order=("releases", "capabilities", "schema_version"))
        self.assertNotEqual(raw_a, raw_b)
        self.assertNotEqual(a.source_sha256, b.source_sha256)
        self.assertEqual(a.projection(), b.projection())
        self.assertEqual(a.canonical_projection(), b.canonical_projection())
        for _ in range(3):
            self.assertEqual(csn.negotiate(raw_a, expected_source_sha256=pin(raw_a)).canonical_projection(),
                             a.canonical_projection())

    def test_empty_sections_project_empty_refs(self):
        document = {"schema_version": "2", "capabilities": [], "releases": []}
        outcome, _ = self.negotiate(document)
        self.assertEqual(outcome.projection(), {"capability_refs": [], "release_refs": []})
        self.assertEqual(outcome.canonical_projection(), '{"capability_refs":[],"release_refs":[]}')

    # ---------------------------------------------------- version negotiation

    def test_incompatible_version_refuses_without_fallback(self):
        for version in ("1", "3", "2.0", 2, None):
            with self.subTest(version=version):
                document = dict(V2)
                if version is None:
                    document.pop("schema_version")
                else:
                    document["schema_version"] = version
                self.refuses(document, "SCHEMA_VERSION_INCOMPATIBLE")

    def test_no_legacy_replay_and_no_version_override_channel(self):
        legacy = {"schema_version": "1", "caps": [entry("cap:m01.platform")], "rels": []}
        self.refuses(legacy, "SCHEMA_VERSION_INCOMPATIBLE")
        legacy_shaped_like_v2 = {"schema_version": "1", "capabilities": [CAP_M01], "releases": []}
        self.refuses(legacy_shaped_like_v2, "SCHEMA_VERSION_INCOMPATIBLE")
        # A refusal is terminal and repeatable: no cached translation is replayed.
        raw = wire(legacy_shaped_like_v2)
        for _ in range(2):
            with self.assertRaisesRegex(csn.Refusal, "SCHEMA_VERSION_INCOMPATIBLE"):
                csn.negotiate(raw, expected_source_sha256=pin(raw))
        # The only call surface cannot widen the accepted versions (no fallback).
        self.assertEqual(set(inspect.signature(csn.negotiate).parameters),
                         {"payload", "expected_source_sha256"})
        self.assertEqual(csn.SUPPORTED_SCHEMA_VERSIONS, ("2",))
        self.assertIn("1", csn.LEGACY_SCHEMA_VERSIONS)

    # ----------------------------------------------------------- exact source

    def test_exact_source_pin_refuses_byte_drift(self):
        raw = wire(V2)
        held = pin(raw)  # the consumer-held pin of the exact accepted source
        self.assertEqual(csn.negotiate(raw, expected_source_sha256=held).projection(), PROJECTION)
        drifted = [
            raw + b" ",
            raw.replace(b'"schema_version":"2"', b'"schema_version": "2"', 1),
            wire(V2, sort_keys=False, order=("schema_version", "releases", "capabilities")),
            wire({"schema_version": "2", "capabilities": [CAP_M01], "releases": [REL_25]}),
        ]
        for candidate in drifted:
            with self.subTest(drift=len(candidate)):
                self.refuses(None, "SOURCE_MISMATCH", raw=candidate, expected=held)
        with self.assertRaisesRegex(csn.Refusal, "SOURCE_MISMATCH"):
            csn.negotiate(raw, expected_source_sha256=pin(wire(V2, sort_keys=False)))
        with self.assertRaisesRegex(csn.Refusal, "SOURCE_MISMATCH"):
            csn.negotiate(raw, expected_source_sha256="0" * 64)

    def test_source_pin_shape_is_validated(self):
        raw = wire(V2)
        for bad_pin in ("", "abc", "A" * 64, "0" * 63, None, 42, "0" * 66):
            with self.subTest(pin=bad_pin):
                with self.assertRaisesRegex(csn.Refusal, "SOURCE_PIN_INVALID"):
                    csn.negotiate(raw, expected_source_sha256=bad_pin)

    # ------------------------------------------------------------- exact scope

    def test_producer_contract_and_other_sections_refused(self):
        # Distinct B76 producer compatibility contract: never consumed here.
        for extra in ("producer_contract", "compatibility", "registry", "ui", "fallback"):
            with self.subTest(extra=extra):
                self.refuses({**V2, extra: {}}, "ENTRYPOINT_FIELD_SCOPE")
        missing_releases = {"schema_version": "2", "capabilities": [CAP_M01]}
        self.refuses(missing_releases, "ENTRYPOINT_FIELD_SCOPE")

    def test_entry_metadata_is_projected_out_not_projected_in(self):
        noisy = {
            "schema_version": "2",
            "capabilities": [entry("cap:m01.platform", secret="private", history=[1, 2])],
            "releases": [entry("rel:2026-12-25.native-release", uri="https://example.invalid")],
        }
        outcome, _ = self.negotiate(noisy)
        self.assertEqual(outcome.projection(), {
            "capability_refs": ["cap:m01.platform"],
            "release_refs": ["rel:2026-12-25.native-release"],
        })
        self.assertNotIn("secret", outcome.canonical_projection())
        self.assertNotIn("example.invalid", outcome.canonical_projection())

    # ------------------------------------------------------ malformed / refs

    def test_malformed_documents_refused(self):
        cases = [
            (b"{not json", "ENTRYPOINT_MALFORMED"),
            (b"", "ENTRYPOINT_SIZE"),
            (b"[]", "ENTRYPOINT_MALFORMED"),
            (b'{"schema_version":"2","schema_version":"2","capabilities":[],"releases":[]}',
             "ENTRYPOINT_MALFORMED"),
            (wire({"schema_version": "2", "capabilities": {}, "releases": []}), "ENTRYPOINT_MALFORMED"),
            (wire({"schema_version": "2", "capabilities": ["cap:m01.platform"], "releases": []}),
             "REF_INVALID"),
            (wire({"schema_version": "2", "capabilities": [entry("cap:m01.platform")], "releases": [{}]}),
             "REF_INVALID"),
        ]
        for raw, code in cases:
            with self.subTest(code=code, raw=raw[:40]):
                self.refuses(None, code, raw=raw)

    def test_invalid_ref_identifiers_refused(self):
        for bad in ("", "../outside.txt", "cap:with space", "cap:\u202e", "a" * 100, 7, None):
            with self.subTest(ref=bad):
                document = {"schema_version": "2", "capabilities": [{"ref": bad}], "releases": []}
                self.refuses(document, "REF_INVALID")

    def test_duplicate_refs_refused(self):
        document = {"schema_version": "2",
                    "capabilities": [CAP_M01, entry("cap:m01.platform", owner="other")],
                    "releases": []}
        self.refuses(document, "REF_DUPLICATE")

    def test_payload_type_and_size_bounds(self):
        for bad in ("{}", None, {"schema_version": "2"}, 7, ["x"]):
            with self.subTest(payload=bad):
                with self.assertRaisesRegex(csn.Refusal, "ENTRYPOINT_TYPE"):
                    csn.negotiate(bad, expected_source_sha256="0" * 64)
        oversized = b"x" * (csn.MAX_ENTRYPOINT_BYTES + 1)
        self.refuses(None, "ENTRYPOINT_SIZE", raw=oversized)

    # ----------------------------------------------------- read-only, no I/O

    def test_negotiation_is_pure_no_file_no_network_no_registry(self):
        raw = wire(V2)
        with patch.object(builtins, "open", side_effect=AssertionError("file access forbidden")), \
                patch.object(socket.socket, "connect", side_effect=AssertionError("network forbidden")), \
                patch.object(socket.socket, "connect_ex", side_effect=AssertionError("network forbidden")):
            outcome = csn.negotiate(raw, expected_source_sha256=pin(raw))
            self.assertEqual(outcome.projection(), PROJECTION)
        self.assertEqual(raw, wire(V2))
        # No second registry/UI: the module surface is exactly the documented one.
        self.assertEqual(set(csn.__all__), PUBLIC_SURFACE)
        self.assertEqual(sorted(csn.__all__), sorted(PUBLIC_SURFACE))
        self.assertFalse(any(name.lower() in {"registry", "store", "cache", "ui", "fallback"}
                             for name in vars(csn)))


if __name__ == "__main__":
    unittest.main()
