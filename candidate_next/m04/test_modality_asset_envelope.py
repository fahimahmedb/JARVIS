"""Local nominal and negative tests for the typed asset envelope bridge.

Run: python3 -m unittest discover -s candidate_next/m04 -p "test_modality_asset_envelope.py"
Pure local: no provider, no upload, no file access, no network, deterministic
clock passed explicitly. Covers image/audio/video/file metadata, scope denial
and the absence of any implicit inference.
"""
from __future__ import annotations

import hashlib
import sys
import unittest
from dataclasses import FrozenInstanceError, fields
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import modality_asset_envelope as mae  # noqa: E402

NOW = 1_700_000_000
TTL = 3600
DEFAULT_PAYLOAD = b"synthetic bytes"
UNSET = object()

SAMPLES = {
    "image": "image/png",
    "audio": "audio/mpeg",
    "video": "video/mp4",
    "file": "application/octet-stream",
}


def make_envelope(modality="image", mime_type=None, payload=DEFAULT_PAYLOAD,
                  byte_length=UNSET, sha256=UNSET, source=UNSET, revision="rev-1",
                  project="p1", rights=UNSET, issued_at=NOW, expires_at=NOW + TTL):
    # Explicit None/None-like arguments are kept: they are the refusals under test.
    if mime_type is None:
        mime_type = SAMPLES.get(modality, "image/png")
    if type(payload) is bytes:
        if byte_length is UNSET:
            byte_length = len(payload)
        if sha256 is UNSET:
            sha256 = hashlib.sha256(payload).hexdigest()
    else:
        if byte_length is UNSET:
            byte_length = 16
        if sha256 is UNSET:
            sha256 = hashlib.sha256(b"declared-only").hexdigest()
    if source is UNSET:
        source = mae.AssetSource("synthetic-fixture-a")
    if rights is UNSET:
        scopes = [mae.READ_SCOPE]
        if modality in mae.MODALITIES:
            scopes.append(f"asset.{modality}")
        rights = mae.ProjectRights(project, tuple(scopes))
    return mae.AssetEnvelope(
        modality=modality, mime_type=mime_type, byte_length=byte_length, sha256=sha256,
        source=source, revision=revision, project=project, rights=rights,
        issued_at=issued_at, expires_at=expires_at, payload=payload)


def digest(payload):
    return hashlib.sha256(payload).hexdigest()


class NominalMetadataTests(unittest.TestCase):
    def assert_metadata(self, modality, mime_type, payload):
        descriptor = mae.bridge_to_descriptor(make_envelope(modality, payload=payload), NOW)
        self.assertEqual(descriptor.schema, mae.DESCRIPTOR_SCHEMA)
        self.assertEqual(descriptor.modality, modality)
        self.assertEqual(descriptor.mime_type, mime_type)
        self.assertEqual(descriptor.byte_length, len(payload))
        self.assertEqual(descriptor.sha256, digest(payload))
        self.assertEqual(descriptor.source, "synthetic-fixture-a")
        self.assertEqual(descriptor.revision, "rev-1")
        self.assertEqual(descriptor.project, "p1")
        self.assertEqual(descriptor.rights_scopes,
                         tuple(sorted((f"asset.{modality}", "asset.read"))))
        self.assertEqual(descriptor.issued_at, NOW)
        self.assertEqual(descriptor.expires_at, NOW + TTL)
        self.assertIs(descriptor.payload_verified, True)
        return descriptor

    def test_image_metadata_descriptor(self):
        self.assert_metadata("image", "image/png", b"synthetic image bytes")

    def test_audio_metadata_descriptor(self):
        self.assert_metadata("audio", "audio/mpeg", b"synthetic audio bytes")

    def test_video_metadata_descriptor(self):
        self.assert_metadata("video", "video/mp4", b"synthetic video bytes")

    def test_file_metadata_descriptor(self):
        self.assert_metadata("file", "application/octet-stream", b"synthetic file bytes")

    def test_descriptor_typed_serializable_and_frozen(self):
        first = mae.bridge_to_descriptor(make_envelope("image"), NOW)
        second = mae.bridge_to_descriptor(make_envelope("image"), NOW)
        self.assertEqual(first, second)
        self.assertEqual(set(first.as_dict()),
                         {field.name for field in fields(mae.ModalityDescriptor)})
        self.assertEqual(first.as_dict()["sha256"], digest(DEFAULT_PAYLOAD))
        with self.assertRaises(FrozenInstanceError):
            first.modality = "file"

    def test_metadata_only_envelope_has_no_payload_inference(self):
        descriptor = mae.bridge_to_descriptor(make_envelope("file", payload=None), NOW)
        self.assertIs(descriptor.payload_verified, False)
        self.assertEqual(descriptor.byte_length, 16)


class NoImplicitInferenceTests(unittest.TestCase):
    def test_envelope_declares_only_typed_metadata_fields(self):
        self.assertEqual(set(mae.AssetEnvelope.__dataclass_fields__), {
            "modality", "mime_type", "byte_length", "sha256", "source", "revision",
            "project", "rights", "issued_at", "expires_at", "payload"})
        self.assertEqual(set(mae.ModalityDescriptor.__dataclass_fields__), {
            "schema", "modality", "mime_type", "byte_length", "sha256", "source",
            "revision", "project", "rights_scopes", "issued_at", "expires_at",
            "payload_verified"})

    def test_missing_modality_is_never_inferred_from_mime(self):
        for undeclared in (None, ""):
            with self.assertRaises(mae.EnvelopeRefusal) as caught:
                mae.bridge_to_descriptor(make_envelope(undeclared), NOW)
            self.assertEqual(caught.exception.code, "REFUSED_MODALITY_UNDECLARED")

    def test_unknown_modality_refused(self):
        with self.assertRaises(mae.EnvelopeRefusal) as caught:
            mae.bridge_to_descriptor(make_envelope("hologram"), NOW)
        self.assertEqual(caught.exception.code, "REFUSED_MODALITY_UNKNOWN")

    def test_no_cross_modality_reclassification(self):
        with self.assertRaises(mae.EnvelopeRefusal) as caught:
            mae.bridge_to_descriptor(
                make_envelope("image", mime_type="application/octet-stream"), NOW)
        self.assertEqual(caught.exception.code, "REFUSED_FORMAT_MISMATCH")
        with self.assertRaises(mae.EnvelopeRefusal) as caught:
            mae.bridge_to_descriptor(make_envelope("file", mime_type="image/png"), NOW)
        self.assertEqual(caught.exception.code, "REFUSED_FORMAT_MISMATCH")

    def test_required_scopes_helper_declares_no_extra_scope(self):
        self.assertEqual(mae.required_scopes("image"), ("asset.image", "asset.read"))
        self.assertEqual(mae.required_scopes("video"), ("asset.read", "asset.video"))
        with self.assertRaises(mae.EnvelopeRefusal) as caught:
            mae.required_scopes("hologram")
        self.assertEqual(caught.exception.code, "REFUSED_MODALITY_UNKNOWN")

    def test_envelope_type_required(self):
        with self.assertRaises(mae.EnvelopeRefusal) as caught:
            mae.bridge_to_descriptor({"modality": "image"}, NOW)
        self.assertEqual(caught.exception.code, "REFUSED_ENVELOPE_TYPE")

    def test_clock_must_be_explicit_integer(self):
        for bad_now in (None, "1700000000", True, NOW + TTL / 2):
            with self.assertRaises(mae.EnvelopeRefusal) as caught:
                mae.bridge_to_descriptor(make_envelope("image"), bad_now)
            self.assertEqual(caught.exception.code, "REFUSED_CLOCK_INVALID")


class FormatRefusalTests(unittest.TestCase):
    def test_unknown_format_refused(self):
        with self.assertRaises(mae.EnvelopeRefusal) as caught:
            mae.bridge_to_descriptor(
                make_envelope("file", mime_type="application/x-synthetic-unknown"), NOW)
        self.assertEqual(caught.exception.code, "REFUSED_FORMAT_UNKNOWN")

    def test_document_text_csv_and_export_scope_refused(self):
        for mime_type in ("text/csv", "text/plain", "text/markdown", "application/pdf"):
            with self.assertRaises(mae.EnvelopeRefusal) as caught:
                mae.bridge_to_descriptor(
                    make_envelope("file", mime_type=mime_type), NOW)
            self.assertEqual(caught.exception.code, "REFUSED_FORMAT_DOCUMENT_SCOPE")

    def test_malformed_mime_refused(self):
        for mime_type in ("image/png; charset=binary", "IMAGE/PNG", "png", "image//png", ""):
            with self.assertRaises(mae.EnvelopeRefusal) as caught:
                mae.bridge_to_descriptor(make_envelope("image", mime_type=mime_type), NOW)
            self.assertEqual(caught.exception.code, "REFUSED_FORMAT_MALFORMED")

    def test_all_declared_modality_formats_are_accepted(self):
        for modality, mimes in mae.MIME_BY_MODALITY.items():
            for mime_type in sorted(mimes):
                descriptor = mae.bridge_to_descriptor(
                    make_envelope(modality, mime_type=mime_type), NOW)
                self.assertEqual((descriptor.modality, descriptor.mime_type),
                                 (modality, mime_type))


class ByteMetadataRefusalTests(unittest.TestCase):
    def test_length_mismatch_refused(self):
        with self.assertRaises(mae.EnvelopeRefusal) as caught:
            mae.bridge_to_descriptor(
                make_envelope("image", byte_length=len(DEFAULT_PAYLOAD) + 1), NOW)
        self.assertEqual(caught.exception.code, "REFUSED_LENGTH_MISMATCH")

    def test_hash_mismatch_refused(self):
        with self.assertRaises(mae.EnvelopeRefusal) as caught:
            mae.bridge_to_descriptor(
                make_envelope("image", sha256=digest(b"other synthetic bytes")), NOW)
        self.assertEqual(caught.exception.code, "REFUSED_HASH_MISMATCH")

    def test_malformed_hash_refused(self):
        for bad_hash in ("0" * 63, "A" * 64, "z" * 64, 64 * "0" + "\n", None):
            with self.assertRaises(mae.EnvelopeRefusal) as caught:
                mae.bridge_to_descriptor(make_envelope("image", sha256=bad_hash), NOW)
            self.assertEqual(caught.exception.code, "REFUSED_HASH_MALFORMED")

    def test_invalid_length_refused(self):
        for bad_length in (0, -1, True, "16", None):
            with self.assertRaises(mae.EnvelopeRefusal) as caught:
                mae.bridge_to_descriptor(
                    make_envelope("image", payload=None, byte_length=bad_length), NOW)
            self.assertEqual(caught.exception.code, "REFUSED_LENGTH_INVALID")

    def test_oversize_refused_and_limit_boundary(self):
        limit = mae.MAX_BYTES_BY_MODALITY["video"]
        descriptor = mae.bridge_to_descriptor(
            make_envelope("video", payload=None, byte_length=limit), NOW)
        self.assertEqual(descriptor.byte_length, limit)
        with self.assertRaises(mae.EnvelopeRefusal) as caught:
            mae.bridge_to_descriptor(
                make_envelope("video", payload=None, byte_length=limit + 1), NOW)
        self.assertEqual(caught.exception.code, "REFUSED_OVERSIZE")
        with self.assertRaises(mae.EnvelopeRefusal) as caught:
            mae.bridge_to_descriptor(
                make_envelope("image", payload=None,
                              byte_length=mae.MAX_BYTES_BY_MODALITY["image"] + 1), NOW)
        self.assertEqual(caught.exception.code, "REFUSED_OVERSIZE")

    def test_payload_type_refused(self):
        for bad_payload in ("synthetic bytes", bytearray(b"synthetic bytes"), 12):
            with self.assertRaises(mae.EnvelopeRefusal) as caught:
                mae.bridge_to_descriptor(make_envelope("image", payload=bad_payload), NOW)
            self.assertEqual(caught.exception.code, "REFUSED_PAYLOAD_TYPE")


class ProvenanceRefusalTests(unittest.TestCase):
    def test_hidden_source_refused(self):
        for source in (mae.AssetSource("synthetic-fixture-a", hidden=True),
                       mae.AssetSource(".synthetic-fixture-a"),
                       mae.AssetSource("synthetic-fixture-a", hidden="yes")):
            with self.assertRaises(mae.EnvelopeRefusal) as caught:
                mae.bridge_to_descriptor(make_envelope("image", source=source), NOW)
            self.assertEqual(caught.exception.code, "REFUSED_SOURCE_HIDDEN")

    def test_source_malformed_and_undeclared_refused(self):
        for source, code in ((mae.AssetSource("dir/synthetic.bin"), "REFUSED_SOURCE_MALFORMED"),
                             (mae.AssetSource("dir\\synthetic.bin"), "REFUSED_SOURCE_MALFORMED"),
                             (mae.AssetSource("..synthetic"), "REFUSED_SOURCE_MALFORMED"),
                             (mae.AssetSource(" synthetic"), "REFUSED_SOURCE_MALFORMED"),
                             (mae.AssetSource(""), "REFUSED_SOURCE_UNDECLARED"),
                             (mae.AssetSource("   "), "REFUSED_SOURCE_UNDECLARED"),
                             (None, "REFUSED_SOURCE_UNDECLARED"),
                             ("synthetic-fixture-a", "REFUSED_SOURCE_UNDECLARED")):
            with self.assertRaises(mae.EnvelopeRefusal) as caught:
                mae.bridge_to_descriptor(make_envelope("image", source=source), NOW)
            self.assertEqual(caught.exception.code, code)

    def test_revision_undeclared_refused(self):
        for bad_revision in ("", "   ", None, 7):
            with self.assertRaises(mae.EnvelopeRefusal) as caught:
                mae.bridge_to_descriptor(
                    make_envelope("image", revision=bad_revision), NOW)
            self.assertEqual(caught.exception.code, "REFUSED_REVISION_UNDECLARED")


class RightsScopeDenialTests(unittest.TestCase):
    def test_scope_denied_missing_read_scope(self):
        rights = mae.ProjectRights("p1", ("asset.image",))
        with self.assertRaises(mae.EnvelopeRefusal) as caught:
            mae.bridge_to_descriptor(make_envelope("image", rights=rights), NOW)
        self.assertEqual(caught.exception.code, "REFUSED_SCOPE_DENIED")

    def test_scope_denied_missing_modality_scope(self):
        rights = mae.ProjectRights("p1", ("asset.read", "asset.file"))
        with self.assertRaises(mae.EnvelopeRefusal) as caught:
            mae.bridge_to_descriptor(make_envelope("image", rights=rights), NOW)
        self.assertEqual(caught.exception.code, "REFUSED_SCOPE_DENIED")
        with self.assertRaises(mae.EnvelopeRefusal) as caught:
            mae.bridge_to_descriptor(
                make_envelope("audio", rights=mae.ProjectRights("p1", ())), NOW)
        self.assertEqual(caught.exception.code, "REFUSED_SCOPE_DENIED")

    def test_project_denied(self):
        rights = mae.ProjectRights("p2", ("asset.read", "asset.image"))
        with self.assertRaises(mae.EnvelopeRefusal) as caught:
            mae.bridge_to_descriptor(make_envelope("image", rights=rights), NOW)
        self.assertEqual(caught.exception.code, "REFUSED_PROJECT_DENIED")

    def test_rights_and_project_undeclared_refused(self):
        for rights, code in ((None, "REFUSED_RIGHTS_UNDECLARED"),
                             ({"project": "p1"}, "REFUSED_RIGHTS_UNDECLARED"),
                             (mae.ProjectRights("", ("asset.read", "asset.image")),
                              "REFUSED_PROJECT_UNDECLARED")):
            with self.assertRaises(mae.EnvelopeRefusal) as caught:
                mae.bridge_to_descriptor(make_envelope("image", rights=rights), NOW)
            self.assertEqual(caught.exception.code, code)
        with self.assertRaises(mae.EnvelopeRefusal) as caught:
            mae.bridge_to_descriptor(make_envelope("image", project=""), NOW)
        self.assertEqual(caught.exception.code, "REFUSED_PROJECT_UNDECLARED")

    def test_scope_container_must_be_typed_strings(self):
        rights = mae.ProjectRights("p1", ("asset.read", 7))
        with self.assertRaises(mae.EnvelopeRefusal) as caught:
            mae.bridge_to_descriptor(make_envelope("image", rights=rights), NOW)
        self.assertEqual(caught.exception.code, "REFUSED_SCOPE_DENIED")


class LifetimeRefusalTests(unittest.TestCase):
    def test_lifetime_expired_refused(self):
        for now in (NOW + TTL, NOW + TTL + 1):
            with self.assertRaises(mae.EnvelopeRefusal) as caught:
                mae.bridge_to_descriptor(make_envelope("image"), now)
            self.assertEqual(caught.exception.code, "REFUSED_LIFETIME_EXPIRED")

    def test_lifetime_not_yet_valid_refused(self):
        with self.assertRaises(mae.EnvelopeRefusal) as caught:
            mae.bridge_to_descriptor(make_envelope("image"), NOW - 1)
        self.assertEqual(caught.exception.code, "REFUSED_LIFETIME_NOT_YET_VALID")

    def test_lifetime_invalid_refused(self):
        for issued_at, expires_at in ((NOW, NOW), (NOW + TTL, NOW), (-5, NOW + TTL)):
            with self.assertRaises(mae.EnvelopeRefusal) as caught:
                mae.bridge_to_descriptor(
                    make_envelope("image", issued_at=issued_at, expires_at=expires_at), NOW)
            self.assertEqual(caught.exception.code, "REFUSED_LIFETIME_INVALID")

    def test_lifetime_too_long_refused(self):
        expires_at = NOW + mae.MAX_LIFETIME_SECONDS + 1
        with self.assertRaises(mae.EnvelopeRefusal) as caught:
            mae.bridge_to_descriptor(make_envelope("image", expires_at=expires_at), NOW)
        self.assertEqual(caught.exception.code, "REFUSED_LIFETIME_TOO_LONG")

    def test_lifetime_undeclared_refused(self):
        for issued_at, expires_at in ((None, NOW + TTL), (NOW, None), ("now", NOW + TTL),
                                      (NOW, "3600")):
            with self.assertRaises(mae.EnvelopeRefusal) as caught:
                mae.bridge_to_descriptor(
                    make_envelope("image", issued_at=issued_at, expires_at=expires_at), NOW)
            self.assertEqual(caught.exception.code, "REFUSED_LIFETIME_UNDECLARED")


class ScopeBoundaryTests(unittest.TestCase):
    def test_refusal_code_contract_pinned(self):
        self.assertEqual(mae.REFUSAL_CODES, frozenset({
            "REFUSED_ENVELOPE_TYPE", "REFUSED_CLOCK_INVALID",
            "REFUSED_MODALITY_UNDECLARED", "REFUSED_MODALITY_UNKNOWN",
            "REFUSED_FORMAT_MALFORMED", "REFUSED_FORMAT_DOCUMENT_SCOPE",
            "REFUSED_FORMAT_UNKNOWN", "REFUSED_FORMAT_MISMATCH",
            "REFUSED_LENGTH_INVALID", "REFUSED_OVERSIZE", "REFUSED_HASH_MALFORMED",
            "REFUSED_PAYLOAD_TYPE", "REFUSED_LENGTH_MISMATCH", "REFUSED_HASH_MISMATCH",
            "REFUSED_SOURCE_UNDECLARED", "REFUSED_SOURCE_MALFORMED", "REFUSED_SOURCE_HIDDEN",
            "REFUSED_REVISION_UNDECLARED", "REFUSED_RIGHTS_UNDECLARED",
            "REFUSED_PROJECT_UNDECLARED", "REFUSED_PROJECT_DENIED", "REFUSED_SCOPE_DENIED",
            "REFUSED_LIFETIME_UNDECLARED", "REFUSED_LIFETIME_INVALID",
            "REFUSED_LIFETIME_TOO_LONG", "REFUSED_LIFETIME_NOT_YET_VALID",
            "REFUSED_LIFETIME_EXPIRED"}))

    def test_no_provider_upload_or_export_surface(self):
        for name in dir(mae):
            if name.startswith("_"):
                continue
            lowered = name.lower()
            for token in ("upload", "provider", "export", "send", "fetch", "download"):
                self.assertNotIn(token, lowered, name)
        imported = {getattr(value, "__name__", "") for value in vars(mae).values()}
        self.assertTrue({"hashlib", "re", "dataclasses"} & imported)
        self.assertFalse({"socket", "ssl", "urllib", "urllib.request", "http", "http.client",
                          "requests", "pathlib", "ftplib", "smtplib"} & imported)
        for value in vars(mae).values():
            if callable(value):
                self.assertNotIn("open", value.__name__.lower())


if __name__ == "__main__":
    unittest.main()
