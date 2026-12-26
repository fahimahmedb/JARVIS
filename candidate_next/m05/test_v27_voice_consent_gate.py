"""V27-M05-VOICE-CONSENT-GATE candidate tests - FR push-to-talk voice consent
gate with separate runtime / voice-weight license records (PRODUCT:F22).

Nominal, boundary and adversarial cases for
candidate_next/m05/v27_voice_consent_gate.py. Deterministic, local, standard
library only: no microphone, no network, no runtime and no production surface.
Run from the repository root with:

    python3 -m unittest discover -s candidate_next/m05 -p test_v27_voice_consent_gate.py
"""
from __future__ import annotations

import ast
import hashlib
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import v27_voice_consent_gate as vwc  # noqa: E402


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


NOW = 1_000
SESSION = "sess-1"
TEXT = "Envoie le rapport \u00e0 l'\u00e9quipe."
MAX_TEXT = "a" * (vwc.MAX_TRANSCRIPT_CHARS + 1)

FRENCH_TAGS = ("fr", "fr-FR", "fr_FR", "FR", "fr-be", "fr-CA", "fr-Latn", "fr-150",
               " fr-FR ", "FR_fr", "fr-FR-oxford")
NON_FRENCH_TAGS = ("", "en", "en-US", "de", "french", "francais", "fra", "frx", "fr-",
                   "-fr", "fr FR", "fr-FR;q=0.9", "x-fr", "spanish-fr", "fr-1",
                   "fr-abcdefghi", "fr-FR-", "fr,,FR", "francophonie")


def consent_of(session_id=SESSION, granted=True, granted_epoch_ms=0, expires=None):
    return vwc.Consent(session_id=session_id, granted=granted,
                       granted_epoch_ms=granted_epoch_ms, expires_epoch_ms=expires)


def runtime_of(license_id="lic-rt-1", component="whisper.cpp", allowed=True):
    return vwc.RuntimeLicense(license_id=license_id, component=component, allowed=allowed)


def voice_of(license_id="lic-vw-1", voice_id="voice-marianne", verified=True):
    return vwc.VoiceWeightLicense(license_id=license_id, voice_id=voice_id, verified=verified)


def request_of(**over):
    fields = dict(
        session_id=SESSION, mic_mode="push_to_talk", locale_tag="fr-FR", max_duration_ms=60_000,
        runtime_component="whisper.cpp", runtime_license=runtime_of(), voice_id="voice-marianne",
        voice_weight_license=voice_of(), consent=consent_of(),
    )
    fields.update(over)
    return vwc.VoiceRequest(**fields)


def open_of(now=NOW, **over):
    return vwc.open_session(request_of(**over), now=now)


def chunk_of(seq, duration_ms=120, sample_rate_hz=16_000):
    return vwc.AudioChunkMeta(seq=seq, duration_ms=duration_ms, sample_rate_hz=sample_rate_hz)


def running(chunks=3, now=NOW, **over):
    session = open_of(now=now, **over)
    for i in range(chunks):
        vwc.capture(session, chunk_of(i), now=now + 100 + i)
    return session


def stopped(**over):
    session = running(**over)
    summary = vwc.stop(session, now=NOW + 5_000)
    return session, summary


def transcript_of(session_id=SESSION, text=TEXT, digest=None):
    return vwc.Transcript(session_id=session_id, text=text,
                          transcript_sha256=digest if digest is not None
                          else vwc.transcript_digest(session_id, text))


def confirmation_of(cid="conf-1", session_id=SESSION, text=TEXT, action_id="act-1",
                    transcript_sha256=None, explicit=True):
    return vwc.Confirmation(
        confirmation_id=cid, session_id=session_id, action_id=action_id,
        transcript_sha256=transcript_sha256 if transcript_sha256 is not None
        else vwc.transcript_digest(session_id, text), explicit=explicit)


class RefusalCaseMixin:
    def expect_refusal(self, reason, call):
        with self.assertRaises(vwc.Refusal) as ctx:
            call()
        self.assertEqual(ctx.exception.reason, reason)
        return ctx.exception


class NominalLifecycleTests(RefusalCaseMixin, unittest.TestCase):
    maxDiff = None

    def test_open_returns_active_bounded_session(self):
        session = open_of()
        self.assertEqual(session.state, vwc.STATE_ACTIVE)
        self.assertEqual(session.termination, None)
        self.assertEqual(session.session_id, SESSION)
        self.assertEqual(session.locale, "fr-fr")
        self.assertEqual(session.runtime_component, "whisper.cpp")
        self.assertEqual(session.voice_id, "voice-marianne")
        self.assertEqual(session.consent_epoch_ms, 0)
        self.assertEqual(session.start_epoch_ms, NOW)
        self.assertEqual(session.deadline_epoch_ms, NOW + 60_000)
        self.assertEqual(session.buffer, ())
        self.assertIsNone(session.transcript)

    def test_capture_records_metadata_and_remaining_budget(self):
        session = open_of()
        self.assertEqual(vwc.capture(session, chunk_of(0), now=NOW + 10),
                         {"captured_chunks": 1, "remaining_ms": 60_000 - 10})
        self.assertEqual(vwc.capture(session, chunk_of(1), now=NOW + 20),
                         {"captured_chunks": 2, "remaining_ms": 60_000 - 20})
        self.assertEqual(session.buffered_chunks, 2)
        self.assertEqual([chunk.seq for chunk in session.buffer], [0, 1])

    def test_stop_returns_exact_summary_and_closes(self):
        session, summary = stopped()
        self.assertEqual(summary, {
            "schema": "V27-M05-VOICE-SESSION-SUMMARY/1",
            "session_id": SESSION,
            "locale": "fr-fr",
            "mic_mode": "push_to_talk",
            "runtime_component": "whisper.cpp",
            "voice_id": "voice-marianne",
            "consent_epoch_ms": 0,
            "start_epoch_ms": NOW,
            "deadline_epoch_ms": NOW + 60_000,
            "termination": "stopped",
            "teardown_epoch_ms": NOW + 5_000,
            "chunks_captured": 3,
            "chunks_cleared": 3,
            "buffer_cleared": True,
            "buffer": [],
        })
        self.assertEqual(session.state, vwc.STATE_CLOSED)

    def test_finalize_transcript_binds_digest(self):
        session, _ = stopped()
        stored = vwc.finalize_transcript(session, TEXT)
        self.assertEqual(stored, {"session_id": SESSION, "text": TEXT,
                                  "transcript_sha256": vwc.transcript_digest(SESSION, TEXT)})

    def test_read_only_route_executes(self):
        session, _ = stopped()
        vwc.finalize_transcript(session, TEXT)
        decision = vwc.route(session, transcript_of(), vwc.Action("act-1", "summarize"))
        self.assertEqual(decision, {
            "schema": "V27-M05-VOICE-ROUTE-DECISION/1",
            "session_id": SESSION,
            "transcript_sha256": vwc.transcript_digest(SESSION, TEXT),
            "action_id": "act-1",
            "action_kind": "summarize",
            "mutating": False,
            "confirmation_required": False,
            "confirmation_id": None,
            "outcome": "read_only_executed",
        })

    def test_mutating_route_with_binding_confirmation_executes(self):
        session, _ = stopped()
        vwc.finalize_transcript(session, TEXT)
        decision = vwc.route(session, transcript_of(), vwc.Action("act-1", "send"),
                             confirmation=confirmation_of())
        self.assertEqual(decision["outcome"], "mutating_executed")
        self.assertEqual(decision["mutating"], True)
        self.assertEqual(decision["confirmation_required"], True)
        self.assertEqual(decision["confirmation_id"], "conf-1")

    def test_full_lifecycle_end_to_end(self):
        session = open_of(now=100)
        vwc.capture(session, chunk_of(0), now=150)
        vwc.capture(session, chunk_of(1), now=250)
        summary = vwc.stop(session, now=400)
        self.assertEqual(summary["termination"], "stopped")
        vwc.finalize_transcript(session, TEXT)
        read = vwc.route(session, transcript_of(), vwc.Action("act-read", "read"))
        self.assertEqual(read["outcome"], "read_only_executed")
        self.expect_refusal(vwc.CONFIRMATION_REQUIRED,
                            lambda: vwc.route(session, transcript_of(), vwc.Action("act-2", "write")))
        write = vwc.route(session, transcript_of(), vwc.Action("act-2", "write"),
                          confirmation=confirmation_of(cid="conf-2", action_id="act-2"))
        self.assertEqual(write["outcome"], "mutating_executed")

    def test_transcript_digest_is_deterministic_and_session_bound(self):
        self.assertEqual(vwc.transcript_digest(SESSION, TEXT), vwc.transcript_digest(SESSION, TEXT))
        self.assertNotEqual(vwc.transcript_digest(SESSION, TEXT), vwc.transcript_digest("sess-2", TEXT))
        self.assertNotEqual(vwc.transcript_digest(SESSION, TEXT), vwc.transcript_digest(SESSION, TEXT + "."))

    def test_rejection_precedence_tuple_is_documented_order(self):
        self.assertEqual(vwc.REFUSAL_PRECEDENCE, vwc.REASONS)
        self.assertEqual(vwc.REASONS, (
            "INPUT_INVALID", "MIC_MODE_PROHIBITED", "CONSENT_MISSING", "LOCALE_UNSUPPORTED",
            "LICENSE_UNVERIFIED", "STATE_INVALID", "DURATION_EXCEEDED",
            "CONFIRMATION_REQUIRED", "MISMATCH"))


class LocaleValidationTests(RefusalCaseMixin, unittest.TestCase):
    def test_french_tags_accepted(self):
        for tag in FRENCH_TAGS:
            with self.subTest(tag=tag):
                self.assertTrue(vwc.is_french_locale(tag))
                self.assertEqual(open_of(locale_tag=tag).locale,
                                 tag.strip().replace("_", "-").lower())

    def test_non_french_tags_refused(self):
        for tag in NON_FRENCH_TAGS:
            with self.subTest(tag=tag):
                self.assertFalse(vwc.is_french_locale(tag))
                self.expect_refusal(vwc.LOCALE_UNSUPPORTED, lambda tag=tag: open_of(locale_tag=tag))

    def test_locale_checked_before_licenses(self):
        self.expect_refusal(vwc.LOCALE_UNSUPPORTED, lambda: open_of(
            locale_tag="en-US", runtime_license=None, voice_weight_license=None))

    def test_locale_rejects_bool_and_returns_false(self):
        self.assertFalse(vwc.is_french_locale(True))
        self.assertFalse(vwc.is_french_locale(None))


class MicModeGateTests(RefusalCaseMixin, unittest.TestCase):
    def test_always_on_background_continuous_refused(self):
        for mode in ("always_on", "background", "continuous"):
            with self.subTest(mode=mode):
                self.expect_refusal(vwc.MIC_MODE_PROHIBITED, lambda mode=mode: open_of(mic_mode=mode))

    def test_unknown_mode_is_input_invalid(self):
        for mode in ("hands_free", "push-to-talk", "Push_To_Talk", "", "PUSH_TO_TALK"):
            with self.subTest(mode=mode):
                self.expect_refusal(vwc.INPUT_INVALID, lambda mode=mode: open_of(mic_mode=mode))

    def test_non_string_mode_is_input_invalid(self):
        self.expect_refusal(vwc.INPUT_INVALID, lambda: request_of(mic_mode=None))
        self.expect_refusal(vwc.INPUT_INVALID, lambda: request_of(mic_mode=0))

    def test_prohibited_mode_wins_over_other_defects(self):
        self.expect_refusal(vwc.MIC_MODE_PROHIBITED, lambda: open_of(
            mic_mode="always_on", consent=None, locale_tag="en-US",
            runtime_license=None, voice_weight_license=None))


class ConsentGateTests(RefusalCaseMixin, unittest.TestCase):
    def test_missing_consent_refused(self):
        self.expect_refusal(vwc.CONSENT_MISSING, lambda: open_of(consent=None))

    def test_consent_not_granted_refused(self):
        self.expect_refusal(vwc.CONSENT_MISSING, lambda: open_of(consent=consent_of(granted=False)))

    def test_consent_bound_to_other_session_refused(self):
        self.expect_refusal(vwc.CONSENT_MISSING,
                            lambda: open_of(consent=consent_of(session_id="sess-9")))

    def test_consent_granted_in_the_future_refused(self):
        self.expect_refusal(vwc.CONSENT_MISSING,
                            lambda: open_of(consent=consent_of(granted_epoch_ms=NOW + 1)))

    def test_consent_at_or_before_now_accepted(self):
        self.assertEqual(open_of(consent=consent_of(granted_epoch_ms=NOW)).state, vwc.STATE_ACTIVE)
        self.assertEqual(open_of(consent=consent_of(granted_epoch_ms=NOW - 5)).state,
                         vwc.STATE_ACTIVE)

    def test_expired_consent_refused(self):
        self.expect_refusal(vwc.CONSENT_MISSING,
                            lambda: open_of(consent=consent_of(expires=NOW)))
        self.expect_refusal(vwc.CONSENT_MISSING,
                            lambda: open_of(consent=consent_of(expires=NOW - 1)))

    def test_consent_expiring_after_now_accepted(self):
        session = open_of(consent=consent_of(expires=NOW + 1))
        self.assertEqual(session.consent_epoch_ms, 0)

    def test_missing_consent_wins_over_locale_and_license_defects(self):
        self.expect_refusal(vwc.CONSENT_MISSING, lambda: open_of(
            consent=None, locale_tag="en-US", runtime_license=None, voice_weight_license=None))


class SeparateLicenseTests(RefusalCaseMixin, unittest.TestCase):
    def test_runtime_license_missing_denied_or_foreign_refused(self):
        for bad in (None, runtime_of(allowed=False), runtime_of(component="piper")):
            with self.subTest(bad=bad):
                self.expect_refusal(vwc.LICENSE_UNVERIFIED, lambda bad=bad: open_of(
                    runtime_license=bad))

    def test_voice_weight_license_missing_unverified_or_foreign_refused(self):
        for bad in (None, voice_of(verified=False), voice_of(voice_id="voice-other")):
            with self.subTest(bad=bad):
                self.expect_refusal(vwc.LICENSE_UNVERIFIED, lambda bad=bad: open_of(
                    voice_weight_license=bad))

    def test_runtime_ok_voice_unverified_still_refused(self):
        self.expect_refusal(vwc.LICENSE_UNVERIFIED,
                            lambda: open_of(voice_weight_license=voice_of(verified=False)))

    def test_voice_ok_runtime_denied_still_refused(self):
        self.expect_refusal(vwc.LICENSE_UNVERIFIED,
                            lambda: open_of(runtime_license=runtime_of(allowed=False)))

    def test_two_valid_separate_records_open(self):
        session = open_of(runtime_license=runtime_of(license_id="lic-rt-9"),
                          voice_weight_license=voice_of(license_id="lic-vw-9"))
        self.assertEqual(session.state, vwc.STATE_ACTIVE)

    def test_piper_and_sherpa_runtime_components_admitted(self):
        for component in ("piper", "sherpa-onnx"):
            with self.subTest(component=component):
                session = open_of(runtime_component=component,
                                  runtime_license=runtime_of(component=component))
                self.assertEqual(session.runtime_component, component)


class BoundedDurationTests(RefusalCaseMixin, unittest.TestCase):
    def test_duration_bounds(self):
        self.assertEqual(open_of(max_duration_ms=1).deadline_epoch_ms, NOW + 1)
        self.assertEqual(open_of(max_duration_ms=vwc.MAX_DURATION_MS).state, vwc.STATE_ACTIVE)
        for bad in (0, -1, vwc.MAX_DURATION_MS + 1, 60_000.5, True, None):
            with self.subTest(bad=bad):
                self.expect_refusal(vwc.INPUT_INVALID,
                                    lambda bad=bad: request_of(max_duration_ms=bad))

    def test_capture_one_ms_before_deadline_accepted(self):
        session = open_of()
        vwc.capture(session, chunk_of(0), now=session.deadline_epoch_ms - 1)
        self.assertEqual(session.buffered_chunks, 1)

    def test_capture_at_deadline_refused_and_tears_down(self):
        session = open_of()
        vwc.capture(session, chunk_of(0), now=NOW + 10)
        self.expect_refusal(vwc.DURATION_EXCEEDED,
                            lambda: vwc.capture(session, chunk_of(1), now=session.deadline_epoch_ms))
        self.assertEqual(session.state, vwc.STATE_CLOSED)
        self.assertEqual(session.termination, vwc.TERMINATION_TIMED_OUT)
        self.assertEqual(session.buffer, ())

    def test_capture_after_deadline_refused_and_tears_down(self):
        session = open_of(max_duration_ms=100)
        self.expect_refusal(vwc.DURATION_EXCEEDED, lambda: vwc.capture(session, chunk_of(0), now=NOW + 500))
        self.assertEqual(session.buffer, ())

    def test_expire_if_due_false_before_and_true_at_deadline(self):
        session = open_of()
        self.assertFalse(vwc.expire_if_due(session, session.deadline_epoch_ms - 1))
        self.assertEqual(session.state, vwc.STATE_ACTIVE)
        self.assertTrue(vwc.expire_if_due(session, session.deadline_epoch_ms))
        self.assertEqual(session.state, vwc.STATE_CLOSED)
        self.assertEqual(session.termination, vwc.TERMINATION_TIMED_OUT)
        self.assertEqual(session.buffer, ())

    def test_expire_if_due_on_closed_session_is_false(self):
        session, _ = stopped()
        self.assertFalse(vwc.expire_if_due(session, NOW + 10_000_000))

    def test_stop_at_or_after_deadline_terminates_timed_out(self):
        session = open_of(max_duration_ms=100)
        vwc.capture(session, chunk_of(0), now=NOW + 10)
        summary = vwc.stop(session, now=NOW + 100)
        self.assertEqual(summary["termination"], vwc.TERMINATION_TIMED_OUT)
        self.assertEqual(session.buffer, ())
        self.assertTrue(summary["buffer_cleared"])

    def test_capture_clock_before_start_is_input_invalid(self):
        session = open_of(now=5_000)
        self.expect_refusal(vwc.INPUT_INVALID, lambda: vwc.capture(session, chunk_of(0), now=4_999))

    def test_out_of_order_or_out_of_shape_chunk_refused(self):
        session = open_of()
        vwc.capture(session, chunk_of(0), now=NOW + 10)
        self.expect_refusal(vwc.INPUT_INVALID, lambda: vwc.capture(session, chunk_of(5), now=NOW + 20))
        self.expect_refusal(vwc.INPUT_INVALID, lambda: vwc.capture(session, chunk_of(2, duration_ms=0), now=NOW + 30))
        self.expect_refusal(vwc.INPUT_INVALID, lambda: vwc.capture(session, chunk_of(2, duration_ms=vwc.MAX_CHUNK_DURATION_MS + 1), now=NOW + 30))
        self.expect_refusal(vwc.INPUT_INVALID, lambda: vwc.capture(session, "not-a-chunk", now=NOW + 30))
        self.assertEqual(session.buffered_chunks, 1)


class TeardownClearsBufferTests(RefusalCaseMixin, unittest.TestCase):
    def test_stop_clears_buffer_immediately(self):
        session = running(chunks=4)
        before = session.buffer
        vwc.stop(session, now=NOW + 1)
        self.assertEqual(session.buffer, ())
        self.assertEqual(session.teardown, {"termination": "stopped",
                                            "teardown_epoch_ms": NOW + 1, "chunks_captured": 4,
                                            "chunks_cleared": 4, "buffer_cleared": True})
        self.assertEqual(len(before), 4)

    def test_cancel_clears_buffer_immediately(self):
        session = running(chunks=2)
        summary = vwc.cancel(session, now=NOW + 1)
        self.assertEqual(session.buffer, ())
        self.assertEqual(summary["termination"], "cancelled")
        self.assertTrue(summary["buffer_cleared"])
        self.assertEqual(summary["chunks_cleared"], 2)

    def test_timeout_clears_buffer_immediately(self):
        session = running(chunks=3)
        vwc.expire_if_due(session, session.deadline_epoch_ms)
        self.assertEqual(session.buffer, ())
        self.assertEqual(session.teardown["termination"], "timed_out")

    def test_summary_and_teardown_carry_no_chunk_metadata(self):
        session = running(chunks=2)
        summary = vwc.stop(session, now=NOW + 999)
        blob = repr(summary) + repr(session.teardown)
        for token in ("AudioChunkMeta", "sample_rate", "duration_ms=120"):
            self.assertNotIn(token, blob)

    def test_double_close_and_use_after_close_refused(self):
        session, _ = stopped()
        self.expect_refusal(vwc.STATE_INVALID, lambda: vwc.stop(session, now=NOW + 6_000))
        self.expect_refusal(vwc.STATE_INVALID, lambda: vwc.cancel(session, now=NOW + 6_000))
        self.expect_refusal(vwc.STATE_INVALID, lambda: vwc.capture(session, chunk_of(3), now=NOW + 6_000))

    def test_capture_on_active_with_bad_now_shape_refused(self):
        session = open_of()
        self.expect_refusal(vwc.INPUT_INVALID, lambda: vwc.capture(session, chunk_of(0), now=-1))
        self.expect_refusal(vwc.INPUT_INVALID, lambda: vwc.capture(session, chunk_of(0), now="100"))

    def test_close_with_bad_now_shape_refused(self):
        session = open_of()
        self.expect_refusal(vwc.INPUT_INVALID, lambda: vwc.stop(session, now=-5))
        self.expect_refusal(vwc.INPUT_INVALID, lambda: vwc.cancel(session, now=1.5))


class TranscriptTrustTests(RefusalCaseMixin, unittest.TestCase):
    def test_finalize_requires_stopped_close(self):
        active = running()
        self.expect_refusal(vwc.STATE_INVALID, lambda: vwc.finalize_transcript(active, TEXT))
        session = running()
        vwc.cancel(session, now=NOW + 500)
        self.expect_refusal(vwc.STATE_INVALID, lambda: vwc.finalize_transcript(session, TEXT))
        timed = running(max_duration_ms=200)
        vwc.expire_if_due(timed, timed.deadline_epoch_ms)
        self.expect_refusal(vwc.STATE_INVALID, lambda: vwc.finalize_transcript(timed, TEXT))

    def test_finalize_text_shape_refused(self):
        session, _ = stopped()
        self.expect_refusal(vwc.INPUT_INVALID, lambda: vwc.finalize_transcript(session, ""))
        self.expect_refusal(vwc.INPUT_INVALID, lambda: vwc.finalize_transcript(session, MAX_TEXT))
        self.expect_refusal(vwc.INPUT_INVALID, lambda: vwc.finalize_transcript(session, None))

    def test_finalize_twice_refused(self):
        session, _ = stopped()
        vwc.finalize_transcript(session, TEXT)
        self.expect_refusal(vwc.STATE_INVALID, lambda: vwc.finalize_transcript(session, "autre texte"))

    def test_route_before_finalize_refused(self):
        session, _ = stopped()
        self.expect_refusal(vwc.STATE_INVALID,
                            lambda: vwc.route(session, transcript_of(), vwc.Action("act-1", "read")))

    def test_route_on_active_or_cancelled_session_refused(self):
        active = running()
        self.expect_refusal(vwc.STATE_INVALID,
                            lambda: vwc.route(active, transcript_of(), vwc.Action("act-1", "read")))
        session = running()
        vwc.cancel(session, now=NOW + 500)
        self.expect_refusal(vwc.STATE_INVALID,
                            lambda: vwc.route(session, transcript_of(), vwc.Action("act-1", "read")))


class TranscriptRoutingGateTests(RefusalCaseMixin, unittest.TestCase):
    def setUp(self):
        self.session, _ = stopped()
        vwc.finalize_transcript(self.session, TEXT)

    def route(self, kind="send", *, transcript=None, action_id="act-1", confirmation=None):
        return vwc.route(self.session, transcript or transcript_of(),
                         vwc.Action(action_id, kind), confirmation=confirmation)

    def test_all_read_only_kinds_execute_without_confirmation(self):
        for kind in sorted(vwc.KIND_READ_ONLY):
            with self.subTest(kind=kind):
                self.assertEqual(self.route(kind)["outcome"], vwc.OUTCOME_READ_ONLY)

    def test_all_mutating_kinds_require_confirmation(self):
        for kind in sorted(vwc.KIND_MUTATING):
            with self.subTest(kind=kind):
                self.expect_refusal(vwc.CONFIRMATION_REQUIRED, lambda kind=kind: self.route(kind))

    def test_confirmation_bound_to_other_session_refused(self):
        self.expect_refusal(vwc.MISMATCH, lambda: self.route(
            confirmation=confirmation_of(session_id="sess-2")))

    def test_confirmation_bound_to_other_action_refused(self):
        self.expect_refusal(vwc.MISMATCH, lambda: self.route(confirmation=confirmation_of(action_id="act-x")))

    def test_confirmation_bound_to_other_transcript_refused(self):
        foreign = vwc.transcript_digest(SESSION, "texte diff\u00e9rent")
        self.expect_refusal(vwc.MISMATCH, lambda: self.route(
            confirmation=confirmation_of(transcript_sha256=foreign)))

    def test_implicit_confirmation_not_a_confirmation(self):
        self.expect_refusal(vwc.CONFIRMATION_REQUIRED,
                            lambda: self.route(confirmation=confirmation_of(explicit=False)))
        self.expect_refusal(vwc.CONFIRMATION_REQUIRED, lambda: self.route(confirmation=None))

    def test_confirmation_ignored_for_read_only(self):
        decision = self.route("query", confirmation=confirmation_of())
        self.assertEqual(decision["outcome"], vwc.OUTCOME_READ_ONLY)
        self.assertIsNone(decision["confirmation_id"])
        self.assertFalse(decision["confirmation_required"])

    def test_transcript_from_other_session_refused(self):
        other = transcript_of(session_id="sess-2")
        self.expect_refusal(vwc.MISMATCH, lambda: self.route(transcript=other))

    def test_tampered_transcript_text_refused(self):
        honest = vwc.transcript_digest(SESSION, TEXT)
        self.expect_refusal(vwc.MISMATCH,
                            lambda: self.route(transcript=transcript_of(text=TEXT + " !", digest=honest)))

    def test_resigned_forged_transcript_refused(self):
        self.expect_refusal(vwc.MISMATCH, lambda: self.route(transcript=transcript_of(text="ordre forg\u00e9")))

    def test_unknown_action_kind_refused(self):
        for kind in ("delete_file", "Read", "", "write ", "chmod", "install"):
            with self.subTest(kind=kind):
                self.expect_refusal(vwc.INPUT_INVALID, lambda kind=kind: vwc.Action("act-1", kind))

    def test_route_rejects_foreign_argument_types(self):
        self.expect_refusal(vwc.INPUT_INVALID, lambda: vwc.route(self.session, "not-a-transcript",
                                                                 vwc.Action("act-1", "read")))
        self.expect_refusal(vwc.INPUT_INVALID, lambda: vwc.route(self.session, transcript_of(), "read"))
        self.expect_refusal(vwc.INPUT_INVALID, lambda: self.route(confirmation="not-a-confirmation"))

    def test_confirmation_cannot_be_replayed_across_actions(self):
        first = self.route("send", action_id="act-1",
                           confirmation=confirmation_of(action_id="act-1"))
        self.assertEqual(first["outcome"], vwc.OUTCOME_MUTATING)
        self.expect_refusal(vwc.MISMATCH, lambda: self.route(
            "delete", action_id="act-2", confirmation=confirmation_of(action_id="act-1")))
        second = self.route("delete", action_id="act-2",
                            confirmation=confirmation_of(cid="conf-2", action_id="act-2"))
        self.assertEqual(second["outcome"], vwc.OUTCOME_MUTATING)

    def test_route_never_mutates_session(self):
        before = (self.session.state, self.session.termination, self.session.buffer,
                  dict(self.session.transcript))
        self.route("read")
        after = (self.session.state, self.session.termination, self.session.buffer,
                 dict(self.session.transcript))
        self.assertEqual(before, after)


class ModulePurityTests(unittest.TestCase):
    MODULE = Path(__file__).with_name("v27_voice_consent_gate.py")

    def test_only_allowed_stdlib_imports(self):
        tree = ast.parse(self.MODULE.read_text(encoding="utf-8"))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                imported.add(node.module.split(".")[0])
        self.assertLessEqual(imported,
                             {"__future__", "dataclasses", "hashlib", "hmac", "json", "re"})

    def test_no_effect_bearing_tokens(self):
        source = self.MODULE.read_text(encoding="utf-8")
        for token in ("socket", "subprocess", "urllib", "requests", "os.system",
                      "open(", "eval(", "exec(", "import os", "import sys"):
            self.assertNotIn(token, source)

    def test_deterministic_decisions(self):
        first, _ = stopped()
        vwc.finalize_transcript(first, TEXT)
        second, _ = stopped()
        vwc.finalize_transcript(second, TEXT)
        left = vwc.route(first, transcript_of(), vwc.Action("act-1", "send"),
                         confirmation=confirmation_of())
        right = vwc.route(second, transcript_of(), vwc.Action("act-1", "send"),
                          confirmation=confirmation_of())
        self.assertEqual(left, right)

    def test_digest_is_sha256_shaped(self):
        digest = vwc.transcript_digest(SESSION, TEXT)
        self.assertRegex(digest, r"^[a-f0-9]{64}$")
        self.assertNotEqual(digest, sha256(TEXT.encode("utf-8")))


if __name__ == "__main__":
    unittest.main()
