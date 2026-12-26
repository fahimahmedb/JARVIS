"""M05 DEV · B80 capability consent read model tests (DEV_CANDIDATE_ONLY).

Synthetic identifiers only. No visuals, no real microphone, no permission
edits, no network, no filesystem, no runtime. Distinct from the B57 profile
batch and the B47 accessibility batch.
"""
from __future__ import annotations

from dataclasses import FrozenInstanceError
import json
import unittest

import capability_consent_readmodel as ccr


NOW = 1_000
EXPIRES = 1_700


def grant(grant_id, route, devices=("dev-a",), expires_at=EXPIRES, issued_at=0):
    return {"grant_id": grant_id, "route": route, "devices": list(devices),
            "issued_at": issued_at, "expires_at": expires_at}


def consent(subject, kind, target, granted=True, expires_at=EXPIRES):
    return {"subject": subject, "kind": kind, "target": target, "granted": granted,
            "expires_at": expires_at}


def attest(capability, device, proof_status=ccr.PROOF_VERIFIED, proof_id="proof.001"):
    return {"capability": capability, "device": device, "proof_id": proof_id,
            "proof_status": proof_status}


def authority(**overrides):
    base = {
        "schema": ccr.SCHEMA_AUTHORITY,
        "epoch": 1,
        "grants": [grant("g-read", "conversation.read", ("dev-a", "dev-b")),
                   grant("g-effect", "work.propose")],
        "revocations": [],
        "consents": [consent("dev-a", "MODEL", "qwen.m05"), consent("dev-a", "TOOL", "hermes.m05")],
        "attestations": [attest("work.propose", "dev-a")],
        "microphones": [],
    }
    base.update(overrides)
    return base


def read_request(subject="dev-a", route="conversation.read", now=NOW):
    return {"subject": subject, "route": route, "now": now}


def effect_request(subject="dev-a", now=NOW, model="qwen.m05", tool="hermes.m05"):
    return {"subject": subject, "route": "work.propose", "now": now, "model": model, "tool": tool}


class NominalTests(unittest.TestCase):
    def test_authorized_read_scoped_and_bound(self):
        view = ccr.project(authority(), read_request())
        self.assertEqual(view.display, ccr.READ_AUTHORIZED)
        self.assertEqual(view.reasons, ())
        self.assertEqual(view.route_class, "READ")
        self.assertEqual(view.device_scope, ("dev-a", "dev-b"))
        self.assertEqual(view.expires_at, EXPIRES)
        self.assertFalse(view.effect_executed)
        self.assertEqual(view.microphone, ccr.MICROPHONE_OFF)
        self.assertEqual(len(view.binding), 64)
        again = ccr.project(authority(), read_request())
        self.assertEqual(view.binding, again.binding)

    def test_fully_consented_effect_stays_a_proposal(self):
        view = ccr.project(authority(), effect_request())
        self.assertEqual(view.display, ccr.EFFECT_AWAITING_APPROVAL)
        self.assertEqual(view.reasons, ())
        self.assertEqual(view.model_consent, ccr.CONSENT_GRANTED)
        self.assertEqual(view.tool_consent, ccr.CONSENT_GRANTED)
        self.assertEqual(view.proof_status, ccr.PROOF_VERIFIED)
        self.assertFalse(view.effect_executed)
        self.assertFalse(view.stale)

    def test_back_navigation_with_unchanged_authority_is_equivalent(self):
        view = ccr.project(authority(), read_request())
        again = ccr.back_navigation(view, authority(), NOW)
        self.assertFalse(again.stale)
        self.assertEqual(again.display, ccr.READ_AUTHORIZED)
        self.assertEqual(again.binding, view.binding)

    def test_verified_microphone_is_available_but_never_active(self):
        auth = authority(microphones=[{"device": "dev-a", "status": "VERIFIED"}])
        view = ccr.project(auth, read_request())
        self.assertEqual(view.microphone, ccr.MICROPHONE_AVAILABLE_VERIFIED)
        self.assertFalse(view.microphone_active)

    def test_read_ignores_model_consent_state(self):
        auth = authority(consents=[consent("dev-a", "MODEL", "qwen.m05", granted=False)])
        view = ccr.project(auth, {**read_request(), "model": "qwen.m05"})
        self.assertEqual(view.display, ccr.READ_AUTHORIZED)
        self.assertEqual(view.model_consent, ccr.CONSENT_NOT_APPLICABLE)
        self.assertEqual(view.tool_consent, ccr.CONSENT_NOT_APPLICABLE)


class ConsentScopeTests(unittest.TestCase):
    def test_read_expired_at_boundary_is_blocked_but_not_just_before(self):
        expired = ccr.project(authority(), read_request(now=EXPIRES))
        self.assertEqual(expired.display, ccr.READ_BLOCKED)
        self.assertEqual(expired.reasons, (ccr.REASON_GRANT_EXPIRED,))
        self.assertEqual(expired.device_scope, ())
        live = ccr.project(authority(), read_request(now=EXPIRES - 1))
        self.assertEqual(live.display, ccr.READ_AUTHORIZED)

    def test_revoked_grant_blocks_read(self):
        auth = authority(revocations=[{"grant_id": "g-read", "epoch": 1}])
        view = ccr.project(auth, read_request())
        self.assertEqual(view.display, ccr.READ_BLOCKED)
        self.assertEqual(view.reasons, (ccr.REASON_GRANT_REVOKED,))

    def test_future_epoch_revocation_not_yet_effective(self):
        auth = authority(revocations=[{"grant_id": "g-read", "epoch": 9}])
        view = ccr.project(auth, read_request())
        self.assertEqual(view.display, ccr.READ_AUTHORIZED)

    def test_device_out_of_scope_and_no_grant_are_distinct(self):
        scoped = ccr.project(authority(), read_request(subject="dev-z"))
        self.assertEqual(scoped.display, ccr.READ_BLOCKED)
        self.assertEqual(scoped.reasons, (ccr.REASON_DEVICE_OUT_OF_SCOPE,))
        self.assertEqual(scoped.device_scope, ())
        none = ccr.project(authority(), read_request(route="brief.read"))
        self.assertEqual(none.reasons, (ccr.REASON_NO_GRANT,))

    def test_effect_requires_model_consent_states(self):
        no_record = authority(consents=[consent("dev-a", "TOOL", "hermes.m05")])
        view = ccr.project(no_record, effect_request())
        self.assertEqual(view.display, ccr.EFFECT_BLOCKED)
        self.assertIn(ccr.REASON_MODEL_CONSENT_MISSING, view.reasons)
        denied = authority(consents=[consent("dev-a", "MODEL", "qwen.m05", granted=False),
                                     consent("dev-a", "TOOL", "hermes.m05")])
        self.assertEqual(ccr.project(denied, effect_request()).reasons,
                         (ccr.REASON_MODEL_CONSENT_DENIED,))
        expired = authority(consents=[consent("dev-a", "MODEL", "qwen.m05", expires_at=NOW),
                                      consent("dev-a", "TOOL", "hermes.m05")])
        self.assertEqual(ccr.project(expired, effect_request()).reasons,
                         (ccr.REASON_MODEL_CONSENT_EXPIRED,))

    def test_effect_requires_tool_consent_and_named_model(self):
        no_tool = authority(consents=[consent("dev-a", "MODEL", "qwen.m05")])
        self.assertIn(ccr.REASON_TOOL_CONSENT_MISSING, ccr.project(no_tool, effect_request()).reasons)
        unnamed = ccr.project(authority(), effect_request(model=None, tool=None))
        self.assertEqual(unnamed.display, ccr.EFFECT_BLOCKED)
        self.assertEqual(unnamed.reasons, (ccr.REASON_MODEL_CONSENT_MISSING, ccr.REASON_TOOL_CONSENT_MISSING))
        self.assertEqual(unnamed.model_consent, ccr.CONSENT_MISSING)

    def test_effect_needs_verified_proof_unknown_or_failed_is_blocked(self):
        missing = authority(attestations=[])
        view = ccr.project(missing, effect_request())
        self.assertEqual(view.display, ccr.EFFECT_BLOCKED)
        self.assertEqual(view.reasons, (ccr.REASON_PROOF_UNKNOWN,))
        self.assertEqual(view.proof_status, ccr.PROOF_MISSING)
        unknown = authority(attestations=[attest("work.propose", "dev-a", proof_status="UNKNOWN")])
        view = ccr.project(unknown, effect_request())
        self.assertEqual(view.reasons, (ccr.REASON_PROOF_UNKNOWN,))
        self.assertEqual(view.proof_status, ccr.PROOF_UNKNOWN)
        self.assertEqual(view.qualification, ccr.PROOF_UNKNOWN)
        failed = authority(attestations=[attest("work.propose", "dev-a", proof_status="FAILED")])
        view = ccr.project(failed, effect_request())
        self.assertEqual(view.reasons, (ccr.REASON_PROOF_FAILED,))
        self.assertEqual(view.proof_status, ccr.PROOF_FAILED)

    def test_effect_blocked_by_missing_grant_even_with_all_consents(self):
        auth = authority(grants=[grant("g-read", "conversation.read", ("dev-a", "dev-b"))])
        view = ccr.project(auth, effect_request())
        self.assertEqual(view.display, ccr.EFFECT_BLOCKED)
        self.assertEqual(view.reasons, (ccr.REASON_NO_GRANT,))
        self.assertFalse(view.effect_executed)


class UnsupportedRouteTests(unittest.TestCase):
    def test_unsupported_route_never_authorized_even_with_grant(self):
        auth = authority(grants=[grant("g-shell", "shell.exec", ("dev-a",))])
        view = ccr.project(auth, read_request(route="shell.exec"))
        self.assertEqual(view.display, ccr.ROUTE_UNSUPPORTED)
        self.assertEqual(view.route_class, "UNSUPPORTED")
        self.assertEqual(view.reasons, (ccr.REASON_ROUTE_UNSUPPORTED,))
        self.assertEqual(view.device_scope, ())
        self.assertFalse(view.effect_executed)

    def test_unregistered_read_like_route_is_unsupported(self):
        view = ccr.project(authority(), read_request(route="conversation.read.all"))
        self.assertEqual(view.display, ccr.ROUTE_UNSUPPORTED)


class BackNavigationTests(unittest.TestCase):
    def test_back_navigation_after_revoke_is_neutralized(self):
        view = ccr.project(authority(), read_request())
        self.assertEqual(view.display, ccr.READ_AUTHORIZED)
        revoked = authority(epoch=2, revocations=[{"grant_id": "g-read", "epoch": 2}])
        again = ccr.back_navigation(view, revoked, NOW)
        self.assertTrue(again.stale)
        self.assertEqual(again.display, ccr.STALE_VIEW_NEUTRALIZED)
        self.assertEqual(again.reasons, (ccr.REASON_STALE_AUTHORITY, ccr.REASON_GRANT_REVOKED))
        self.assertEqual(again.device_scope, ())
        self.assertIsNone(again.expires_at)
        self.assertNotEqual(again.binding, view.binding)

    def test_back_navigation_after_expiry_crossed_is_neutralized(self):
        view = ccr.project(authority(), read_request())
        again = ccr.back_navigation(view, authority(), EXPIRES)
        self.assertTrue(again.stale)
        self.assertEqual(again.display, ccr.STALE_VIEW_NEUTRALIZED)
        self.assertEqual(again.reasons, (ccr.REASON_STALE_AUTHORITY, ccr.REASON_GRANT_EXPIRED))

    def test_back_navigation_requires_consent_view(self):
        with self.assertRaises(ccr.ConsentRequestError):
            ccr.back_navigation({"display": "READ_AUTHORIZED"}, authority(), NOW)
        with self.assertRaises(ccr.ConsentRequestError):
            ccr.back_navigation(ccr.project(authority(), read_request()), authority(), -1)


class FailClosedValidationTests(unittest.TestCase):
    def test_unknown_authority_field_is_rejected(self):
        smuggled = authority(more_power=True)
        with self.assertRaises(ccr.ConsentAuthorityError):
            ccr.project(smuggled, read_request())

    def test_malformed_records_are_rejected(self):
        with self.assertRaises(ccr.ConsentAuthorityError):
            ccr.project({"schema": "other"}, read_request())
        with self.assertRaises(ccr.ConsentAuthorityError):
            ccr.project(authority(epoch=True), read_request())
        with self.assertRaises(ccr.ConsentAuthorityError):
            ccr.project(authority(grants=[grant("bad id!", "conversation.read")]), read_request())
        with self.assertRaises(ccr.ConsentAuthorityError):
            ccr.project(authority(grants=[grant("g1", "conversation.read"),
                                          grant("g1", "brief.read")]), read_request())
        with self.assertRaises(ccr.ConsentAuthorityError):
            ccr.project(authority(attestations=[attest("work.propose", "dev-a"),
                                                attest("work.propose", "dev-a")]), read_request())
        with self.assertRaises(ccr.ConsentAuthorityError):
            ccr.project(authority(microphones=[{"device": "dev-a", "status": "ON"}]), read_request())
        with self.assertRaises(ccr.ConsentAuthorityError):
            bad = grant("g1", "conversation.read")
            bad["issued_at"] = EXPIRES + 1
            ccr.project(authority(grants=[bad]), read_request())

    def test_malformed_requests_are_rejected(self):
        for bad in ({"subject": "dev a", "route": "conversation.read", "now": NOW},
                    {"subject": "dev-a", "route": "conversation.read"},
                    {"subject": "dev-a", "route": "conversation.read", "now": -5},
                    {"subject": "dev-a", "route": 5, "now": NOW},
                    {"subject": "dev-a", "route": "conversation.read", "now": NOW, "admin": True},
                    {"subject": "dev-a", "route": "conversation.read", "now": NOW, "model": "two words"},
                    "not-a-record"):
            with self.assertRaises(ccr.ConsentRequestError):
                ccr.project(authority(), bad)


class ViewShapeTests(unittest.TestCase):
    def test_view_is_immutable_and_record_is_plain_json(self):
        view = ccr.project(authority(), effect_request())
        with self.assertRaises(FrozenInstanceError):
            view.display = ccr.READ_AUTHORIZED  # type: ignore[misc]
        record = view.to_record()
        self.assertEqual(record["schema"], ccr.SCHEMA_VIEW)
        self.assertEqual(record["device_scope"], ["dev-a"])
        self.assertIs(record["effect_executed"], False)
        self.assertIs(record["microphone_active"], False)
        self.assertEqual(json.loads(json.dumps(record))["binding"], view.binding)


if __name__ == "__main__":
    unittest.main()
