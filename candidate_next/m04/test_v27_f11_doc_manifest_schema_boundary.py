"""Boundary and negative-render tests for the V27 F11 document manifest schema.

Covers, in order: transport parsing, size/depth limits, strict schema,
secret/external/policy security, render audit drift, and the write-once
idempotent pipeline.  Every rejection is asserted to leave the scratch output
directory byte-for-byte untouched.  Local DEV only: no network, no model, no
production path.
"""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_f11_doc_manifest_schema_boundary as mod


_TMP_ROOT = "/tmp/opencode" if os.path.isdir("/tmp/opencode") else None


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


SRC_REF = "budget-note@r1"
SRC_SHA = _sha("canonical local source bytes")
SRC2_REF = "budget-appendix@r2"
SRC2_SHA = _sha("appendix bytes")
DOC_ID = "q4-budget-note"
FORMULA_TEXT = "growth = (120 - 100) / 100"


def valid_manifest() -> dict:
    return {
        "manifest_version": mod.MANIFEST_VERSION,
        "document_id": DOC_ID,
        "format": "md",
        "title": "Q4 budget note",
        "sections": [
            {
                "heading": "Summary",
                "body": "Spend grew 10 percent.\nDetails follow.",
                "formula": "",
                "citations": [SRC_REF],
            },
            {
                "heading": "Math",
                "body": "Growth is computed below.",
                "formula": FORMULA_TEXT,
                "citations": [SRC_REF, SRC2_REF],
            },
        ],
        "sources": [
            {"source_ref": SRC_REF, "sha256": SRC_SHA},
            {"source_ref": SRC2_REF, "sha256": SRC2_SHA},
        ],
        "dependencies": [],
    }


def valid_policy(**overrides) -> mod.DocPolicy:
    sources = overrides.get("allowed_sources", {SRC_REF: SRC_SHA, SRC2_REF: SRC2_SHA})
    deps = overrides.get("allowed_dependencies", ())
    return mod.DocPolicy(sources, deps)


def valid_raw(payload: dict | None = None) -> str:
    return json.dumps(payload if payload is not None else valid_manifest())


class ScratchCase(unittest.TestCase):
    """Base class owning one throwaway scratch directory per test."""

    def setUp(self) -> None:
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="f11_", dir=_TMP_ROOT))
        self.out = self.tmp / "out"

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def out_path(self, name: str) -> pathlib.Path:
        return self.out / name

    def snapshot(self):
        if not self.out.is_dir():
            return None
        return {
            name: self.out_path(name).read_bytes()
            for name in sorted(os.listdir(self.out))
        }


# --- transport boundary ------------------------------------------------------


class ParseBoundaryTests(unittest.TestCase):
    def test_valid_str_and_bytes_parse(self) -> None:
        raw = valid_raw()
        for candidate in (raw, raw.encode("utf-8")):
            payload, violations = mod.parse_manifest_payload(candidate)
            self.assertEqual(violations, ())
            self.assertEqual(payload, valid_manifest())

    def test_non_text_payload_rejected(self) -> None:
        for candidate in (123, None, True, ["list"], {"already": "parsed"}):
            payload, violations = mod.parse_manifest_payload(candidate)
            self.assertIsNone(payload)
            self.assertEqual([v.code for v in violations], ["MALFORMED_PAYLOAD"])

    def test_invalid_utf8_bytes_rejected(self) -> None:
        payload, violations = mod.parse_manifest_payload(b'{"title": "\xff\xfe"}')
        self.assertIsNone(payload)
        self.assertEqual([v.code for v in violations], ["MALFORMED_JSON"])

    def test_oversized_payload_rejected(self) -> None:
        raw = '{"a": "' + "x" * (mod.MAX_PAYLOAD_BYTES + 8) + '"}'
        payload, violations = mod.parse_manifest_payload(raw)
        self.assertIsNone(payload)
        self.assertEqual([v.code for v in violations], ["PAYLOAD_TOO_LARGE"])

    def test_truncated_json_rejected(self) -> None:
        truncated = valid_raw()[: len(valid_raw()) // 2]
        payload, violations = mod.parse_manifest_payload(truncated)
        self.assertIsNone(payload)
        self.assertEqual([v.code for v in violations], ["MALFORMED_JSON"])

    def test_duplicate_keys_rejected_without_repair(self) -> None:
        payload, violations = mod.parse_manifest_payload('{"a": 1, "a": 2}')
        self.assertIsNone(payload)
        self.assertEqual([v.code for v in violations], ["MALFORMED_JSON"])

    def test_non_finite_constants_rejected(self) -> None:
        for raw in ("NaN", "Infinity", '{"a": -Infinity}', '{"a": Infinity}'):
            payload, violations = mod.parse_manifest_payload(raw)
            self.assertIsNone(payload)
            self.assertEqual([v.code for v in violations], ["MALFORMED_JSON"])

    def test_exponent_overflow_float_caught_by_size_boundary(self) -> None:
        # "1e999" is valid JSON syntax; it decodes to +inf and the size
        # boundary is what refuses the non-finite value before generation.
        payload, violations = mod.parse_manifest_payload('{"a": 1e999}')
        self.assertIsNotNone(payload)
        self.assertEqual(violations, ())
        self.assertEqual(
            [v.code for v in mod.check_size_boundaries(payload)],
            ["OVERSIZED_VALUE"],
        )

    def test_non_object_root_rejected(self) -> None:
        for raw in ("[1, 2]", '"plain text"', "42", "null", "true"):
            payload, violations = mod.parse_manifest_payload(raw)
            self.assertIsNone(payload)
            self.assertEqual([v.code for v in violations], ["MALFORMED_PAYLOAD"])


# --- size / depth boundary -----------------------------------------------------


class SizeBoundaryTests(unittest.TestCase):
    def test_valid_payload_within_boundaries(self) -> None:
        self.assertEqual(mod.check_size_boundaries(valid_manifest()), ())

    def test_depth_limit_boundary(self) -> None:
        nested: dict = {}
        for _ in range(mod.MAX_DEPTH):
            nested = {"n": nested}
        self.assertEqual(mod.check_size_boundaries(nested), ())
        nested = {"n": nested}
        violations = mod.check_size_boundaries(nested)
        self.assertEqual([v.code for v in violations], ["MALFORMED_BOUNDARY"])

    def test_long_string_rejected(self) -> None:
        violations = mod.check_size_boundaries({"a": "x" * (mod.MAX_STRING_CHARS + 1)})
        self.assertEqual([v.code for v in violations], ["OVERSIZED_VALUE"])

    def test_giant_integer_rejected(self) -> None:
        violations = mod.check_size_boundaries({"a": 10 ** (mod.MAX_NUMBER_DIGITS)})
        self.assertEqual([v.code for v in violations], ["OVERSIZED_VALUE"])

    def test_non_finite_float_rejected(self) -> None:
        violations = mod.check_size_boundaries({"a": float("inf")})
        self.assertEqual([v.code for v in violations], ["OVERSIZED_VALUE"])

    def test_oversized_container_rejected(self) -> None:
        big_dict = {f"k{index}": 1 for index in range(mod.MAX_CONTAINER_ITEMS + 1)}
        big_list = list(range(mod.MAX_CONTAINER_ITEMS + 1))
        self.assertEqual(
            [v.code for v in mod.check_size_boundaries(big_dict)],
            ["MALFORMED_BOUNDARY"],
        )
        self.assertEqual(
            [v.code for v in mod.check_size_boundaries(big_list)],
            ["MALFORMED_BOUNDARY"],
        )

    def test_non_json_python_type_rejected(self) -> None:
        violations = mod.check_size_boundaries({"a": {1, 2}})
        self.assertEqual([v.code for v in violations], ["MALFORMED_BOUNDARY"])


# --- schema boundary ------------------------------------------------------------


class SchemaBoundaryTests(unittest.TestCase):
    def codes(self, payload) -> list:
        return [v.code for v in mod.validate_manifest(payload)]

    def test_valid_manifest_has_no_violations(self) -> None:
        self.assertEqual(mod.validate_manifest(valid_manifest()), ())

    def test_unknown_root_field_rejected(self) -> None:
        payload = valid_manifest()
        payload["backdoor"] = True
        violations = mod.validate_manifest(payload)
        self.assertEqual([v.code for v in violations], ["UNKNOWN_FIELD"])
        self.assertEqual(violations[0].path, "$.backdoor")

    def test_every_required_field_is_enforced(self) -> None:
        for field in valid_manifest():
            payload = valid_manifest()
            payload.pop(field)
            violations = mod.validate_manifest(payload)
            self.assertIn("MISSING_FIELD", [v.code for v in violations], field)
            self.assertEqual(violations[0].path, f"$.{field}")

    def test_wrong_types_rejected_per_field(self) -> None:
        wrong = {
            "manifest_version": 1,
            "document_id": 5,
            "format": ["md"],
            "title": None,
            "sections": {},
            "sources": 0,
            "dependencies": "stdlib",
        }
        for field, value in wrong.items():
            payload = valid_manifest()
            payload[field] = value
            self.assertIn("WRONG_TYPE", self.codes(payload), field)

    def test_missing_source_hash_has_dedicated_code(self) -> None:
        payload = valid_manifest()
        del payload["sources"][0]["sha256"]
        violations = mod.validate_manifest(payload)
        self.assertEqual([v.code for v in violations], ["MISSING_HASH"])
        self.assertEqual(violations[0].path, "$.sources[0].sha256")

    def test_invalid_hash_format_rejected(self) -> None:
        for bad_hash in (SRC_SHA.upper(), SRC_SHA[:-1], "z" * 64, 5):
            payload = valid_manifest()
            payload["sources"][0]["sha256"] = bad_hash
            violations = mod.validate_manifest(payload)
            self.assertIn("INVALID_VALUE", [v.code for v in violations], bad_hash)
            self.assertEqual(violations[0].path, "$.sources[0].sha256")

    def test_non_canonical_source_refs_rejected(self) -> None:
        bad_refs = [
            "Budget-note@r1",
            "a@b@c",
            "/etc/passwd",
            "budget-note",
            " budget-note@r1",
            "-note@r1",
            "note@",
            "@r1",
            "a" * 127 + "@r",
        ]
        for ref in bad_refs:
            payload = valid_manifest()
            payload["sources"][1]["source_ref"] = ref
            payload["sections"][1]["citations"] = [SRC_REF]
            violations = mod.validate_manifest(payload)
            codes = [v.code for v in violations]
            self.assertIn("NON_CANONICAL_REF", codes, ref)

    def test_128_char_ref_is_accepted(self) -> None:
        ref = "a" * 126 + "@r"
        self.assertEqual(len(ref), 128)
        payload = valid_manifest()
        payload["sources"][1]["source_ref"] = ref
        payload["sections"][1]["citations"] = [SRC_REF]
        self.assertEqual(mod.validate_manifest(payload), ())

    def test_external_scheme_in_source_ref_rejected(self) -> None:
        for ref in (
            "http://example.com/doc",
            "HTTP://example.com/doc",
            "file:///etc/passwd",
            "//host/share/doc",
            "ftp://host/file",
            "c:windows",
        ):
            payload = valid_manifest()
            payload["sources"][1]["source_ref"] = ref
            payload["sections"][1]["citations"] = [SRC_REF]
            violations = mod.validate_manifest(payload)
            self.assertIn("EXTERNAL_SOURCE", [v.code for v in violations], ref)

    def test_external_scheme_in_citation_rejected(self) -> None:
        payload = valid_manifest()
        payload["sections"][0]["citations"] = ["http://example.com/x"]
        violations = mod.validate_manifest(payload)
        self.assertEqual([v.code for v in violations], ["EXTERNAL_SOURCE"])
        self.assertEqual(violations[0].path, "$.sections[0].citations[0]")

    def test_bad_version_and_format_rejected(self) -> None:
        for value in ("jarvis.doc-manifest.v2", "", "other"):
            payload = valid_manifest()
            payload["manifest_version"] = value
            self.assertIn("INVALID_VALUE", self.codes(payload), value)
        for value in ("docx", "MD", "html"):
            payload = valid_manifest()
            payload["format"] = value
            self.assertIn("INVALID_VALUE", self.codes(payload), value)

    def test_bad_document_id_rejected(self) -> None:
        for value in ("", "Abc", "doc id", "-doc", "x" * (mod.MAX_DOCUMENT_ID + 1)):
            payload = valid_manifest()
            payload["document_id"] = value
            self.assertIn("INVALID_VALUE", self.codes(payload), value)

    def test_bad_title_rejected(self) -> None:
        for value in ("", "x" * (mod.MAX_TITLE + 1), "line1\nline2", "# hash title"):
            payload = valid_manifest()
            payload["title"] = value
            self.assertIn("INVALID_VALUE", self.codes(payload), repr(value))

    def test_empty_or_oversized_lists_rejected(self) -> None:
        payload = valid_manifest()
        payload["sections"] = []
        self.assertIn("INVALID_VALUE", self.codes(payload))
        payload = valid_manifest()
        payload["sources"] = []
        self.assertIn("INVALID_VALUE", self.codes(payload))
        payload = valid_manifest()
        payload["sections"] = [valid_manifest()["sections"][0]] * (mod.MAX_SECTIONS + 1)
        self.assertIn("INVALID_VALUE", self.codes(payload))
        payload = valid_manifest()
        payload["sources"] = [{"source_ref": f"s{index}@r1", "sha256": SRC_SHA}
                              for index in range(mod.MAX_SOURCES + 1)]
        payload["sections"][0]["citations"] = []
        payload["sections"][1]["citations"] = []
        codes = self.codes(payload)
        self.assertEqual(codes.count("INVALID_VALUE"), 1)
        payload = valid_manifest()
        payload["dependencies"] = [f"dep{index}" for index in range(mod.MAX_DEPENDENCIES + 1)]
        self.assertIn("INVALID_VALUE", self.codes(payload))

    def test_section_shape_violations(self) -> None:
        payload = valid_manifest()
        payload["sections"][0] = 42
        self.assertIn("WRONG_TYPE", self.codes(payload))
        payload = valid_manifest()
        del payload["sections"][0]["body"]
        self.assertIn("MISSING_FIELD", self.codes(payload))
        payload = valid_manifest()
        payload["sections"][0]["extra"] = "x"
        violations = mod.validate_manifest(payload)
        self.assertEqual(
            [(v.code, v.path) for v in violations],
            [("UNKNOWN_FIELD", "$.sections[0].extra")],
        )

    def test_citations_shape_violations(self) -> None:
        payload = valid_manifest()
        payload["sections"][0]["citations"] = "budget-note@r1"
        self.assertIn("WRONG_TYPE", self.codes(payload))
        payload = valid_manifest()
        payload["sections"][0]["citations"] = [SRC_REF, SRC_REF]
        self.assertIn("DUPLICATE_CITATION", self.codes(payload))
        payload = valid_manifest()
        payload["sections"][0]["citations"] = ["ghost@r9"]
        self.assertIn("UNKNOWN_CITATION", self.codes(payload))
        payload = valid_manifest()
        payload["sections"][0]["citations"] = [SRC_REF] * (mod.MAX_CITATIONS + 1)
        codes = self.codes(payload)
        self.assertEqual(codes, ["INVALID_VALUE"])

    def test_duplicate_source_declared_twice(self) -> None:
        payload = valid_manifest()
        payload["sources"].append({"source_ref": SRC_REF, "sha256": SRC_SHA})
        self.assertIn("DUPLICATE_SOURCE", self.codes(payload))

    def test_reserved_prefix_smuggling_rejected(self) -> None:
        smuggles = [
            "FORMULA: forged = 1",
            "CITATIONS: ghost@r9",
            "SECTION: forged",
            "TITLE: forged",
            "# forged heading",
        ]
        for smuggled in smuggles:
            payload = valid_manifest()
            payload["sections"][0]["heading"] = smuggled
            self.assertIn("INVALID_VALUE", self.codes(payload), smuggled)
            payload = valid_manifest()
            payload["sections"][0]["body"] = "fine line\n" + smuggled
            self.assertIn("INVALID_VALUE", self.codes(payload), smuggled)

    def test_carriage_return_in_body_rejected(self) -> None:
        payload = valid_manifest()
        payload["sections"][0]["body"] = "line one\rline two"
        self.assertIn("INVALID_VALUE", self.codes(payload))

    def test_formula_violations(self) -> None:
        payload = valid_manifest()
        payload["sections"][0]["formula"] = None
        self.assertIn("WRONG_TYPE", self.codes(payload))
        for bad in ("FORMULA: forged", "x" * (mod.MAX_FORMULA + 1), "a\nb"):
            payload = valid_manifest()
            payload["sections"][0]["formula"] = bad
            self.assertIn("INVALID_VALUE", self.codes(payload), repr(bad))

    def test_dependency_shape_violations(self) -> None:
        for bad in ("Bad Dep", "", "dep;rm", 5):
            payload = valid_manifest()
            payload["dependencies"] = [bad]
            self.assertIn("INVALID_VALUE", self.codes(payload), repr(bad))

    def test_empty_citation_list_is_allowed(self) -> None:
        payload = valid_manifest()
        payload["sections"][0]["citations"] = []
        payload["sections"][1]["citations"] = []
        self.assertEqual(mod.validate_manifest(payload), ())
        self.assertEqual(mod.cited_sources(payload), ())


# --- security boundary ------------------------------------------------------------


class SecurityBoundaryTests(unittest.TestCase):
    def test_secret_like_keys_detected(self) -> None:
        for key in ("password", "api_key", "secret", "access_token",
                    "private key", "authorization", "session_token"):
            violations = mod.check_secret_like_metadata({key: "x"})
            self.assertEqual([v.code for v in violations], ["SECRET_LIKE"], key)

    def test_secret_like_values_detected_in_any_depth(self) -> None:
        payload = {"a": [{"b": "Bearer abc.def"}]}
        violations = mod.check_secret_like_metadata(payload)
        self.assertEqual([v.code for v in violations], ["SECRET_LIKE"])
        self.assertEqual(violations[0].path, "$.a[0].b")

    def test_clean_payload_has_no_secret_violations(self) -> None:
        self.assertEqual(mod.check_secret_like_metadata(valid_manifest()), ())

    def test_policy_constructor_rejects_malformed_input(self) -> None:
        with self.assertRaises(mod.PolicyError):
            mod.DocPolicy(["not", "a", "mapping"])
        with self.assertRaises(mod.PolicyError):
            mod.DocPolicy({"BAD REF": SRC_SHA})
        with self.assertRaises(mod.PolicyError):
            mod.DocPolicy({SRC_REF: "nothex"})
        with self.assertRaises(mod.PolicyError):
            mod.DocPolicy({}, "deps-as-string")
        with self.assertRaises(mod.PolicyError):
            mod.DocPolicy({}, ["Bad Dep"])

    def test_policy_allows_iterables_of_canonical_deps(self) -> None:
        for deps in (["dep-a"], ("dep-a",), {"dep-a"}, frozenset({"dep-a"})):
            policy = mod.DocPolicy({}, deps)
            self.assertEqual(policy.allowed_dependencies, frozenset({"dep-a"}))

    def test_source_not_in_allowed_set_rejected(self) -> None:
        policy = mod.DocPolicy({SRC_REF: SRC_SHA})
        violations = mod.check_policy(valid_manifest(), policy)
        self.assertEqual([v.code for v in violations], ["SOURCE_NOT_ALLOWED"])

    def test_hash_mismatch_against_allowed_set_rejected(self) -> None:
        policy = valid_policy(allowed_sources={SRC_REF: _sha("other"),
                                               SRC2_REF: SRC2_SHA})
        violations = mod.check_policy(valid_manifest(), policy)
        self.assertEqual([v.code for v in violations], ["HASH_MISMATCH"])

    def test_unapproved_dependency_rejected(self) -> None:
        payload = valid_manifest()
        payload["dependencies"] = ["pdf-render-9000"]
        violations = mod.check_policy(payload, valid_policy())
        self.assertEqual([v.code for v in violations], ["UNAPPROVED_DEPENDENCY"])

    def test_approved_dependency_admitted(self) -> None:
        payload = valid_manifest()
        payload["dependencies"] = ["stdlib-report-lib"]
        policy = valid_policy(allowed_dependencies=["stdlib-report-lib"])
        self.assertEqual(mod.check_policy(payload, policy), ())


# --- renderer and render audit ------------------------------------------------------


class RenderAuditTests(unittest.TestCase):
    def test_markdown_render_is_qualified_and_exact(self) -> None:
        payload = valid_manifest()
        rendered = mod.render_document(payload)
        self.assertEqual(mod.audit_render_output(payload, rendered), ())
        lines = rendered.split("\n")
        self.assertEqual(lines[0], "FORMAT: md")
        self.assertIn("# Q4 budget note", lines)
        self.assertIn("## Math", lines)
        self.assertIn(f"FORMULA: {FORMULA_TEXT}", lines)
        self.assertIn("CITATIONS: budget-appendix@r2, budget-note@r1", lines)

    def test_txt_render_is_qualified(self) -> None:
        payload = valid_manifest()
        payload["format"] = "txt"
        rendered = mod.render_document(payload)
        self.assertEqual(mod.audit_render_output(payload, rendered), ())
        self.assertEqual(rendered.split("\n")[0], "FORMAT: txt")
        self.assertIn("TITLE: Q4 budget note", rendered)
        self.assertIn("SECTION: Summary", rendered)

    def test_empty_citations_render_as_dash(self) -> None:
        payload = valid_manifest()
        payload["sections"][0]["citations"] = []
        payload["sections"][1]["citations"] = []
        rendered = mod.render_document(payload)
        self.assertEqual(mod.audit_render_output(payload, rendered), ())
        self.assertIn("CITATIONS: -", rendered)

    def test_non_string_render_rejected(self) -> None:
        payload = valid_manifest()
        for rendered in (None, 42, b"bytes", ["lines"]):
            violations = mod.audit_render_output(payload, rendered)
            self.assertEqual([v.code for v in violations], ["RENDER_NON_QUALIFIED"])

    def test_format_drift_detected(self) -> None:
        payload = valid_manifest()
        drifted = mod.render_document(payload).replace("FORMAT: md", "FORMAT: txt")
        violations = mod.audit_render_output(payload, drifted)
        self.assertEqual([v.code for v in violations], ["FORMAT_MISMATCH"])

    def test_formula_drift_detected(self) -> None:
        payload = valid_manifest()
        drifted = mod.render_document(payload).replace(FORMULA_TEXT, "growth = 0")
        violations = mod.audit_render_output(payload, drifted)
        self.assertEqual([v.code for v in violations], ["FORMULA_MISMATCH"])

    def test_citation_drift_detected(self) -> None:
        payload = valid_manifest()
        drifted = mod.render_document(payload).replace(
            "CITATIONS: budget-appendix@r2, budget-note@r1",
            "CITATIONS: -",
        )
        violations = mod.audit_render_output(payload, drifted)
        self.assertEqual([v.code for v in violations], ["CITATION_MISMATCH"])

    def test_forged_extra_formula_line_detected(self) -> None:
        payload = valid_manifest()
        forged = mod.render_document(payload) + "FORMULA: forged = 1\n"
        violations = mod.audit_render_output(payload, forged)
        self.assertEqual([v.code for v in violations], ["FORMULA_MISMATCH"])


# --- pipeline: nominal acceptance ------------------------------------------------------


class PipelineNominalTests(ScratchCase):
    def test_construction_validation(self) -> None:
        with self.assertRaises(TypeError):
            mod.DocumentPipeline(None, self.out)
        with self.assertRaises(TypeError):
            mod.DocumentPipeline(valid_policy(), 5)
        with self.assertRaises(TypeError):
            mod.DocumentPipeline(valid_policy(), self.out, renderer=7)
        pipe = mod.DocumentPipeline(valid_policy(), str(self.out))
        self.assertEqual(pipe.output_dir, self.out)
        self.assertEqual(pipe.accepted_count, 0)

    def test_valid_manifest_produces_openable_artifact_and_matching_receipt(self) -> None:
        payload = valid_manifest()
        pipe = mod.DocumentPipeline(valid_policy(), self.out)
        result = pipe.process(valid_raw(payload))
        self.assertTrue(result.accepted)
        self.assertFalse(result.duplicate)
        self.assertEqual(result.render_status, mod.QUALIFIED)
        self.assertEqual(result.violations, ())
        self.assertEqual(result.artifact_name, f"{DOC_ID}.md")
        self.assertEqual(result.receipt_name, f"{DOC_ID}.receipt.json")

        artifact = self.out_path(f"{DOC_ID}.md")
        receipt_path = self.out_path(f"{DOC_ID}.receipt.json")
        with artifact.open("r", encoding="utf-8") as handle:
            content = handle.read()
        self.assertEqual(content, mod.render_document(payload))

        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        self.assertEqual(receipt["receipt_version"], mod.RECEIPT_VERSION)
        self.assertEqual(receipt["document_id"], DOC_ID)
        self.assertEqual(receipt["format"], "md")
        self.assertEqual(receipt["manifest_sha256"], mod.canonical_sha256(payload))
        self.assertEqual(receipt["manifest_sha256"], result.manifest_sha256)
        self.assertEqual(
            receipt["artifact_sha256"], _sha(artifact.read_bytes().decode("utf-8"))
        )
        self.assertEqual(receipt["artifact_sha256"], result.artifact_sha256)
        self.assertEqual(receipt["citations"], sorted({SRC_REF, SRC2_REF}))
        self.assertEqual(list(result.citations), sorted({SRC_REF, SRC2_REF}))
        self.assertEqual(receipt["render_status"], mod.QUALIFIED)
        self.assertEqual(receipt["execution_status"], mod.NOT_EXECUTED)
        self.assertFalse(receipt["execution_admitted"])
        self.assertEqual(sorted(os.listdir(self.out)),
                         [f"{DOC_ID}.md", f"{DOC_ID}.receipt.json"])
        self.assertEqual(pipe.accepted_count, 1)

    def test_result_execution_boundary_and_dict_shape(self) -> None:
        pipe = mod.DocumentPipeline(valid_policy(), self.out)
        result = pipe.process(valid_raw())
        self.assertEqual(result.execution_status, "NOT_EXECUTED")
        self.assertFalse(result.execution_admitted)
        dumped = result.as_dict()
        for key in ("manifest_schema", "accepted", "duplicate", "render_status",
                    "manifest_sha256", "artifact_name", "receipt_name",
                    "artifact_sha256", "citations", "execution_status",
                    "execution_admitted", "violations"):
            self.assertIn(key, dumped)
        self.assertEqual(dumped["manifest_schema"], mod.MANIFEST_VERSION)
        self.assertEqual(dumped["violations"], [])

    def test_bytes_manifest_and_string_output_dir_accepted(self) -> None:
        pipe = mod.DocumentPipeline(valid_policy(), str(self.out))
        result = pipe.process(valid_raw().encode("utf-8"))
        self.assertTrue(result.accepted)
        self.assertTrue(self.out_path(f"{DOC_ID}.md").exists())

    def test_approved_dependency_and_txt_format_accepted(self) -> None:
        payload = valid_manifest()
        payload["format"] = "txt"
        payload["dependencies"] = ["stdlib-report-lib"]
        policy = valid_policy(allowed_dependencies=["stdlib-report-lib"])
        result = mod.DocumentPipeline(policy, self.out).process(valid_raw(payload))
        self.assertTrue(result.accepted)
        self.assertEqual(result.artifact_name, f"{DOC_ID}.txt")


# --- pipeline: idempotency and write-once ----------------------------------------------


class PipelineIdempotencyTests(ScratchCase):
    def test_same_pipeline_replay_creates_no_second_artifact(self) -> None:
        raw = valid_raw()
        pipe = mod.DocumentPipeline(valid_policy(), self.out)
        first = pipe.process(raw)
        after_first = self.snapshot()
        second = pipe.process(raw)
        self.assertTrue(second.accepted)
        self.assertTrue(second.duplicate)
        self.assertEqual(second.manifest_sha256, first.manifest_sha256)
        self.assertEqual(second.artifact_sha256, first.artifact_sha256)
        self.assertEqual(self.snapshot(), after_first)

    def test_key_order_does_not_change_identity(self) -> None:
        payload = valid_manifest()
        unsorted_text = json.dumps(payload)
        sorted_text = json.dumps(payload, sort_keys=True)
        self.assertNotEqual(unsorted_text, sorted_text)
        pipe = mod.DocumentPipeline(valid_policy(), self.out)
        first = pipe.process(unsorted_text)
        second = pipe.process(sorted_text)
        self.assertTrue(first.accepted)
        self.assertTrue(second.accepted)
        self.assertTrue(second.duplicate)
        self.assertEqual(len(os.listdir(self.out)), 2)

    def test_fresh_pipeline_replay_is_idempotent(self) -> None:
        raw = valid_raw()
        first = mod.DocumentPipeline(valid_policy(), self.out).process(raw)
        snapshot = self.snapshot()
        second = mod.DocumentPipeline(valid_policy(), self.out).process(raw)
        self.assertTrue(second.accepted)
        self.assertTrue(second.duplicate)
        self.assertEqual(second.manifest_sha256, first.manifest_sha256)
        self.assertEqual(second.artifact_sha256, first.artifact_sha256)
        self.assertEqual(self.snapshot(), snapshot)

    def test_fresh_pipeline_then_replay_records_nonduplicate_entry(self) -> None:
        raw = valid_raw()
        mod.DocumentPipeline(valid_policy(), self.out).process(raw)
        pipe = mod.DocumentPipeline(valid_policy(), self.out)
        replay = pipe.process(raw)
        self.assertTrue(replay.duplicate)
        again = pipe.process(raw)
        self.assertTrue(again.accepted)
        self.assertTrue(again.duplicate)
        self.assertEqual(len(os.listdir(self.out)), 2)

    def test_different_manifest_same_document_id_never_overwrites(self) -> None:
        first_raw = valid_raw()
        pipe = mod.DocumentPipeline(valid_policy(), self.out)
        pipe.process(first_raw)
        snapshot = self.snapshot()
        changed = valid_manifest()
        changed["title"] = "Q4 budget note revised"
        result = pipe.process(valid_raw(changed))
        self.assertFalse(result.accepted)
        self.assertIn("ARTIFACT_CONFLICT", result.error_codes)
        self.assertEqual(self.snapshot(), snapshot)


# --- pipeline: negative acceptance, zero writes ------------------------------------------


class PipelineNegativeTests(ScratchCase):
    def assert_rejected_untouched(self, raw, expected_code, *, policy=None,
                                  renderer=None, prepare=True):
        if prepare:
            setup = mod.DocumentPipeline(valid_policy(), self.out)
            self.assertTrue(setup.process(valid_raw()).accepted)
        snapshot = self.snapshot()
        pipe = mod.DocumentPipeline(policy or valid_policy(), self.out,
                                    renderer=renderer)
        result = pipe.process(raw)
        self.assertFalse(result.accepted)
        self.assertIn(expected_code, result.error_codes)
        self.assertEqual(result.duplicate, False)
        if prepare:
            self.assertEqual(self.snapshot(), snapshot)
        else:
            self.assertFalse(self.out.exists())
        return result

    def test_truncated_manifest_never_overwrites(self) -> None:
        raw = valid_raw()
        self.assert_rejected_untouched(raw[: len(raw) // 2], "MALFORMED_JSON")

    def test_malformed_variants_never_overwrite(self) -> None:
        variants = [
            ('{"a": 1, "a": 2}', "MALFORMED_JSON"),
            ("not json at all", "MALFORMED_JSON"),
            ("[1, 2, 3]", "MALFORMED_PAYLOAD"),
        ]
        for raw, code in variants:
            with self.subTest(raw=raw):
                self.assert_rejected_untouched(raw, code)

    def test_schema_rejections_never_write(self) -> None:
        missing_hash = valid_manifest()
        del missing_hash["sources"][0]["sha256"]
        result = self.assert_rejected_untouched(
            valid_raw(missing_hash), "MISSING_HASH", prepare=False
        )
        self.assertIsNone(result.render_status)

        smuggled = valid_manifest()
        smuggled["sections"][0]["body"] = "ok\nFORMULA: forged = 1"
        self.assert_rejected_untouched(valid_raw(smuggled), "INVALID_VALUE",
                                       prepare=False)

    def test_external_source_rejected_before_generation(self) -> None:
        payload = valid_manifest()
        payload["sources"][1]["source_ref"] = "https://example.com/appendix"
        payload["sections"][1]["citations"] = [SRC_REF]
        self.assert_rejected_untouched(valid_raw(payload), "EXTERNAL_SOURCE",
                                       prepare=False)

    def test_secret_like_metadata_rejected_before_generation(self) -> None:
        payload = valid_manifest()
        payload["title"] = "Le secret du projet"
        self.assert_rejected_untouched(valid_raw(payload), "SECRET_LIKE",
                                       prepare=False)
        payload = valid_manifest()
        payload["sections"][1]["body"] = "Bearer aaa.bbb.ccc"
        self.assert_rejected_untouched(valid_raw(payload), "SECRET_LIKE",
                                       prepare=False)

    def test_unapproved_dependency_rejected_before_generation(self) -> None:
        payload = valid_manifest()
        payload["dependencies"] = ["pdf-render-9000"]
        self.assert_rejected_untouched(valid_raw(payload), "UNAPPROVED_DEPENDENCY",
                                       prepare=False)

    def test_source_outside_policy_rejected_before_generation(self) -> None:
        self.assert_rejected_untouched(valid_raw(), "SOURCE_NOT_ALLOWED",
                                       policy=mod.DocPolicy({SRC_REF: SRC_SHA}),
                                       prepare=False)

    def test_renderer_never_called_for_rejected_manifests(self) -> None:
        calls = []

        def spy_renderer(payload):
            calls.append(payload)
            return mod.render_document(payload)

        bad_payloads = []
        missing_hash = valid_manifest()
        del missing_hash["sources"][0]["sha256"]
        bad_payloads.append(valid_raw(missing_hash))
        unknown_field = valid_manifest()
        unknown_field["extra"] = 1
        bad_payloads.append(valid_raw(unknown_field))
        bad_payloads.append(valid_raw()[:20])
        pipe = mod.DocumentPipeline(valid_policy(), self.out, renderer=spy_renderer)
        for raw in bad_payloads:
            result = pipe.process(raw)
            self.assertFalse(result.accepted)
        self.assertEqual(calls, [])
        self.assertFalse(self.out.exists())

    def test_render_drift_is_non_qualified_with_no_write(self) -> None:
        def bad_format(payload):
            return mod.render_document(payload).replace("FORMAT: md", "FORMAT: txt")

        result = self.assert_rejected_untouched(valid_raw(), "FORMAT_MISMATCH",
                                                renderer=bad_format, prepare=False)
        self.assertEqual(result.render_status, mod.NON_QUALIFIED)
        self.assertIsNotNone(result.manifest_sha256)

    def test_render_drift_keeps_existing_authorized_source(self) -> None:
        setup = mod.DocumentPipeline(valid_policy(), self.out)
        self.assertTrue(setup.process(valid_raw()).accepted)
        snapshot = self.snapshot()

        def bad_formula(payload):
            return mod.render_document(payload).replace(FORMULA_TEXT, "growth = 0")

        changed = valid_manifest()
        changed["title"] = "Q4 budget note revised"
        pipe = mod.DocumentPipeline(valid_policy(), self.out, renderer=bad_formula)
        result = pipe.process(valid_raw(changed))
        self.assertFalse(result.accepted)
        self.assertEqual(result.render_status, mod.NON_QUALIFIED)
        self.assertIn("FORMULA_MISMATCH", result.error_codes)
        self.assertEqual(self.snapshot(), snapshot)

    def test_non_string_render_is_non_qualified(self) -> None:
        pipe = mod.DocumentPipeline(valid_policy(), self.out, renderer=lambda p: 42)
        result = pipe.process(valid_raw())
        self.assertFalse(result.accepted)
        self.assertEqual(result.render_status, mod.NON_QUALIFIED)
        self.assertIn("RENDER_NON_QUALIFIED", result.error_codes)
        self.assertFalse(self.out.exists())


# --- pipeline: existing-state integrity ----------------------------------------------------


class PipelineStateTests(ScratchCase):
    def write_valid_artifact(self) -> dict:
        pipe = mod.DocumentPipeline(valid_policy(), self.out)
        self.assertTrue(pipe.process(valid_raw()).accepted)
        return self.snapshot()

    def test_artifact_without_receipt_refused_and_kept(self) -> None:
        self.out.mkdir(parents=True)
        stale = self.out_path(f"{DOC_ID}.md")
        stale.write_text("pre-existing untracked file\n", encoding="utf-8")
        pipe = mod.DocumentPipeline(valid_policy(), self.out)
        result = pipe.process(valid_raw())
        self.assertFalse(result.accepted)
        self.assertIn("ARTIFACT_STATE_INVALID", result.error_codes)
        self.assertEqual(
            stale.read_text(encoding="utf-8"), "pre-existing untracked file\n"
        )
        self.assertEqual(sorted(os.listdir(self.out)), [f"{DOC_ID}.md"])

    def test_receipt_without_artifact_refused(self) -> None:
        self.write_valid_artifact()
        self.out_path(f"{DOC_ID}.md").unlink()
        snapshot = self.snapshot()
        pipe = mod.DocumentPipeline(valid_policy(), self.out)
        result = pipe.process(valid_raw())
        self.assertFalse(result.accepted)
        self.assertIn("ARTIFACT_STATE_INVALID", result.error_codes)
        self.assertFalse(self.out_path(f"{DOC_ID}.md").exists())
        self.assertEqual(self.snapshot(), snapshot)

    def test_malformed_receipt_on_disk_refused(self) -> None:
        self.write_valid_artifact()
        for bad_content in ("{not json", "[1,2]",
                            '{"a": 1, "a": 2}',
                            '{"manifest_sha256": NaN}',
                            '{"receipt_version": "other", "manifest_sha256": "x",'
                            ' "artifact_sha256": "y", "citations": []}'):
            with self.subTest(content=bad_content):
                receipt = self.out_path(f"{DOC_ID}.receipt.json")
                receipt.write_text(bad_content, encoding="utf-8")
                snapshot = self.snapshot()
                pipe = mod.DocumentPipeline(valid_policy(), self.out)
                result = pipe.process(valid_raw())
                self.assertFalse(result.accepted)
                self.assertEqual(result.error_codes, ("RECEIPT_INVALID",))
                self.assertEqual(self.snapshot(), snapshot)

    def test_tampered_artifact_flagged_and_kept(self) -> None:
        self.write_valid_artifact()
        artifact = self.out_path(f"{DOC_ID}.md")
        tampered = artifact.read_bytes() + b"tampered\n"
        artifact.write_bytes(tampered)
        pipe = mod.DocumentPipeline(valid_policy(), self.out)
        result = pipe.process(valid_raw())
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("RECEIPT_MISMATCH",))
        self.assertEqual(artifact.read_bytes(), tampered)

    def test_ledger_replay_short_circuits_before_disk_state(self) -> None:
        raw = valid_raw()
        pipe = mod.DocumentPipeline(valid_policy(), self.out)
        self.assertTrue(pipe.process(raw).accepted)
        self.out_path(f"{DOC_ID}.md").unlink()
        result = pipe.process(raw)
        self.assertTrue(result.accepted)
        self.assertTrue(result.duplicate)


# --- module surface ------------------------------------------------------------


class ModuleSurfaceTests(unittest.TestCase):
    def test_public_names_exported(self) -> None:
        for name in mod.__all__:
            self.assertTrue(hasattr(mod, name), name)

    def test_constants(self) -> None:
        self.assertEqual(mod.FORMATS, ("md", "txt"))
        self.assertEqual(mod.MANIFEST_VERSION, "jarvis.doc-manifest.v1")
        self.assertEqual(mod.RECEIPT_VERSION, "jarvis.doc-receipt.v1")

    def test_canonical_hash_is_order_independent(self) -> None:
        first = {"b": 1, "a": [1, {"d": 2, "c": 3}]}
        second = {"a": [1, {"c": 3, "d": 2}], "b": 1}
        self.assertEqual(mod.canonical_sha256(first), mod.canonical_sha256(second))
        self.assertEqual(mod.canonical_sha256(first),
                         mod.canonical_sha256(json.loads(json.dumps(first))))

    def test_name_helpers(self) -> None:
        payload = valid_manifest()
        payload["format"] = "txt"
        self.assertEqual(mod.artifact_name_for(payload), f"{DOC_ID}.txt")
        self.assertEqual(mod.receipt_name_for(payload), f"{DOC_ID}.receipt.json")

    def test_violation_dict_shape(self) -> None:
        violation = mod.DocViolation("X", "$.p", "msg")
        self.assertEqual(violation.as_dict(),
                         {"code": "X", "path": "$.p", "message": "msg"})

    def test_rejection_result_dict_reports_violations(self) -> None:
        pipe = mod.DocumentPipeline(valid_policy(), "/tmp/never-used-f11")
        result = pipe.process("[1, 2]")
        dumped = result.as_dict()
        self.assertFalse(dumped["accepted"])
        self.assertEqual(dumped["violations"][0]["code"], "MALFORMED_PAYLOAD")


if __name__ == "__main__":
    unittest.main()
