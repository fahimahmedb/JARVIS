"""B88 candidate tests - UI-independent media/document result read model.

Nominal and negative cases for candidate_next/m05/result_media_disclosure.py.
Deterministic, local, standard library only: no network, no runtime, no
production route and no provider call. Run from the repository root with:

    python3 -m unittest discover -s candidate_next/m05 -p test_result_media_disclosure.py
"""
from __future__ import annotations

import ast
import copy
import dataclasses
import hashlib
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import result_media_disclosure as rmd  # noqa: E402


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


DOC_BYTES = b"# report\nalpha\nbeta\ngamma\ndelta\n"       # 5 lines
DOC_SHA = sha256(DOC_BYTES)
MEDIA_BYTES = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 24
MEDIA_SHA = sha256(MEDIA_BYTES)
IMAGE_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 8
IMAGE_SHA = sha256(IMAGE_BYTES)
AUDIO_BYTES = b"RIFF" + b"\x00" * 12
AUDIO_SHA = sha256(AUDIO_BYTES)

SCENARIOS = {
    "document": dict(data=DOC_BYTES, digest=DOC_SHA, fmt="text/markdown", uri="content/report-1.md",
                     extent=5, preview="text_excerpt", kind="document", coverage=lambda: rmd.Coverage("region", 2, 4)),
    "media": dict(data=MEDIA_BYTES, digest=MEDIA_SHA, fmt="video/mp4", uri="content/clip-1.mp4",
                  extent=1200, preview="image_still", kind="media",
                  coverage=lambda: rmd.Coverage("time_span", 250, 900)),
    "image": dict(data=IMAGE_BYTES, digest=IMAGE_SHA, fmt="image/png", uri="content/frame-1.png",
                  extent=16, preview="image_still", kind="media", coverage=lambda: rmd.Coverage("region", 1, 16)),
    "audio": dict(data=AUDIO_BYTES, digest=AUDIO_SHA, fmt="audio/wav", uri="content/track-1.wav",
                  extent=3000, preview="none", kind="media", coverage=lambda: rmd.Coverage("missing")),
}

BAD_CONTENT_URIS = (
    "", "content", "content/", "content//a", "/content/a", "http://host/a", "https://content/a",
    "file://content/a", "data:text/plain,x", "//host/a", "fixture/a.txt", "content/../a",
    "content/a/../../b", "content/./a", "content/a?b=1", "content/a#frag", "content/a\\b",
    "CONTENT/a", "content/a ", "content/%2e%2e/a", "content/a/b/",
)

BAD_PROVENANCE_LINKS = (
    "", "provenance", "provenance/", "provenance//a", "/provenance/a", "provenance/../a",
    "content/a", "https://host/provenance/rcpt-1", "provenance/rcpt-1?b=1", "provenance/a/../b",
)


def build(name="document", *, coverage=None, receipt_id="rcpt-1", confirmed=True, preview=None,
          revoked=False, valid_until_epoch=None, result_id="res-1", request_id="req-1", recipient="user-a",
          now=100, content_uri=None, link=None, source_sha256=None):
    spec = SCENARIOS[name]
    digest = spec["digest"] if source_sha256 is None else source_sha256
    receipt = rmd.Receipt(
        receipt_id=receipt_id,
        source_sha256=digest,
        format=spec["fmt"],
        size_bytes=len(spec["data"]),
    )
    content = rmd.Content(
        content_uri=spec["uri"] if content_uri is None else content_uri,
        format=spec["fmt"],
        size_bytes=len(spec["data"]),
        source_sha256=digest,
        extent_units=spec["extent"],
    )
    result = rmd.EngineResult(
        result_id=result_id,
        receipt=receipt,
        receipt_sha256=rmd.receipt_digest(receipt),
        confirmed=confirmed,
        content=content,
        coverage=spec["coverage"]() if coverage is None else coverage,
        provenance=rmd.Provenance("provenance/rcpt-1" if link is None else link),
    )
    permit = rmd.Permit(
        recipient=recipient,
        request_id=request_id,
        preview_type=spec["preview"] if preview is None else preview,
        revoked=revoked,
        valid_until_epoch=valid_until_epoch,
    )
    return permit, result, now


def disclose(**kwargs):
    permit, result, now = build(**kwargs)
    return rmd.disclose(permit, result, now=now)


def refused(reason, **kwargs):
    permit, result, now = build(**kwargs)
    try:
        rmd.disclose(permit, result, now=now)
    except rmd.Refusal as exc:
        return exc
    raise AssertionError(f"expected Refusal({reason}) but the disclosure succeeded")


class NominalTests(unittest.TestCase):
    maxDiff = None

    def test_nominal_document_region_disclosure(self):
        model = disclose()
        self.assertEqual(model, {
            "schema": "B88-M05-RESULT-MEDIA-DISCLOSURE/1",
            "result_id": "res-1",
            "request_id": "req-1",
            "recipient": "user-a",
            "content_kind": "document",
            "content_uri": "content/report-1.md",
            "preview_type": "text_excerpt",
            "coverage": {"kind": "region", "start": 2, "end": 4, "partial": True},
            "source_receipt": {"receipt_id": "rcpt-1",
                               "receipt_sha256": rmd.receipt_digest(
                                   rmd.Receipt("rcpt-1", DOC_SHA, "text/markdown", len(DOC_BYTES))),
                               "source_sha256": DOC_SHA},
            "provenance_link": "provenance/rcpt-1",
            "format": "text/markdown",
            "size_bytes": len(DOC_BYTES),
            "readback": {"readback_schema": "B88-M05-RESULT-MEDIA-READBACK/1",
                         "readback_id": GOLDEN_DOCUMENT_READBACK_ID},
        })

    def test_nominal_media_time_span_disclosure(self):
        model = disclose(name="media")
        self.assertEqual(model["content_kind"], "media")
        self.assertEqual(model["coverage"], {"kind": "time_span", "start": 250, "end": 900, "partial": True})
        self.assertEqual(model["preview_type"], "image_still")
        self.assertEqual(model["format"], "video/mp4")
        self.assertEqual(model["size_bytes"], len(MEDIA_BYTES))
        self.assertEqual(model["source_receipt"]["source_sha256"], MEDIA_SHA)
        self.assertTrue(rmd.verify_readback(model))

    def test_missing_coverage_is_explicit_and_never_complete(self):
        model = disclose(name="audio", preview="none")
        self.assertEqual(model["coverage"], {"kind": "missing", "start": 0, "end": 0, "partial": True})
        self.assertIs(model["coverage"]["partial"], True)
        self.assertNotIn("complete", model)
        self.assertNotIn("complete", model["coverage"])

    def test_declared_full_extent_is_not_partial(self):
        document = disclose(coverage=rmd.Coverage("region", 1, 5))
        self.assertIs(document["coverage"]["partial"], False)
        media = disclose(name="media", coverage=rmd.Coverage("time_span", 0, 1200))
        self.assertIs(media["coverage"]["partial"], False)

    def test_source_sha256_binds_exact_fixture_bytes(self):
        model = disclose()
        self.assertEqual(model["source_receipt"]["source_sha256"], sha256(DOC_BYTES))
        self.assertEqual(model["source_receipt"]["source_sha256"], DOC_SHA)
        self.assertEqual(len(model["source_receipt"]["source_sha256"]), 64)
        self.assertNotEqual(sha256(DOC_BYTES), sha256(DOC_BYTES + b"x"))

    def test_stable_readback_identical_across_calls_and_workspaces(self):
        first = disclose()
        second = disclose()
        third = rmd.disclose(*build()[:2], now=100)
        self.assertIsNot(first, second)
        self.assertIsNot(first["readback"], second["readback"])
        self.assertEqual(first["readback"], second["readback"])
        self.assertEqual(first["readback"], third["readback"])
        self.assertEqual(rmd.readback_bytes(first), rmd.readback_bytes(second))
        self.assertEqual(rmd.readback_bytes(first), rmd.readback_bytes(third))
        self.assertTrue(rmd.verify_readback(first))
        self.assertEqual(rmd.readback_id(first), first["readback"]["readback_id"])

    def test_stable_readback_golden_vector(self):
        model = disclose()
        self.assertEqual(model["readback"]["readback_id"], GOLDEN_DOCUMENT_READBACK_ID)
        self.assertEqual(rmd.readback_bytes(model), GOLDEN_DOCUMENT_BYTES)
        self.assertEqual(sha256(rmd.readback_bytes(model)), GOLDEN_DOCUMENT_BYTES_SHA256)

    def test_readback_detects_any_tamper(self):
        def size(m):
            m["size_bytes"] = 1

        def coverage_end(m):
            m["coverage"]["end"] = 5

        def source_digest(m):
            m["source_receipt"]["source_sha256"] = "0" * 64

        def readback_id(m):
            m["readback"]["readback_id"] = "f" * 64

        def readback_schema(m):
            m["readback"]["readback_schema"] = "other/1"

        def extra_key(m):
            m["open_url"] = "content/report-1.md"

        def dropped_key(m):
            del m["provenance_link"]

        cases = (size, coverage_end, source_digest, readback_id, readback_schema, extra_key, dropped_key)
        for mutate in cases:
            with self.subTest(mutate.__name__):
                model = copy.deepcopy(disclose())
                self.assertTrue(rmd.verify_readback(model))
                mutate(model)
                with self.assertRaises(rmd.Refusal) as caught:
                    rmd.verify_readback(model)
                self.assertEqual(caught.exception.reason, rmd.MISMATCH)

    def test_model_shape_matches_acceptance(self):
        model = disclose()
        self.assertEqual(set(model), {
            "schema", "result_id", "request_id", "recipient", "content_kind", "content_uri",
            "preview_type", "coverage", "source_receipt", "provenance_link", "format",
            "size_bytes", "readback",
        })
        self.assertEqual(set(model["coverage"]), {"kind", "start", "end", "partial"})
        self.assertEqual(set(model["source_receipt"]), {"receipt_id", "receipt_sha256", "source_sha256"})
        self.assertEqual(set(model["readback"]), {"readback_schema", "readback_id"})
        self.assertEqual(sorted(rmd.ADMITTED_COVERAGE), ["missing", "region", "time_span"])
        self.assertEqual(model["preview_type"], "text_excerpt")
        self.assertEqual(model["source_receipt"]["receipt_id"], "rcpt-1")
        self.assertEqual(model["provenance_link"], "provenance/rcpt-1")
        self.assertEqual((model["format"], model["size_bytes"]), ("text/markdown", len(DOC_BYTES)))

    def test_disclose_is_pure_and_repeatable(self):
        permit, result, now = build()
        before = (permit, result, now)
        first = rmd.disclose(permit, result, now=now)
        second = rmd.disclose(permit, result, now=now)
        self.assertEqual((permit, result, now), before)
        self.assertEqual(first, second)
        first["coverage"]["partial"] = "tampered"
        self.assertEqual(second["coverage"]["partial"], True)
        self.assertEqual(rmd.disclose(permit, result, now=now), second)


class RefusalTests(unittest.TestCase):
    def test_refused_revoked_permit(self):
        exc = refused(rmd.REVOKED, revoked=True)
        self.assertEqual(exc.reason, rmd.REVOKED)
        self.assertEqual(str(exc), rmd.REVOKED)

    def test_refused_expired_permit_at_exact_boundary(self):
        model = disclose(valid_until_epoch=100, now=99)
        self.assertTrue(rmd.verify_readback(model))
        self.assertEqual(refused(rmd.REVOKED, valid_until_epoch=100, now=100).reason, rmd.REVOKED)
        self.assertEqual(refused(rmd.REVOKED, valid_until_epoch=100, now=101).reason, rmd.REVOKED)

    def test_refused_unconfirmed_engine_result(self):
        self.assertEqual(refused(rmd.UNCONFIRMED, confirmed=False).reason, rmd.UNCONFIRMED)
        permit, result, now = build()
        self.assertTrue(rmd.verify_readback(rmd.disclose(permit, result, now=now)))
        with self.assertRaises(rmd.Refusal) as caught:
            dataclasses.replace(result, confirmed=1)
        self.assertEqual(caught.exception.reason, rmd.INPUT_INVALID)

    def test_refused_receipt_binding_mismatch(self):
        permit, result, now = build()
        unbound = dataclasses.replace(result, receipt_sha256="a" * 64)
        with self.assertRaises(rmd.Refusal) as caught:
            rmd.disclose(permit, unbound, now=now)
        self.assertEqual(caught.exception.reason, rmd.MISMATCH)
        # A changed receipt record without a re-computed binding is also refused.
        changed = dataclasses.replace(result, receipt=dataclasses.replace(result.receipt, size_bytes=999))
        with self.assertRaises(rmd.Refusal) as caught:
            rmd.disclose(permit, changed, now=now)
        self.assertEqual(caught.exception.reason, rmd.MISMATCH)

    def test_refused_receipt_content_mismatch(self):
        cases = {
            "format": dict(format="text/plain"),
            "size_bytes": dict(size_bytes=len(DOC_BYTES) + 1),
            "source_sha256": dict(source_sha256="b" * 64),
        }
        for label, overrides in cases.items():
            with self.subTest(label):
                permit, result, now = build()
                content = dataclasses.replace(result.content, **overrides)
                with self.assertRaises(rmd.Refusal) as caught:
                    rmd.disclose(permit, dataclasses.replace(result, content=content), now=now)
                self.assertEqual(caught.exception.reason, rmd.MISMATCH)

    def test_refused_coverage_extent_mismatch(self):
        cases = {
            "before_first_unit": ("document", rmd.Coverage("region", 0, 4)),
            "past_extent": ("document", rmd.Coverage("region", 2, 6)),
            "inverted": ("document", rmd.Coverage("region", 4, 2)),
            "zero_width_span": ("media", rmd.Coverage("time_span", 250, 250)),
            "inverted_span": ("media", rmd.Coverage("time_span", 900, 250)),
            "span_past_duration": ("media", rmd.Coverage("time_span", 0, 1201)),
        }
        for label, (name, coverage) in cases.items():
            with self.subTest(label):
                self.assertEqual(refused(rmd.MISMATCH, name=name, coverage=coverage).reason,
                                 rmd.MISMATCH)
        # A single-unit region is a legitimate one line/page region.
        single = disclose(coverage=rmd.Coverage("region", 2, 2))
        self.assertEqual(single["coverage"], {"kind": "region", "start": 2, "end": 2, "partial": True})

    def test_refused_coverage_kind_mismatch(self):
        self.assertEqual(refused(rmd.MISMATCH, coverage=rmd.Coverage("time_span", 1, 4)).reason, rmd.MISMATCH)
        self.assertEqual(refused(rmd.MISMATCH, name="media", coverage=rmd.Coverage("region", 1, 4)).reason,
                         rmd.MISMATCH)
        self.assertEqual(refused(rmd.MISMATCH, name="audio", preview="none",
                                 coverage=rmd.Coverage("missing", 0, 4)).reason, rmd.MISMATCH)
        self.assertEqual(refused(rmd.MISMATCH, name="audio", preview="none",
                                 coverage=rmd.Coverage("missing", 3, 0)).reason, rmd.MISMATCH)

    def test_refused_preview_type_mismatch(self):
        self.assertEqual(refused(rmd.MISMATCH, preview="image_still").reason, rmd.MISMATCH)
        self.assertEqual(refused(rmd.MISMATCH, name="image", preview="text_excerpt").reason, rmd.MISMATCH)
        self.assertEqual(refused(rmd.MISMATCH, name="audio", preview="image_still").reason, rmd.MISMATCH)

    def test_refused_unadmitted_enum_values(self):
        self.assertEqual(refused(rmd.INPUT_INVALID, preview="poster_frame").reason, rmd.INPUT_INVALID)
        self.assertEqual(refused(rmd.INPUT_INVALID, coverage=rmd.Coverage("whole")).reason, rmd.INPUT_INVALID)
        permit, result, now = build()
        unlisted = dataclasses.replace(result, receipt=dataclasses.replace(
            result.receipt, format="application/x-msdownload"))
        with self.assertRaises(rmd.Refusal) as caught:
            rmd.disclose(permit, unlisted, now=now)
        self.assertEqual(caught.exception.reason, rmd.INPUT_INVALID)
        unlisted_content = dataclasses.replace(result, content=dataclasses.replace(
            result.content, format="application/x-msdownload"))
        with self.assertRaises(rmd.Refusal) as caught:
            rmd.disclose(permit, unlisted_content, now=now)
        self.assertEqual(caught.exception.reason, rmd.INPUT_INVALID)

    def test_refused_content_uri_out_of_scope(self):
        for uri in BAD_CONTENT_URIS:
            with self.subTest(uri):
                self.assertEqual(refused(rmd.URI_OUT_OF_SCOPE, content_uri=uri).reason, rmd.URI_OUT_OF_SCOPE)
        self.assertEqual(len(BAD_CONTENT_URIS), 21)
        # An in-scope sibling reference is admissible: the refusal is about scope.
        self.assertTrue(rmd.verify_readback(disclose(content_uri="content/report-2.md")))

    def test_refused_provenance_link_out_of_scope(self):
        for link in BAD_PROVENANCE_LINKS:
            with self.subTest(link):
                self.assertEqual(refused(rmd.URI_OUT_OF_SCOPE, link=link).reason, rmd.URI_OUT_OF_SCOPE)
        self.assertEqual(len(BAD_PROVENANCE_LINKS), 10)

    def test_refused_provenance_link_other_receipt(self):
        self.assertEqual(refused(rmd.MISMATCH, link="provenance/rcpt-2").reason, rmd.MISMATCH)
        self.assertEqual(refused(rmd.MISMATCH, link="provenance/rcpt-2/line-3").reason, rmd.MISMATCH)
        self.assertTrue(rmd.verify_readback(disclose(link="provenance/rcpt-1/line-3")))

    def test_refused_malformed_values(self):
        self.assertEqual(refused(rmd.INPUT_INVALID, receipt_id="").reason, rmd.INPUT_INVALID)
        self.assertEqual(refused(rmd.INPUT_INVALID, receipt_id="rcpt 1").reason, rmd.INPUT_INVALID)
        self.assertEqual(refused(rmd.INPUT_INVALID, result_id="../res").reason, rmd.INPUT_INVALID)
        self.assertEqual(refused(rmd.INPUT_INVALID, recipient="").reason, rmd.INPUT_INVALID)
        self.assertEqual(refused(rmd.INPUT_INVALID, request_id="req 1").reason, rmd.INPUT_INVALID)
        self.assertEqual(refused(rmd.INPUT_INVALID, source_sha256="A" * 64).reason, rmd.INPUT_INVALID)
        self.assertEqual(refused(rmd.INPUT_INVALID, source_sha256="not-a-digest").reason, rmd.INPUT_INVALID)
        self.assertEqual(refused(rmd.INPUT_INVALID, now=-1).reason, rmd.INPUT_INVALID)
        self.assertEqual(refused(rmd.INPUT_INVALID, now="100").reason, rmd.INPUT_INVALID)
        broken = (
            lambda: rmd.Receipt("rcpt-1", DOC_SHA, "text/markdown", True),
            lambda: rmd.Receipt("rcpt-1", DOC_SHA, "text/markdown", -1),
            lambda: rmd.Content("content/a.md", "text/markdown", 1, DOC_SHA, 0),
            lambda: rmd.Content("content/a.md", "text/markdown", 1, DOC_SHA, rmd.UNIT_BOUND + 1),
            lambda: rmd.Coverage("region", 1, rmd.UNIT_BOUND + 1),
            lambda: rmd.Coverage("region", -1, 4),
            lambda: rmd.Permit("user-a", "req-1", "none", revoked="yes"),
            lambda: rmd.Permit("user-a", "req-1", "none", valid_until_epoch=-1),
            lambda: rmd.EngineResult("res-1", None, "0" * 64, True, None, None, None),
        )
        for build_broken in broken:
            with self.subTest(build_broken.__name__):
                with self.assertRaises(rmd.Refusal) as caught:
                    build_broken()
                self.assertEqual(caught.exception.reason, rmd.INPUT_INVALID)
        permit, result, now = build()
        with self.assertRaises(rmd.Refusal) as caught:
            rmd.disclose({"recipient": "user-a"}, result, now=now)
        self.assertEqual(caught.exception.reason, rmd.INPUT_INVALID)

    def test_refusal_precedence_first_reason_wins(self):
        self.assertEqual(rmd.REFUSAL_PRECEDENCE, (rmd.INPUT_INVALID, rmd.REVOKED, rmd.UNCONFIRMED,
                                                  rmd.URI_OUT_OF_SCOPE, rmd.MISMATCH))
        self.assertEqual(refused(rmd.INPUT_INVALID, revoked=True, confirmed=False,
                                 receipt_id="").reason, rmd.INPUT_INVALID)
        self.assertEqual(refused(rmd.REVOKED, revoked=True, confirmed=False).reason, rmd.REVOKED)
        self.assertEqual(refused(rmd.UNCONFIRMED, confirmed=False,
                                 content_uri="http://host/a").reason, rmd.UNCONFIRMED)
        self.assertEqual(refused(rmd.URI_OUT_OF_SCOPE, content_uri="http://host/a",
                                 coverage=rmd.Coverage("region", 9, 9)).reason, rmd.URI_OUT_OF_SCOPE)
        self.assertEqual(refused(rmd.MISMATCH, coverage=rmd.Coverage("region", 9, 9)).reason, rmd.MISMATCH)


class NonGoalTests(unittest.TestCase):
    """The read model stays UI-free, permission-free and provider-free."""

    def _strings(self, value):
        if isinstance(value, dict):
            for key, item in value.items():
                yield key
                yield from self._strings(item)
        elif isinstance(value, (list, tuple)):
            for item in value:
                yield from self._strings(item)
        else:
            yield value

    def test_no_ui_surface_in_read_model(self):
        self.assertEqual(rmd.FORBIDDEN_MODEL_TOKENS, frozenset({"theme", "layout", "player", "open",
                                                               "download", "play"}))
        for name in ("document", "media", "image", "audio"):
            model = disclose(name=name)
            for text in self._strings(model):
                lowered = str(text).lower()
                for token in rmd.FORBIDDEN_MODEL_TOKENS:
                    self.assertNotIn(token, lowered,
                                     f"{token!r} leaked into read model value {text!r}")
        for public in (name for name in vars(rmd) if not name.startswith("_")):
            for token in rmd.FORBIDDEN_SURFACE_TOKENS:
                self.assertNotIn(token, public.lower(),
                                 f"{token!r} leaked into public name {public!r}")

    def test_permission_authority_stays_external(self):
        model = disclose()
        authorization_fields = {"grant", "permission", "authorization", "auth", "token", "role",
                                "decision", "policy", "allow", "deny", "scope"}
        self.assertFalse(authorization_fields & set(model))
        self.assertFalse(authorization_fields & set(model["readback"]))
        self.assertFalse(authorization_fields & set(model["source_receipt"]))
        permit, result, now = build(revoked=True)
        snapshot = (permit.recipient, permit.request_id, permit.preview_type, permit.revoked)
        with self.assertRaises(rmd.Refusal) as caught:
            rmd.disclose(permit, result, now=now)
        self.assertEqual(caught.exception.reason, rmd.REVOKED)
        self.assertEqual((permit.recipient, permit.request_id, permit.preview_type, permit.revoked),
                         snapshot)
        self.assertIs(permit.revoked, True)

    def test_module_is_pure_stdlib_without_runtime_or_provider(self):
        source = Path(rmd.__file__).read_text(encoding="utf-8")
        tree = ast.parse(source)
        imported, names = set(), set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                if node.level == 0 and node.module:
                    imported.add(node.module.split(".")[0])
            elif isinstance(node, ast.Name):
                names.add(node.id)
            elif isinstance(node, ast.Attribute):
                names.add(node.attr)
        self.assertEqual(imported, {"__future__", "dataclasses", "hashlib", "hmac", "json", "re"})
        forbidden = {"open", "exec", "eval", "__import__", "input", "system", "popen", "Popen",
                     "run", "check_output", "urlopen", "connect", "socket", "request", "fork",
                     "spawn", "sleep", "remove", "unlink", "write", "mkdir", "read_text",
                     "write_text", "urllib", "requests"}
        self.assertFalse(names & forbidden, names & forbidden)
        self.assertFalse(imported & {"jarvis", "controller", "candidate_next", "urllib", "http",
                                     "socket", "subprocess", "pathlib", "os", "sqlite3", "requests"})

    def test_scope_is_distinct_from_b80_b71_b47(self):
        self.assertEqual(rmd.OUT_OF_SCOPE_CONCERNS, ("B80_PERMISSION", "B71_ATELIER",
                                                    "B47_ACCESSIBILITY"))
        model = disclose()
        self.assertFalse({"permission", "atelier", "accessibility", "aria", "theme", "layout",
                          "player"} & set(model))
        self.assertEqual(model["schema"], "B88-M05-RESULT-MEDIA-DISCLOSURE/1")


# Pinned once from the nominal document fixture: stable readback metadata.
GOLDEN_DOCUMENT_READBACK_ID = "60e87dbe535b7e47bae2c1f9a1b483fa30494c42c38349c99f17410bf8e040d9"
GOLDEN_DOCUMENT_BYTES_SHA256 = "dffe90182e97c80cc95e0750ef2a4e2a93d5e6f2c62eec1f2097646cfe2156d4"
GOLDEN_DOCUMENT_BYTES = (
    b'{"content_kind":"document","content_uri":"content/report-1.md","coverage":{"end":4,'
    b'"kind":"region","partial":true,"start":2},"format":"text/markdown","preview_type":'
    b'"text_excerpt","provenance_link":"provenance/rcpt-1","readback":{"readback_id":'
    b'"60e87dbe535b7e47bae2c1f9a1b483fa30494c42c38349c99f17410bf8e040d9","readback_schema":'
    b'"B88-M05-RESULT-MEDIA-READBACK/1"},"recipient":"user-a","request_id":"req-1",'
    b'"result_id":"res-1","schema":"B88-M05-RESULT-MEDIA-DISCLOSURE/1","size_bytes":32,'
    b'"source_receipt":{"receipt_id":"rcpt-1","receipt_sha256":"3d6aa41ac11298ef80aed18cbbe'
    b'c7e12055f770140f50cab01bc1ecc15f014ae","source_sha256":"356522dc58247b926cfc94d2d2a25'
    b'00287145860a2852dfba49d113555c24280"}}'
)


if __name__ == "__main__":
    unittest.main()
