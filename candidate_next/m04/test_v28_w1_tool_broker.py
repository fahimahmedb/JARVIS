"""Nominal, boundary and adversarial tests for v28_w1_tool_broker (DEV candidate).

Run: python3 -m unittest discover -s candidate_next/m04 -p test_v28_w1_tool_broker.py
Scope: local bounded fixtures only, no model call, no network call, no external
effect, zero skipped tests.
"""
import ast
import hashlib
import io
import ipaddress
import json
import pathlib
import socket
import sys
import unittest
import urllib.parse
import urllib.request
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

sys_path_root = str(pathlib.Path(__file__).resolve().parent)
sys.path.insert(0, sys_path_root)
import v28_w1_tool_broker as broker

NOW = 1766100000
MAX_AGE = 86400
PUBLIC = "93.184.216.34"
PUBLIC_B = "93.184.216.35"
PUBLIC_V6 = "2606:2800:220:1:248:1893:25c8:1946"
PRIVATE = "10.0.0.5"
LOOPBACK = "127.0.0.1"
LOCAL_V6 = "::1"
DEFAULT_LIMITS = list(broker.LIMITS)


def sha(name):
    return hashlib.sha256(name.encode("utf-8")).hexdigest()


def policy(**over):
    doc = {
        "schema": broker.POLICY,
        "projects": ["jarvis"],
        "revision": 3,
        "issued_at_epoch": NOW - 3600,
        "max_age_seconds": MAX_AGE,
        "schemes": ["https"],
        "tools": ["F07"],
        "allowed_hosts": ["example.org", "*.docs.example.org"],
        "blocked_host_suffixes": [".corp.example"],
        "blocked_cidrs": ["192.168.100.0/24"],
        "allowed_ports": [443],
        "allow_ip_literals": False,
    }
    doc.update(over)
    doc["manifest_sha256"] = broker.manifest_digest(doc)
    return doc


def evidence(addresses=(PUBLIC,), receipt=None, observed=NOW - 30):
    return {"addresses": list(addresses),
            "receipt_sha256": sha(receipt or "receipt-1"),
            "observed_at_epoch": observed}


DEFAULT = object()


def call(call_id="c1", tool="F07", url="https://example.org/docs/a?x=1", ev=DEFAULT):
    return {"id": call_id, "tool": tool, "url": url,
            "resolution_evidence": evidence() if ev is DEFAULT else ev}


def envelope(pol_over=None, req_over=None, calls=None, pin_over=None):
    pol = policy(**(pol_over or {}))
    pin = {"sha256": pol["manifest_sha256"], "revision": pol["revision"],
           "observed_at_epoch": NOW - 60}
    pin.update(pin_over or {})
    req = {"schema": broker.REQUEST, "project": "jarvis",
           "calls": list(calls) if calls is not None else [call()],
           "pin": pin, "now_epoch": NOW}
    req.update(req_over or {})
    return {"request": req, "policy": pol}


def assess(env):
    return broker.assess(env)


def only_call(doc, index=0):
    return doc["calls"][index]


def refused_code(doc):
    return doc["reasons"][0]


class UrlCanonicalizeNominalTests(unittest.TestCase):
    def test_nominal_https_url_is_canonicalized_with_digest(self):
        parts = broker.canonicalize_url("https://Example.org/docs/a?x=1")
        self.assertEqual(parts["scheme"], "https")
        self.assertEqual(parts["host"], "example.org")
        self.assertEqual(parts["host_kind"], "NAME")
        self.assertEqual(parts["port"], 443)
        self.assertEqual(parts["path"], "/docs/a")
        self.assertEqual(parts["query"], "x=1")
        self.assertEqual(parts["canonical_url"], "https://example.org/docs/a?x=1")
        self.assertEqual(parts["url_sha256"], sha(parts["canonical_url"]))
        self.assertFalse(parts["fragment_dropped"])
        self.assertFalse(parts["explicit_default_port_dropped"])

    def test_fragment_is_dropped_and_reported(self):
        parts = broker.canonicalize_url("https://example.org/a#section-2")
        self.assertTrue(parts["fragment_dropped"])
        self.assertEqual(parts["canonical_url"], "https://example.org/a")

    def test_empty_path_becomes_root(self):
        parts = broker.canonicalize_url("https://example.org")
        self.assertEqual(parts["path"], "/")
        self.assertEqual(parts["canonical_url"], "https://example.org/")

    def test_explicit_default_port_is_dropped(self):
        parts = broker.canonicalize_url("https://example.org:443/a")
        self.assertEqual(parts["port"], 443)
        self.assertTrue(parts["explicit_default_port_dropped"])
        self.assertEqual(parts["canonical_url"], "https://example.org/a")

    def test_non_default_port_is_kept(self):
        parts = broker.canonicalize_url("https://example.org:8443/a")
        self.assertEqual(parts["port"], 8443)
        self.assertEqual(parts["canonical_url"], "https://example.org:8443/a")
        self.assertFalse(parts["explicit_default_port_dropped"])

    def test_http_default_port_is_implicit(self):
        parts = broker.canonicalize_url("http://example.org:80/a")
        self.assertEqual(parts["port"], 80)
        self.assertEqual(parts["canonical_url"], "http://example.org/a")

    def test_query_is_preserved_verbatim_and_ordered(self):
        parts = broker.canonicalize_url("https://example.org/a?b=2&a=1")
        self.assertEqual(parts["query"], "b=2&a=1")
        self.assertEqual(parts["canonical_url"], "https://example.org/a?b=2&a=1")

    def test_empty_query_marker_is_dropped(self):
        parts = broker.canonicalize_url("https://example.org/a?")
        self.assertEqual(parts["query"], "")
        self.assertEqual(parts["canonical_url"], "https://example.org/a")

    def test_ipv6_literal_is_canonicalized_with_brackets(self):
        parts = broker.canonicalize_url("https://[%s]:8443/p" % PUBLIC_V6)
        self.assertEqual(parts["host_kind"], "IPV6")
        self.assertEqual(parts["host"], PUBLIC_V6)
        self.assertEqual(parts["address"], PUBLIC_V6)
        self.assertEqual(parts["canonical_url"], "https://[%s]:8443/p" % PUBLIC_V6)

    def test_ipv4_literal_is_classified(self):
        parts = broker.canonicalize_url("https://%s/p" % PUBLIC)
        self.assertEqual(parts["host_kind"], "IPV4")
        self.assertEqual(parts["address"], PUBLIC)
        self.assertEqual(parts["canonical_url"], "https://%s/p" % PUBLIC)

    def test_canonicalization_is_idempotent(self):
        first = broker.canonicalize_url("https://Example.org:443/a?q=1#f")
        second = broker.canonicalize_url(first["canonical_url"])
        self.assertEqual(first["canonical_url"], second["canonical_url"])
        self.assertEqual(first["url_sha256"], second["url_sha256"])
        self.assertFalse(second["fragment_dropped"])

    def test_url_digest_matches_stable_reference(self):
        parts = broker.canonicalize_url("https://example.org/docs/a?x=1")
        reference = hashlib.sha256(b"https://example.org/docs/a?x=1").hexdigest()
        self.assertEqual(parts["url_sha256"], reference)

    def test_canonical_form_is_json_stable(self):
        parts = broker.canonicalize_url("https://example.org/a")
        self.assertEqual(broker.canonical(parts), broker.canonical(parts))
        self.assertEqual(json.loads(broker.canonical(parts))["host"], "example.org")

    def test_maximum_length_url_is_accepted(self):
        raw = "https://example.org/" + "a" * (broker.MAX_URL - len("https://example.org/"))
        self.assertEqual(len(raw), broker.MAX_URL)
        self.assertTrue(broker.canonicalize_url(raw)["canonical_url"].startswith("https://"))

    def test_single_label_host_is_canonicalized(self):
        parts = broker.canonicalize_url("https://intranet/a")
        self.assertEqual(parts["host_kind"], "NAME")
        self.assertEqual(parts["host"], "intranet")


class UrlCanonicalizeAdversarialTests(unittest.TestCase):
    def assert_refused(self, raw, code):
        with self.assertRaises(broker.Refusal) as caught:
            broker.canonicalize_url(raw)
        self.assertEqual(str(caught.exception), code)

    def test_empty_url(self):
        self.assert_refused("", "URL_EMPTY")

    def test_non_string_url(self):
        for raw in (None, 12, 1.5, b"https://example.org/", ["https://example.org/"], {}):
            self.assert_refused(raw, "URL_NOT_TEXT")

    def test_untrimmed_url(self):
        self.assert_refused(" https://example.org/", "URL_UNTRIMMED")
        self.assert_refused("https://example.org/ ", "URL_UNTRIMMED")

    def test_control_character_url(self):
        self.assert_refused("https://exa\tmple.org/", "URL_CONTROL_CHARACTER")
        self.assert_refused("https://example.org/\x00", "URL_CONTROL_CHARACTER")
        self.assert_refused("https://example.org/\x7f", "URL_CONTROL_CHARACTER")

    def test_unsafe_character_url(self):
        self.assert_refused("https://example.org/a\\b", "URL_UNSAFE_CHARACTER")
        self.assert_refused('https://example.org/"x', "URL_UNSAFE_CHARACTER")
        self.assert_refused("https://example.org/<x>", "URL_UNSAFE_CHARACTER")
        self.assert_refused("https://example.org/'x", "URL_UNSAFE_CHARACTER")

    def test_too_long_url(self):
        self.assert_refused("https://example.org/" + "a" * broker.MAX_URL, "URL_TOO_LONG")

    def test_userinfo_is_refused(self):
        self.assert_refused("https://user:pass@example.org/", "URL_USERINFO_REFUSED")
        self.assert_refused("https://example.org@evil.test/", "URL_USERINFO_REFUSED")
        self.assert_refused("https://example.org%2f@evil.test/", "URL_USERINFO_REFUSED")

    def test_percent_encoded_host_is_refused(self):
        self.assert_refused("https://example%2eorg/", "URL_HOST_PERCENT_ENCODED")

    def test_missing_scheme(self):
        self.assert_refused("example.org/a", "URL_SCHEME_MISSING")
        self.assert_refused("//example.org/a", "URL_SCHEME_MISSING")

    def test_non_http_scheme(self):
        for raw in ("javascript:alert(1)", "file:///etc/passwd", "ftp://example.org/",
                    "gopher://example.org/", "data:text/plain,x"):
            self.assert_refused(raw, "URL_SCHEME_NOT_PERMITTED")

    def test_missing_host(self):
        self.assert_refused("https:///path", "URL_HOST_MISSING")
        self.assert_refused("https://:443/path", "URL_HOST_MISSING")

    def test_trailing_dot_host(self):
        self.assert_refused("https://example.org./a", "URL_HOST_TRAILING_DOT")

    def test_invalid_port(self):
        self.assert_refused("https://example.org:/a", "URL_PORT_INVALID")
        self.assert_refused("https://example.org:99999/a", "URL_PORT_INVALID")
        self.assert_refused("https://example.org:-1/a", "URL_PORT_INVALID")

    def test_non_ascii_host(self):
        self.assert_refused("https://exámple.org/", "URL_HOST_INVALID")

    def test_malformed_names(self):
        for raw in ("https://a..b/", "https://a_b.org/", "https://-ab.org/",
                    "https://ab-.org/", "https://./",
                    "https://" + "a" * 64 + ".org/", "https://" + "a." * 140 + "org/"):
            self.assert_refused(raw, "URL_HOST_INVALID")

    def test_decimal_ip_literal(self):
        self.assert_refused("https://2130706433/", "URL_HOST_LITERAL_NON_CANONICAL")

    def test_octal_ip_literal(self):
        self.assert_refused("https://0177.0.0.1/", "URL_HOST_LITERAL_NON_CANONICAL")
        self.assert_refused("https://010.0.0.1/", "URL_HOST_LITERAL_NON_CANONICAL")

    def test_hex_ip_literal(self):
        self.assert_refused("https://0x7f000001/", "URL_HOST_LITERAL_NON_CANONICAL")

    def test_short_ip_literal(self):
        self.assert_refused("https://127.1/", "URL_HOST_LITERAL_NON_CANONICAL")
        self.assert_refused("https://1.2.3.4.5/", "URL_HOST_LITERAL_NON_CANONICAL")
        self.assert_refused("https://999.1.1.1/", "URL_HOST_LITERAL_NON_CANONICAL")

    def test_ipv4_mapped_ipv6_is_not_canonical(self):
        self.assert_refused("https://[::ffff:127.0.0.1]/", "URL_HOST_LITERAL_NON_CANONICAL")

    def test_non_canonical_ipv6_text(self):
        self.assert_refused("https://[0:0:0:0:0:0:0:1]/", "URL_HOST_LITERAL_NON_CANONICAL")

    def test_broken_ipv6_literal(self):
        self.assert_refused("https://[::1", "URL_UNPARSEABLE")
        self.assert_refused("https://[::zz]/", "URL_UNPARSEABLE")
        self.assert_refused("https://[1.2.3.4]/", "URL_UNPARSEABLE")
        self.assert_refused("https://[2001:db8::1]x/", "URL_UNPARSEABLE")

    def test_canonicalize_url_never_touches_the_network(self):
        with patch.object(socket, "getaddrinfo", side_effect=AssertionError("resolution")), \
                patch.object(socket, "socket", side_effect=AssertionError("socket")):
            parts = broker.canonicalize_url("https://example.org/a")
        self.assertEqual(parts["host"], "example.org")


class SsrfGuardPolicyTests(unittest.TestCase):
    def test_allowed_host_grants(self):
        doc = assess(envelope())
        self.assertEqual(doc["decision"], broker.GRANT)
        self.assertEqual(only_call(doc)["decision"], broker.GRANT)
        self.assertEqual(only_call(doc)["reasons"], [])

    def test_wildcard_subdomain_grants(self):
        doc = assess(envelope(calls=[call(url="https://api.docs.example.org/x")]))
        self.assertEqual(only_call(doc)["decision"], broker.GRANT)

    def test_wildcard_does_not_match_apex(self):
        doc = assess(envelope(calls=[call(url="https://docs.example.org/x")]))
        self.assertEqual(only_call(doc)["decision"], broker.REFUSE)
        self.assertIn("HOST_NOT_ALLOWED", only_call(doc)["reasons"])

    def test_wildcard_requires_a_label(self):
        doc = assess(envelope(calls=[call(url="https://.docs.example.org/x")]))
        self.assertEqual(only_call(doc)["decision"], broker.REFUSE)

    def test_unlisted_host_is_refused(self):
        doc = assess(envelope(calls=[call(url="https://evil.test/a")]))
        self.assertEqual(doc["decision"], broker.REFUSE)
        self.assertEqual(only_call(doc)["reasons"], ["HOST_NOT_ALLOWED"])

    def test_localhost_is_always_blocked(self):
        pol = policy(allowed_hosts=["localhost", "*.localhost"], allow_ip_literals=True)
        doc = assess(envelope(pol_over={"allowed_hosts": pol["allowed_hosts"],
                                       "allow_ip_literals": True},
                              calls=[call(url="https://localhost/a")]))
        self.assertEqual(only_call(doc)["decision"], broker.REFUSE)
        self.assertIn("HOST_ALWAYS_BLOCKED", only_call(doc)["reasons"])

    def test_internal_suffixes_are_always_blocked(self):
        for host in ("intranet.local", "api.internal", "hidden.onion", "box.home.arpa"):
            doc = assess(envelope(pol_over={"allowed_hosts": ["intranet.local", "api.internal",
                                                              "hidden.onion", "box.home.arpa"]},
                                  calls=[call(url="https://%s/a" % host)]))
            self.assertEqual(only_call(doc)["decision"], broker.REFUSE)
            self.assertIn("HOST_ALWAYS_BLOCKED", only_call(doc)["reasons"])

    def test_policy_blocked_suffix_is_applied(self):
        doc = assess(envelope(pol_over={"allowed_hosts": ["payroll.corp.example"]},
                              calls=[call(url="https://payroll.corp.example/a")]))
        self.assertEqual(only_call(doc)["decision"], broker.REFUSE)
        self.assertIn("HOST_BLOCKED_SUFFIX", only_call(doc)["reasons"])

    def test_scheme_must_be_permitted(self):
        doc = assess(envelope(pol_over={"schemes": ["https"], "allowed_ports": [443, 80]},
                              calls=[call(url="http://example.org/a")]))
        self.assertEqual(only_call(doc)["decision"], broker.REFUSE)
        self.assertIn("SCHEME_NOT_PERMITTED", only_call(doc)["reasons"])

    def test_http_scheme_granted_when_permitted(self):
        doc = assess(envelope(pol_over={"schemes": ["http", "https"], "allowed_ports": [443, 80]},
                              calls=[call(url="http://example.org/a")]))
        self.assertEqual(only_call(doc)["decision"], broker.GRANT)

    def test_port_must_be_permitted(self):
        doc = assess(envelope(calls=[call(url="https://example.org:8443/a")]))
        self.assertEqual(only_call(doc)["decision"], broker.REFUSE)
        self.assertEqual(only_call(doc)["reasons"], ["PORT_NOT_ALLOWED"])

    def test_ip_literal_refused_by_default(self):
        doc = assess(envelope(calls=[call(url="https://%s/a" % LOOPBACK)]))
        self.assertEqual(only_call(doc)["decision"], broker.REFUSE)
        self.assertEqual(only_call(doc)["reasons"],
                         ["HOST_LITERAL_BLOCKED", "HOST_LITERAL_NOT_ALLOWED"])
        self.assertIsNone(only_call(doc)["canonical"])

    def test_public_ip_literal_still_needs_explicit_permission(self):
        doc = assess(envelope(calls=[call(url="https://%s/a" % PUBLIC)]))
        self.assertEqual(only_call(doc)["decision"], broker.REFUSE)
        self.assertEqual(only_call(doc)["reasons"], ["HOST_LITERAL_NOT_ALLOWED"])

    def test_public_ip_literal_granted_when_allowed(self):
        doc = assess(envelope(pol_over={"allow_ip_literals": True},
                              calls=[call(url="https://%s/a" % PUBLIC)]))
        self.assertEqual(only_call(doc)["decision"], broker.GRANT)

    def test_private_ip_literal_blocked(self):
        for raw in ("https://127.0.0.1/a", "https://10.0.0.5/a", "https://169.254.169.254/x",
                    "https://192.168.1.9/x", "https://172.16.0.1/x", "https://0.0.0.0/x",
                    "https://[::1]/x", "https://[fc00::1]/x", "https://[fe80::1]/x"):
            doc = assess(envelope(pol_over={"allow_ip_literals": True},
                                  calls=[call(url=raw)]))
            self.assertEqual(only_call(doc)["decision"], broker.REFUSE, raw)
            self.assertIn("HOST_LITERAL_BLOCKED", only_call(doc)["reasons"], raw)

    def test_policy_extra_blocked_cidr(self):
        doc = assess(envelope(pol_over={"allow_ip_literals": True},
                              calls=[call(url="https://192.168.100.7/x")]))
        self.assertEqual(only_call(doc)["decision"], broker.REFUSE)
        self.assertIn("HOST_LITERAL_BLOCKED", only_call(doc)["reasons"])

    def test_refused_call_hides_canonical_but_keeps_url_digest(self):
        doc = assess(envelope(calls=[call(url="https://evil.test/a")]))
        self.assertIsNone(only_call(doc)["canonical"])
        self.assertEqual(only_call(doc)["url_sha256"], sha("https://evil.test/a"))

    def test_tool_must_be_admitted(self):
        doc = assess(envelope(calls=[call(tool="F99")]))
        self.assertEqual(only_call(doc)["decision"], broker.REFUSE)
        self.assertEqual(only_call(doc)["reasons"], ["TOOL_NOT_ADMITTED"])

    def test_tool_must_be_permitted_by_policy(self):
        doc = assess(envelope(calls=[call(tool="F15")]))
        self.assertEqual(only_call(doc)["decision"], broker.REFUSE)
        self.assertEqual(only_call(doc)["reasons"], ["TOOL_NOT_PERMITTED"])

    def test_all_permitted_tools_grant(self):
        doc = assess(envelope(pol_over={"tools": ["F06", "F07", "F15"]},
                              calls=[call(call_id="c1", tool="F06"),
                                     call(call_id="c2", tool="F07"),
                                     call(call_id="c3", tool="F15")]))
        self.assertEqual(doc["decision"], broker.GRANT)
        self.assertEqual([row["tool"] for row in doc["calls"]], ["F06", "F07", "F15"])


class ResolutionEvidenceTests(unittest.TestCase):
    def test_absent_evidence_is_unknown(self):
        doc = assess(envelope(calls=[call(ev=None)]))
        self.assertEqual(doc["decision"], broker.UNKNOWN)
        self.assertEqual(only_call(doc)["reasons"], ["RESOLUTION_EVIDENCE_ABSENT"])
        self.assertEqual(only_call(doc)["evidence"]["state"], "ABSENT")

    def test_empty_evidence_list_is_unknown(self):
        doc = assess(envelope(calls=[call(ev=evidence(addresses=()))]))
        self.assertEqual(only_call(doc)["decision"], broker.UNKNOWN)
        self.assertEqual(only_call(doc)["reasons"], ["RESOLUTION_EVIDENCE_ABSENT"])

    def test_public_evidence_grants(self):
        doc = assess(envelope(calls=[call(ev=evidence(addresses=(PUBLIC, PUBLIC_B)))]))
        self.assertEqual(doc["decision"], broker.GRANT)
        self.assertEqual(only_call(doc)["evidence"]["state"], "OK")
        self.assertEqual(only_call(doc)["evidence"]["addresses"], [PUBLIC, PUBLIC_B])

    def test_public_ipv6_evidence_grants(self):
        doc = assess(envelope(calls=[call(ev=evidence(addresses=(PUBLIC_V6,)))]))
        self.assertEqual(only_call(doc)["decision"], broker.GRANT)

    def test_private_evidence_is_refused(self):
        for literal in (PRIVATE, LOOPBACK, "169.254.169.254", "100.64.0.1", "224.0.0.1",
                        "255.255.255.255", LOCAL_V6, "fc00::1", "fe80::1", "ff02::1",
                        "::", "::ffff:a00:1", "64:ff9b::a00:1", "2001:db8::1"):
            doc = assess(envelope(calls=[call(ev=evidence(addresses=(literal,)))]))
            self.assertEqual(only_call(doc)["decision"], broker.REFUSE, literal)
            self.assertIn("RESOLUTION_EVIDENCE_BLOCKED", only_call(doc)["reasons"], literal)

    def test_non_canonical_evidence_form_is_invalid_not_repaired(self):
        for literal in ("::ffff:10.0.0.1", "64:ff9b::10.0.0.1", "0:0:0:0:0:0:0:1"):
            doc = assess(envelope(calls=[call(ev=evidence(addresses=(literal,)))]))
            self.assertEqual(only_call(doc)["decision"], broker.REFUSE, literal)
            self.assertEqual(only_call(doc)["reasons"], ["RESOLUTION_EVIDENCE_INVALID"], literal)

    def test_one_blocked_address_refuses_the_call(self):
        doc = assess(envelope(calls=[call(ev=evidence(addresses=(PUBLIC, PRIVATE)))]))
        self.assertEqual(only_call(doc)["decision"], broker.REFUSE)
        self.assertEqual(only_call(doc)["reasons"], ["RESOLUTION_EVIDENCE_BLOCKED"])

    def test_stale_evidence_is_unknown(self):
        doc = assess(envelope(calls=[call(ev=evidence(observed=NOW - MAX_AGE - 1))]))
        self.assertEqual(only_call(doc)["decision"], broker.UNKNOWN)
        self.assertEqual(only_call(doc)["reasons"], ["RESOLUTION_EVIDENCE_STALE"])

    def test_evidence_at_the_freshness_boundary_grants(self):
        doc = assess(envelope(calls=[call(ev=evidence(observed=NOW - MAX_AGE))]))
        self.assertEqual(only_call(doc)["decision"], broker.GRANT)

    def test_future_dated_evidence_is_unknown(self):
        doc = assess(envelope(calls=[call(ev=evidence(observed=NOW + 1))]))
        self.assertEqual(only_call(doc)["decision"], broker.UNKNOWN)
        self.assertEqual(only_call(doc)["reasons"], ["RESOLUTION_EVIDENCE_STALE"])

    def test_malformed_evidence_address_is_refused(self):
        for literal in ("999.1.1.1", "0177.0.0.1", "0x7f000001", "2130706433", "example.org",
                        "0:0:0:0:0:0:0:1", "", " 93.184.216.34"):
            doc = assess(envelope(calls=[call(ev=evidence(addresses=(literal,)))]))
            self.assertEqual(only_call(doc)["decision"], broker.REFUSE, literal)
            self.assertEqual(only_call(doc)["reasons"], ["RESOLUTION_EVIDENCE_INVALID"], literal)

    def test_non_string_evidence_address_is_refused(self):
        doc = assess(envelope(calls=[call(ev=evidence(addresses=(1234,)))]))
        self.assertEqual(only_call(doc)["reasons"], ["RESOLUTION_EVIDENCE_INVALID"])

    def test_duplicate_evidence_addresses_are_refused(self):
        doc = assess(envelope(calls=[call(ev=evidence(addresses=(PUBLIC, PUBLIC)))]))
        self.assertEqual(only_call(doc)["reasons"], ["RESOLUTION_EVIDENCE_INVALID"])

    def test_too_many_evidence_addresses_are_refused(self):
        addresses = tuple("93.184.216.%d" % (10 + index) for index in range(17))
        doc = assess(envelope(calls=[call(ev=evidence(addresses=addresses))]))
        self.assertEqual(only_call(doc)["reasons"], ["RESOLUTION_EVIDENCE_INVALID"])

    def test_bad_evidence_receipt_is_refused(self):
        doc = assess(envelope(calls=[call(ev=evidence(receipt=None))]))
        self.assertEqual(only_call(doc)["decision"], broker.GRANT)
        bad = evidence()
        bad["receipt_sha256"] = sha("r").upper()
        doc = assess(envelope(calls=[call(ev=bad)]))
        self.assertEqual(only_call(doc)["reasons"], ["RESOLUTION_EVIDENCE_INVALID"])

    def test_missing_evidence_field_is_refused(self):
        bad = evidence()
        del bad["receipt_sha256"]
        doc = assess(envelope(calls=[call(ev=bad)]))
        self.assertEqual(only_call(doc)["reasons"], ["EVIDENCE_FIELDS_MISSING"])

    def test_unexpected_evidence_field_is_refused(self):
        bad = evidence()
        bad["source"] = "dns"
        doc = assess(envelope(calls=[call(ev=bad)]))
        self.assertEqual(only_call(doc)["reasons"], ["EVIDENCE_FIELDS_UNEXPECTED"])

    def test_evidence_is_echoed_with_receipt_digest(self):
        doc = assess(envelope(calls=[call(ev=evidence(receipt="r-7"))]))
        self.assertEqual(only_call(doc)["evidence"]["receipt_sha256"], sha("r-7"))
        self.assertEqual(only_call(doc)["evidence"]["state"], "OK")

    def test_absent_evidence_keeps_unknown_receipt(self):
        doc = assess(envelope(calls=[call(ev=None)]))
        self.assertEqual(only_call(doc)["evidence"]["receipt_sha256"], broker.UNKNOWN)


class PinAndScopeTests(unittest.TestCase):
    def test_valid_pin_grants(self):
        doc = assess(envelope())
        self.assertEqual(doc["decision"], broker.GRANT)
        self.assertEqual(doc["reasons"], [])

    def test_pin_digest_mismatch_is_refused(self):
        doc = assess(envelope(pin_over={"sha256": sha("other-policy")}))
        self.assertEqual(doc["decision"], broker.REFUSE)
        self.assertEqual(doc["reasons"], ["PIN_DIGEST_MISMATCH"])

    def test_pin_revision_mismatch_is_refused(self):
        doc = assess(envelope(pin_over={"revision": 2}))
        self.assertEqual(doc["decision"], broker.REFUSE)
        self.assertEqual(doc["reasons"], ["PIN_REVISION_MISMATCH"])

    def test_stale_pin_is_refused(self):
        doc = assess(envelope(pin_over={"observed_at_epoch": NOW - MAX_AGE - 1}))
        self.assertEqual(doc["decision"], broker.REFUSE)
        self.assertEqual(doc["reasons"], ["STALE_SHA_PIN"])

    def test_pin_at_freshness_boundary_grants(self):
        doc = assess(envelope(pin_over={"observed_at_epoch": NOW - MAX_AGE}))
        self.assertEqual(doc["decision"], broker.GRANT)

    def test_future_dated_pin_is_refused(self):
        doc = assess(envelope(pin_over={"observed_at_epoch": NOW + 1}))
        self.assertEqual(doc["decision"], broker.REFUSE)
        self.assertEqual(doc["reasons"], ["PIN_FROM_FUTURE"])

    def test_pin_at_now_grants(self):
        doc = assess(envelope(pin_over={"observed_at_epoch": NOW}))
        self.assertEqual(doc["decision"], broker.GRANT)

    def test_project_scope_mismatch_is_refused(self):
        doc = assess(envelope(req_over={"project": "quant-trade"}))
        self.assertEqual(doc["decision"], broker.REFUSE)
        self.assertEqual(doc["reasons"], ["PROJECT_SCOPE_MISMATCH"])
        self.assertEqual(doc["project"], "quant-trade")

    def test_second_admitted_project_grants(self):
        doc = assess(envelope(pol_over={"projects": ["jarvis", "ops"]},
                              req_over={"project": "ops"}))
        self.assertEqual(doc["decision"], broker.GRANT)

    def test_tampered_policy_is_refused(self):
        env = envelope()
        env["policy"]["allowed_hosts"].append("evil.test")
        doc = assess(env)
        self.assertEqual(doc["decision"], broker.REFUSE)
        self.assertEqual(doc["reasons"], ["POLICY_DIGEST_MISMATCH"])

    def test_missing_pin_field_is_refused(self):
        env = envelope()
        del env["request"]["pin"]["sha256"]
        doc = assess(env)
        self.assertEqual(refused_code(doc), "PIN_FIELDS_MISSING")

    def test_unexpected_pin_field_is_refused(self):
        env = envelope()
        env["request"]["pin"]["note"] = "old"
        doc = assess(env)
        self.assertEqual(refused_code(doc), "PIN_FIELDS_UNEXPECTED")

    def test_envelope_refusal_refuses_every_call(self):
        doc = assess(envelope(pin_over={"revision": 2},
                              calls=[call(call_id="c1"), call(call_id="c2")]))
        self.assertEqual(doc["decision"], broker.REFUSE)
        self.assertEqual([row["decision"] for row in doc["calls"]],
                         [broker.REFUSE, broker.REFUSE])
        self.assertEqual(only_call(doc, 1)["reasons"], ["PIN_REVISION_MISMATCH"])

    def test_several_envelope_level_reasons_are_reported_together(self):
        doc = assess(envelope(req_over={"project": "other"},
                              pin_over={"revision": 2, "sha256": sha("x")}))
        self.assertEqual(doc["reasons"],
                         ["PIN_DIGEST_MISMATCH", "PIN_REVISION_MISMATCH",
                          "PROJECT_SCOPE_MISMATCH"])


class MalformedFailClosedTests(unittest.TestCase):
    def test_empty_envelope(self):
        self.assertEqual(refused_code(assess({})), "INPUT_MALFORMED")

    def test_non_dict_envelope(self):
        for value in (None, [], "envelope", 5):
            self.assertEqual(assess(value)["decision"], broker.REFUSE)
            self.assertEqual(refused_code(assess(value)), "INPUT_MALFORMED")

    def test_unexpected_envelope_key(self):
        env = envelope()
        env["audit"] = {}
        self.assertEqual(refused_code(assess(env)), "INPUT_MALFORMED")

    def test_missing_envelope_key(self):
        env = envelope()
        del env["policy"]
        self.assertEqual(refused_code(assess(env)), "INPUT_MALFORMED")

    def test_request_missing_field(self):
        env = envelope()
        del env["request"]["now_epoch"]
        self.assertEqual(refused_code(assess(env)), "REQUEST_FIELDS_MISSING")

    def test_request_unexpected_field(self):
        env = envelope()
        env["request"]["retry"] = 3
        self.assertEqual(refused_code(assess(env)), "REQUEST_FIELDS_UNEXPECTED")

    def test_request_wrong_schema(self):
        doc = assess(envelope(req_over={"schema": "OTHER/1"}))
        self.assertEqual(refused_code(doc), "REQUEST_SHAPE_INVALID")

    def test_request_non_dict(self):
        env = envelope()
        env["request"] = []
        self.assertEqual(refused_code(assess(env)), "REQUEST_SHAPE_INVALID")

    def test_bad_project_id(self):
        for project in ("", "JARVIS", "jar vis", "1jarvis", "x" * 33):
            doc = assess(envelope(req_over={"project": project}))
            self.assertEqual(refused_code(doc), "REQUEST_SHAPE_INVALID", project)

    def test_bad_now_epoch(self):
        doc = assess(envelope(req_over={"now_epoch": True}))
        self.assertEqual(refused_code(doc), "REQUEST_SHAPE_INVALID")

    def test_call_missing_field(self):
        env = envelope(calls=[{"id": "c1", "tool": "F07", "url": "https://example.org/"}])
        self.assertEqual(refused_code(assess(env)), "CALL_FIELDS_MISSING")

    def test_call_unexpected_field(self):
        row = call()
        row["timeout"] = 5
        self.assertEqual(refused_code(assess(envelope(calls=[row]))), "CALL_FIELDS_UNEXPECTED")

    def test_call_non_dict(self):
        self.assertEqual(refused_code(assess(envelope(calls=["c1"]))), "CALL_SHAPE_INVALID")

    def test_call_id_not_distinct(self):
        env = assess(envelope(calls=[call(call_id="c1"), call(call_id="c1")]))
        self.assertEqual(refused_code(env), "CALL_ID_NOT_DISTINCT")

    def test_call_id_shape(self):
        for call_id in ("C1", "1c", "c 1", "c" * 33, ""):
            self.assertEqual(refused_code(assess(envelope(calls=[call(call_id=call_id)]))),
                             "CALL_SHAPE_INVALID", call_id)

    def test_call_url_not_text(self):
        self.assertEqual(refused_code(assess(envelope(calls=[call(url=None)]))), "URL_NOT_TEXT")

    def test_policy_missing_field(self):
        env = envelope()
        del env["policy"]["allowed_ports"]
        self.assertEqual(refused_code(assess(env)), "POLICY_FIELDS_MISSING")

    def test_policy_unexpected_field(self):
        env = envelope()
        env["policy"]["proxy"] = "http://proxy.test"
        self.assertEqual(refused_code(assess(env)), "POLICY_FIELDS_UNEXPECTED")

    def test_policy_wrong_schema(self):
        self.assertEqual(refused_code(assess(envelope(pol_over={"schema": "OTHER/1"}))),
                         "POLICY_SHAPE_INVALID")

    def test_policy_empty_allowlist(self):
        self.assertEqual(refused_code(assess(envelope(pol_over={"allowed_hosts": []}))),
                         "POLICY_ALLOWLIST_EMPTY")

    def test_policy_empty_schemes_tools_and_ports(self):
        for field in ("schemes", "tools", "allowed_ports", "projects"):
            env = envelope(pol_over={field: []})
            self.assertEqual(refused_code(assess(env)), "POLICY_SHAPE_INVALID", field)

    def test_policy_tool_outside_catalogue(self):
        self.assertEqual(refused_code(assess(envelope(pol_over={"tools": ["F99"]}))),
                         "POLICY_SHAPE_INVALID")

    def test_policy_bad_cidr(self):
        self.assertEqual(refused_code(assess(envelope(pol_over={"blocked_cidrs": ["10.0.0.0/99"]}))),
                         "POLICY_SHAPE_INVALID")

    def test_policy_non_strict_cidr(self):
        self.assertEqual(refused_code(assess(envelope(pol_over={"blocked_cidrs": ["10.0.0.1/8"]}))),
                         "POLICY_SHAPE_INVALID")

    def test_policy_bad_host_pattern(self):
        for pattern in ("*.", "Example.org", "*.Example.org", "exa mple.org", "a_b.org"):
            doc = assess(envelope(pol_over={"allowed_hosts": [pattern]}))
            self.assertEqual(refused_code(doc), "POLICY_SHAPE_INVALID", pattern)

    def test_policy_bad_suffix(self):
        self.assertEqual(refused_code(assess(envelope(pol_over={"blocked_host_suffixes": ["corp"]}))),
                         "POLICY_SHAPE_INVALID")

    def test_policy_bad_manifest_digest(self):
        env = envelope()
        env["policy"]["manifest_sha256"] = "ZZ" + env["policy"]["manifest_sha256"][2:]
        self.assertEqual(refused_code(assess(env)), "POLICY_SHAPE_INVALID")

    def test_policy_bad_max_age(self):
        self.assertEqual(refused_code(assess(envelope(pol_over={"max_age_seconds": 0}))),
                         "POLICY_SHAPE_INVALID")

    def test_policy_bad_allow_ip_literals(self):
        self.assertEqual(refused_code(assess(envelope(pol_over={"allow_ip_literals": 1}))),
                         "POLICY_SHAPE_INVALID")

    def test_parse_envelope_raises_on_malformed_shape(self):
        with self.assertRaises(broker.Refusal) as caught:
            broker.parse_envelope({"request": {}})
        self.assertEqual(str(caught.exception), "INPUT_MALFORMED")
        env = envelope()
        request, pol = broker.parse_envelope(env)
        self.assertIs(request, env["request"])
        self.assertIs(pol, env["policy"])

    def test_refused_document_keeps_limits_and_schema(self):
        doc = assess({})
        self.assertEqual(doc["schema"], broker.OUTPUT)
        self.assertEqual(doc["limits"], DEFAULT_LIMITS)
        self.assertEqual(doc["provenance"]["policy_manifest_sha256"], broker.UNKNOWN)


class EmptyAndBoundaryInputTests(unittest.TestCase):
    def test_empty_url_string_in_call(self):
        doc = assess(envelope(calls=[call(url="")]))
        self.assertEqual(only_call(doc)["reasons"], ["URL_EMPTY"])
        self.assertEqual(doc["decision"], broker.REFUSE)

    def test_absent_evidence_with_refused_url_still_refuses(self):
        doc = assess(envelope(calls=[call(url="https://evil.test/a", ev=None)]))
        self.assertEqual(doc["decision"], broker.REFUSE)
        self.assertEqual(only_call(doc)["decision"], broker.REFUSE)

    def test_epoch_zero_is_a_valid_clock(self):
        env = envelope(pin_over={"observed_at_epoch": 0}, req_over={"now_epoch": 0},
                       calls=[call(ev=evidence(observed=0))])
        self.assertEqual(assess(env)["decision"], broker.GRANT)

    def test_single_call_batch_is_the_minimal_batch(self):
        doc = assess(envelope())
        self.assertEqual(len(doc["calls"]), 1)

    def test_maximum_batch_size_grants(self):
        calls = [call(call_id="c%d" % index,
                      url="https://example.org/a%d" % index) for index in range(broker.MAX_CALLS)]
        doc = assess(envelope(calls=calls))
        self.assertEqual(len(doc["calls"]), broker.MAX_CALLS)
        self.assertEqual(doc["decision"], broker.GRANT)

    def test_over_sized_batch_is_refused(self):
        calls = [call(call_id="c%d" % index) for index in range(broker.MAX_CALLS + 1)]
        self.assertEqual(refused_code(assess(envelope(calls=calls))), "REQUEST_TOO_MANY_CALLS")

    def test_empty_calls_is_refused(self):
        self.assertEqual(refused_code(assess(envelope(calls=[]))), "REQUEST_CALLS_EMPTY")

    def test_unknown_verdict_never_becomes_grant(self):
        doc = assess(envelope(calls=[call(ev=None)]))
        self.assertNotEqual(doc["decision"], broker.GRANT)


class ProvenanceAndDeterminismTests(unittest.TestCase):
    def test_provenance_digests_are_explicit_and_reproducible(self):
        env = envelope()
        doc = assess(env)
        self.assertEqual(doc["provenance"]["envelope_sha256"], broker.digest_value(env))
        self.assertEqual(doc["provenance"]["request_sha256"],
                         broker.digest_value(env["request"]))
        self.assertEqual(doc["provenance"]["policy_sha256"], broker.digest_value(env["policy"]))
        self.assertEqual(doc["provenance"]["policy_manifest_sha256"],
                         env["policy"]["manifest_sha256"])
        self.assertEqual(doc["provenance"]["policy_revision"], 3)
        self.assertEqual(doc["provenance"]["pin"]["sha256"], env["request"]["pin"]["sha256"])
        self.assertEqual(doc["provenance"]["pin"]["observed_at_epoch"], NOW - 60)

    def test_call_carries_url_and_receipt_digests(self):
        doc = assess(envelope(calls=[call(ev=evidence(receipt="r-3"))]))
        self.assertEqual(only_call(doc)["url_sha256"], sha("https://example.org/docs/a?x=1"))
        self.assertEqual(only_call(doc)["evidence"]["receipt_sha256"], sha("r-3"))

    def test_repeated_assessment_is_byte_identical(self):
        env = envelope()
        first = broker.canonical(assess(env))
        second = broker.canonical(assess(env))
        self.assertEqual(first, second)

    def test_manifest_digest_ignores_the_manifest_field(self):
        pol = policy()
        self.assertEqual(broker.manifest_digest(pol), pol["manifest_sha256"])
        self.assertEqual(broker.manifest_digest({k: v for k, v in pol.items()
                                                 if k != "manifest_sha256"}),
                         pol["manifest_sha256"])

    def test_reasons_are_sorted_and_unique(self):
        doc = assess(envelope(pol_over={"allow_ip_literals": True},
                              calls=[call(url="https://127.0.0.1:9/", ev=None)]))
        reasons = only_call(doc)["reasons"]
        self.assertEqual(reasons, sorted(set(reasons)))
        self.assertIn("HOST_LITERAL_BLOCKED", reasons)
        self.assertIn("PORT_NOT_ALLOWED", reasons)
        self.assertIn("RESOLUTION_EVIDENCE_ABSENT", reasons)

    def test_batch_decision_is_the_worst_verdict(self):
        cases = [([broker.GRANT, broker.UNKNOWN], broker.UNKNOWN),
                 ([broker.GRANT, broker.REFUSE], broker.REFUSE),
                 ([broker.UNKNOWN, broker.REFUSE], broker.REFUSE),
                 ([broker.GRANT, broker.GRANT], broker.GRANT)]
        for decisions, expected in cases:
            self.assertEqual(broker.worst(*decisions), expected)

    def test_call_order_is_preserved(self):
        calls = [call(call_id="c%d" % index,
                      url="https://example.org/a%d" % index) for index in range(3)]
        doc = assess(envelope(calls=calls))
        self.assertEqual([row["id"] for row in doc["calls"]], ["c0", "c1", "c2"])

    def test_limits_are_stated_in_every_document(self):
        self.assertEqual(assess(envelope())["limits"], DEFAULT_LIMITS)
        self.assertEqual(assess({})["limits"], DEFAULT_LIMITS)
        self.assertEqual(len(DEFAULT_LIMITS), 5)

    def test_output_document_is_json_serializable(self):
        doc = assess(envelope())
        self.assertEqual(json.loads(json.dumps(doc, sort_keys=True))["schema"], broker.OUTPUT)


class CommandLineTests(unittest.TestCase):
    def run_main(self, payload):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = broker.main([], source=io.BytesIO(payload))
        return code, out.getvalue(), err.getvalue()

    def test_grant_exit_code_is_zero(self):
        code, out, _ = self.run_main(json.dumps(envelope()).encode("utf-8"))
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["decision"], broker.GRANT)

    def test_unknown_exit_code_is_three(self):
        payload = json.dumps(envelope(calls=[call(ev=None)]))
        code, out, _ = self.run_main(payload.encode("utf-8"))
        self.assertEqual(code, 3)
        self.assertEqual(json.loads(out)["decision"], broker.UNKNOWN)

    def test_refusal_exit_code_is_two(self):
        payload = json.dumps(envelope(req_over={"project": "other"}))
        code, out, _ = self.run_main(payload.encode("utf-8"))
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["decision"], broker.REFUSE)

    def test_output_is_deterministic_canonical_json(self):
        payload = json.dumps(envelope()).encode("utf-8")
        _, first, _ = self.run_main(payload)
        _, second, _ = self.run_main(payload)
        self.assertEqual(first, second)
        self.assertEqual(first, broker.canonical(assess(envelope())) + "\n")

    def test_undecodable_input_is_refused(self):
        code, out, _ = self.run_main(b"\xff\xfe not json")
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["reasons"], ["INPUT_UNDECODABLE"])

    def test_empty_input_is_refused(self):
        code, out, _ = self.run_main(b"")
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["decision"], broker.REFUSE)

    def test_trailing_garbage_is_refused(self):
        code, out, _ = self.run_main(b'{"request": {}} trailing')
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["reasons"], ["INPUT_UNDECODABLE"])

    def test_non_object_json_is_refused(self):
        code, out, _ = self.run_main(b"[1, 2, 3]")
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["reasons"], ["INPUT_MALFORMED"])

    def test_oversized_input_is_refused(self):
        payload = b"{" + b"a" * (broker.MAX_ENVELOPE + 1) + b"}"
        code, out, _ = self.run_main(payload)
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["reasons"], ["INPUT_TOO_LARGE"])

    def test_size_boundary_is_accepted(self):
        payload = b"[" + b" " * (broker.MAX_ENVELOPE - 2) + b"]"
        self.assertEqual(len(payload), broker.MAX_ENVELOPE)
        code, out, _ = self.run_main(payload)
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["reasons"], ["INPUT_MALFORMED"])

    def test_one_byte_over_the_size_limit_is_refused(self):
        payload = b"[" + b" " * (broker.MAX_ENVELOPE - 1) + b"]"
        self.assertEqual(len(payload), broker.MAX_ENVELOPE + 1)
        code, out, _ = self.run_main(payload)
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["reasons"], ["INPUT_TOO_LARGE"])

    def test_unknown_flag_exits(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
            broker.main(["--deploy"])
        self.assertEqual(caught.exception.code, 2)

    def test_manifest_digest_helper_is_stable(self):
        self.assertEqual(broker.manifest_digest(policy()), policy()["manifest_sha256"])


class NoNetworkNoSideEffectTests(unittest.TestCase):
    MODULE_SOURCE = pathlib.Path(
        sys_path_root, "v28_w1_tool_broker.py").read_text(encoding="utf-8")

    def module_tree(self):
        return ast.parse(self.MODULE_SOURCE)

    def test_module_imports_are_declared_stdlib_only(self):
        modules = set()
        for node in ast.walk(self.module_tree()):
            if isinstance(node, ast.Import):
                modules.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                modules.add(node.module)
        self.assertEqual(modules, {"__future__", "argparse", "hashlib", "ipaddress",
                                   "json", "re", "sys", "urllib.parse"})

    def test_module_has_no_io_primitive(self):
        forbidden = {"open", "exec", "eval", "compile", "__import__", "input", "breakpoint"}
        called = {node.func.id for node in ast.walk(self.module_tree())
                  if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
        self.assertEqual(called & forbidden, set())

    def test_urllib_parse_is_used_for_parsing_only(self):
        used = {node.attr for node in ast.walk(self.module_tree())
                if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Attribute)
                and node.value.attr == "parse"}
        self.assertEqual(used, {"urlsplit"})

    def test_assessment_makes_no_network_call(self):
        with patch.object(socket, "getaddrinfo", side_effect=AssertionError("resolution")), \
                patch.object(socket, "socket", side_effect=AssertionError("socket")), \
                patch.object(socket, "create_connection",
                             side_effect=AssertionError("connection")), \
                patch.object(urllib.request, "urlopen",
                             side_effect=AssertionError("fetch")):
            doc = assess(envelope())
        self.assertEqual(doc["decision"], broker.GRANT)

    def test_assessment_and_cli_open_no_file(self):
        with patch("builtins.open", side_effect=AssertionError("file access")):
            doc = assess(envelope())
            out = io.StringIO()
            with redirect_stdout(out):
                code = broker.main([], source=io.BytesIO(json.dumps(envelope()).encode()))
        self.assertEqual(doc["decision"], broker.GRANT)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.getvalue())["decision"], broker.GRANT)

    def test_module_mutates_no_input_object(self):
        env = envelope()
        before = json.dumps(env, sort_keys=True)
        assess(env)
        self.assertEqual(json.dumps(env, sort_keys=True), before)

    def test_ip_literals_are_parsed_without_resolution(self):
        self.assertEqual(str(ipaddress.ip_address(PUBLIC)), PUBLIC)
        self.assertRaises(broker.Refusal, broker.canonicalize_url, "https://0x7f000001/")


if __name__ == "__main__":
    unittest.main()
