"""F23 egress / root-boundary tests: nominal, boundary, adversarial, fail-closed.

Local-only: pure policy evaluation plus real symlinks inside a scratch temp
directory for OS-level symlink evidence. No sockets, no binding, no network,
no production paths. Zero skipped tests.
"""
from __future__ import annotations

import os
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_f23_egress_root_boundary as eb  # noqa: E402

RESOLVER_OK = {"api.permitted.example": ["93.184.216.34"]}.get


def resolver_for(table):
    def resolve(host):
        if host not in table:
            raise LookupError("unknown host")
        return table[host]
    return resolve


class EgressNominalTests(unittest.TestCase):
    def setUp(self):
        self.policy = eb.EgressPolicy(
            allowed_hosts=("api.permitted.example", "203.0.113.7"))

    def test_allowlist_host_with_resolver_allowed(self):
        d = self.policy.check_url(
            "https://api.permitted.example/v1/chat", resolver=resolver_for(
                {"api.permitted.example": ["93.184.216.34"]}))
        self.assertTrue(d.allowed, d.reasons)
        self.assertEqual(d.host, "api.permitted.example")

    def test_allowlist_ip_literal_allowed(self):
        d = self.policy.check_url("https://203.0.113.7/api")
        self.assertTrue(d.allowed, d.reasons)

    def test_trailing_dot_and_case_normalized(self):
        d = self.policy.check_url(
            "https://API.Permitted.Example.", resolver=resolver_for(
                {"api.permitted.example": ["93.184.216.34"]}))
        self.assertTrue(d.allowed, d.reasons)

    def test_fragment_with_at_sign_is_not_credentials(self):
        d = self.policy.check_url(
            "https://api.permitted.example/docs#@169.254.169.254",
            resolver=resolver_for({"api.permitted.example": ["93.184.216.34"]}))
        self.assertTrue(d.allowed, d.reasons)
        self.assertEqual(d.host, "api.permitted.example")

    def test_nominal_redirect_chain_allowed(self):
        urls = ["https://api.permitted.example/a",
                "https://203.0.113.7/b"]
        d = self.policy.check_redirect_chain(
            urls, resolver=resolver_for(
                {"api.permitted.example": ["93.184.216.34"]}))
        self.assertTrue(d.allowed, d.reasons)


class EgressMetadataTests(unittest.TestCase):
    def setUp(self):
        self.policy = eb.EgressPolicy(allowed_hosts=("api.permitted.example",))

    def test_metadata_ip_v4_denied(self):
        for url in ("http://169.254.169.254/latest/meta-data/",
                    "https://169.254.169.254/",
                    "https://169.254.170.2/v1/"):
            d = self.policy.check_url(url)
            self.assertFalse(d.allowed, url)
            self.assertIn("METADATA_ENDPOINT", d.reasons)

    def test_metadata_hostnames_denied(self):
        for host in ("metadata", "metadata.google.internal",
                     "metadata.goog", "metadata.oraclecloud.internal"):
            d = self.policy.check_url(
                f"https://{host}/",
                resolver=resolver_for({host: ["10.0.0.5"]}))
            self.assertFalse(d.allowed, host)
            self.assertIn("METADATA_ENDPOINT", d.reasons)

    def test_link_local_range_denied(self):
        for url in ("https://169.254.0.0/", "https://169.254.255.255/"):
            d = self.policy.check_url(url)
            self.assertFalse(d.allowed, url)
            self.assertIn("LINK_LOCAL_FORBIDDEN", d.reasons)

    def test_metadata_never_allowlistable_as_host_entry(self):
        with self.assertRaises(ValueError) as ctx:
            eb.EgressPolicy(allowed_hosts=("169.254.169.254",))
        self.assertIn("METADATA_ALLOWLIST_FORBIDDEN", str(ctx.exception))
        with self.assertRaises(ValueError):
            eb.EgressPolicy(allowed_hosts=("metadata.google.internal",))
        with self.assertRaises(ValueError):
            eb.EgressPolicy(allowed_hosts=("127.0.0.1",))

    def test_loopback_and_alibaba_metadata_denied(self):
        for url, token in (("https://127.0.0.1:8080/", "LOOPBACK_FORBIDDEN"),
                           ("https://[::1]/", "LOOPBACK_FORBIDDEN"),
                           ("https://100.100.100.200/latest/", "ADDRESS_BLOCKED"),
                           ("https://0.0.0.0/", "ADDRESS_BLOCKED")):
            d = self.policy.check_url(url)
            self.assertFalse(d.allowed, url)
            self.assertIn(token, d.reasons)

    def test_ipv6_ec2_metadata_and_link_local_denied(self):
        d = self.policy.check_url("http://[fd00:ec2::254]/latest/")
        self.assertFalse(d.allowed)
        self.assertIn("METADATA_ENDPOINT", d.reasons)
        d = self.policy.check_url("http://[fe80::1]/x")
        self.assertFalse(d.allowed)
        self.assertIn("LINK_LOCAL_FORBIDDEN", d.reasons)

    def test_ipv4_mapped_ipv6_metadata_denied(self):
        for url in ("http://[::ffff:169.254.169.254]/",
                    "http://[::ffff:a9fe:a9fe]/"):
            d = self.policy.check_url(url)
            self.assertFalse(d.allowed, url)
            self.assertIn("METADATA_ENDPOINT", d.reasons)


class EgressAdversarialUrlTests(unittest.TestCase):
    def setUp(self):
        self.policy = eb.EgressPolicy(
            allowed_hosts=("api.permitted.example", "203.0.113.7"))

    def test_userinfo_smuggling_denied(self):
        d = self.policy.check_url("https://169.254.169.254@api.permitted.example/")
        self.assertFalse(d.allowed)
        self.assertIn("URL_CREDENTIALS_FORBIDDEN", d.reasons)

    def test_encoded_ip_forms_denied(self):
        for url in ("http://2852039166/",          # decimal 169.254.169.254
                    "http://0xA9FEA9FE/",          # hex
                    "https://0251.0.0.1/",         # leading-zero octet
                    "https://012.1.1.1/"):
            d = self.policy.check_url(url)
            self.assertFalse(d.allowed, url)
            self.assertIn("ENCODED_IP_FORBIDDEN", d.reasons)

    def test_backslash_and_control_chars_denied(self):
        for url in ("https://api.permitted.example\\@169.254.169.254/",
                    "https://api.permitted.example/\x00evil",
                    "https://api.permitted.example/\r\nX"):
            d = self.policy.check_url(url)
            self.assertFalse(d.allowed, repr(url))
            self.assertIn("URL_INVALID", d.reasons)

    def test_unsupported_schemes_denied(self):
        for url in ("file:///etc/passwd", "gopher://169.254.169.254/",
                    "unix:///var/run/docker.sock", "http://api.permitted.example/",
                    "//api.permitted.example/"):
            d = self.policy.check_url(
                url, resolver=resolver_for(
                    {"api.permitted.example": ["93.184.216.34"]}))
            self.assertFalse(d.allowed, url)
            self.assertIn("URL_SCHEME_UNSUPPORTED", d.reasons)

    def test_http_allowed_only_when_policy_enables_it(self):
        policy = eb.EgressPolicy(allowed_hosts=("api.permitted.example",),
                                 allowed_schemes=("https", "http"))
        d = policy.check_url(
            "http://api.permitted.example/x",
            resolver=resolver_for({"api.permitted.example": ["93.184.216.34"]}))
        self.assertTrue(d.allowed, d.reasons)

    def test_invalid_port_denied(self):
        d = self.policy.check_url("https://203.0.113.7:99999/")
        self.assertFalse(d.allowed)
        self.assertIn("URL_INVALID", d.reasons)

    def test_non_allowlisted_host_denied(self):
        d = self.policy.check_url(
            "https://evil.example/",
            resolver=resolver_for({"evil.example": ["93.184.216.34"]}))
        self.assertFalse(d.allowed)
        self.assertIn("HOST_NOT_ALLOWLISTED", d.reasons)

    def test_fail_closed_on_empty_or_typed_garbage(self):
        for bad in ("", None, 123, b"https://203.0.113.7/"):
            d = self.policy.check_url(bad)
            self.assertFalse(d.allowed, repr(bad))
            self.assertIn("URL_INVALID", d.reasons)

    def test_dns_rebinding_denied(self):
        # Allowlisted name whose answer now points at the metadata endpoint.
        d = self.policy.check_url(
            "https://api.permitted.example/",
            resolver=resolver_for({"api.permitted.example": [
                "93.184.216.34", "169.254.169.254"]}))
        self.assertFalse(d.allowed)
        self.assertIn("RESOLVED_ADDRESS_BLOCKED", d.reasons)

    def test_missing_or_failing_resolver_fails_closed(self):
        d = self.policy.check_url("https://api.permitted.example/")
        self.assertFalse(d.allowed)
        self.assertIn("RESOLVER_MISSING", d.reasons)
        d = self.policy.check_url("https://api.permitted.example/",
                                  resolver=resolver_for({}))
        self.assertFalse(d.allowed)
        self.assertIn("RESOLUTION_FAILED", d.reasons)
        d = self.policy.check_url("https://api.permitted.example/",
                                  resolver=lambda host: [])
        self.assertFalse(d.allowed)
        self.assertIn("RESOLUTION_EMPTY", d.reasons)
        d = self.policy.check_url("https://api.permitted.example/",
                                  resolver=lambda host: ["not-an-ip"])
        self.assertFalse(d.allowed)
        self.assertIn("RESOLUTION_FAILED", d.reasons)

    def test_redirect_chain_poisoned_hop_denied(self):
        urls = ["https://api.permitted.example/start",
                "https://203.0.113.7/ok",
                "http://169.254.169.254/latest/meta-data/"]
        d = self.policy.check_redirect_chain(
            urls, resolver=resolver_for(
                {"api.permitted.example": ["93.184.216.34"]}))
        self.assertFalse(d.allowed)
        self.assertEqual(d.hop, 2)
        self.assertIn("REDIRECT_CHAIN_DENIED", d.reasons)
        self.assertIn("HOP2_METADATA_ENDPOINT", d.reasons)

    def test_malformed_ipv6_literal_denied(self):
        d = self.policy.check_url("https://[::ffff:169.254.169.254:443]//")
        self.assertFalse(d.allowed)
        self.assertTrue(d.reasons)


class RootBoundaryNominalTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="f23-root-")
        self.addCleanup(self._tmp.cleanup)
        self.base = os.path.realpath(self._tmp.name)
        self.root = os.path.join(self.base, "project")
        os.makedirs(os.path.join(self.root, "media"))
        self.boundary = eb.RootBoundary(self.root)
        with open(os.path.join(self.root, "media", "out.png"), "w") as fh:
            fh.write("x")

    def test_relative_inside_allowed(self):
        d = self.boundary.resolve("media/out.png", must_exist=True)
        self.assertTrue(d.allowed, d.reason)
        self.assertTrue(eb.is_within_root(self.boundary.root, d.path))

    def test_absolute_inside_allowed(self):
        d = self.boundary.resolve(os.path.join(self.root, "media"))
        self.assertTrue(d.allowed, d.reason)

    def test_sibling_prefix_not_confused(self):
        self.assertFalse(eb.is_within_root(self.boundary.root,
                                           self.boundary.root + "-evil"))
        d = self.boundary.resolve(
            self.boundary.root + "-evil/secret.txt")
        self.assertFalse(d.allowed)
        self.assertEqual(d.reason, "PATH_OUTSIDE_ROOT")

    def test_media_inside_root_accepted(self):
        d = eb.check_media("media/out.png", self.boundary)
        self.assertTrue(d.allowed, d.reason)


class RootBoundaryAdversarialTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="f23-evil-")
        self.addCleanup(self._tmp.cleanup)
        self.base = os.path.realpath(self._tmp.name)
        self.root = os.path.join(self.base, "projectA")
        self.other = os.path.join(self.base, "projectB")  # third-party root
        os.makedirs(self.root)
        os.makedirs(self.other)
        with open(os.path.join(self.other, "secrets.env"), "w") as fh:
            fh.write("TOKEN=secret\n")
        self.boundary = eb.RootBoundary(self.root)

    def test_traversal_denied_lexically(self):
        for candidate in ("../projectB/secrets.env",
                          "media/../../projectB/secrets.env",
                          "/etc/passwd",
                          os.path.join(self.other, "secrets.env")):
            d = self.boundary.resolve(candidate)
            self.assertFalse(d.allowed, candidate)
            self.assertEqual(d.reason, "PATH_OUTSIDE_ROOT", candidate)

    def test_nul_and_control_paths_denied(self):
        for candidate in ("media\x00.png", "a\nb", ""):
            d = self.boundary.resolve(candidate)
            self.assertFalse(d.allowed, repr(candidate))
            self.assertEqual(d.reason, "PATH_INVALID", repr(candidate))

    def test_real_symlink_to_third_party_root_denied(self):
        link = os.path.join(self.root, "bridge")
        os.symlink(self.other, link)
        d = self.boundary.resolve("bridge/secrets.env")
        self.assertFalse(d.allowed)
        self.assertEqual(d.reason, "SYMLINK_ESCAPE")
        # OS evidence: the escape route really resolves into projectB.
        self.assertTrue(os.path.realpath(link).startswith(self.other))

    def test_real_symlink_into_etc_denied(self):
        link = os.path.join(self.root, "escape")
        os.symlink("/etc/passwd", link)
        d = self.boundary.resolve("escape")
        self.assertFalse(d.allowed)
        self.assertEqual(d.reason, "SYMLINK_ESCAPE")

    def test_nested_symlink_chain_escape_denied(self):
        inside = os.path.join(self.root, "sub")
        os.makedirs(inside)
        hop1 = os.path.join(self.root, "h1")
        hop2 = os.path.join(inside, "h2")
        os.symlink(inside, hop1)
        os.symlink(self.other, hop2)
        d = self.boundary.resolve(os.path.join("h1", "h2", "secrets.env"))
        self.assertFalse(d.allowed)
        self.assertEqual(d.reason, "SYMLINK_ESCAPE")

    def test_dangling_symlink_with_escaping_target_denied(self):
        link = os.path.join(self.root, "dangling")
        os.symlink(os.path.join(self.other, "ghost.txt"), link)
        d = self.boundary.resolve("dangling", must_exist=True)
        self.assertFalse(d.allowed)
        self.assertEqual(d.reason, "SYMLINK_ESCAPE")

    def test_symlink_within_root_allowed(self):
        target = os.path.join(self.root, "real.txt")
        with open(target, "w") as fh:
            fh.write("ok")
        os.symlink("real.txt", os.path.join(self.root, "alias.txt"))
        d = self.boundary.resolve("alias.txt", must_exist=True)
        self.assertTrue(d.allowed, d.reason)
        self.assertEqual(d.path, os.path.realpath(target))

    def test_missing_required_path_reported(self):
        d = self.boundary.resolve("nope.txt", must_exist=True)
        self.assertFalse(d.allowed)
        self.assertEqual(d.reason, "PATH_MISSING")

    def test_media_outside_root_denied(self):
        d = eb.check_media("../projectB/secrets.env", self.boundary)
        self.assertFalse(d.allowed)
        self.assertEqual(d.reason, "MEDIA_OUTSIDE_ROOT")
        link = os.path.join(self.root, "medialink")
        os.symlink(self.other, link)
        d = eb.check_media("medialink/secrets.env", self.boundary)
        self.assertFalse(d.allowed)
        self.assertEqual(d.reason, "MEDIA_OUTSIDE_ROOT")

    def test_invalid_root_rejected(self):
        for bad in ("", None, 42, "relative/path", "a\x00b"):
            with self.assertRaises(ValueError):
                eb.RootBoundary(bad)


class RootBoundarySymlinkDotDotTests(unittest.TestCase):
    """Regression: normpath must not cancel a symlink before '..' applies.

    open(2) resolves "bridge/.." at the *target* of the symlink, so any
    containment that normalizes first lets bridge/../other-root through.
    These cases pin the OS-order audit and raw realpath enforcement.
    """

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="f23-dotdot-")
        self.addCleanup(self._tmp.cleanup)
        self.base = os.path.realpath(self._tmp.name)
        self.root = os.path.join(self.base, "projectA")
        self.other = os.path.join(self.base, "projectB")
        os.makedirs(os.path.join(self.root, "media"))
        os.makedirs(os.path.join(self.root, "sub"))
        os.makedirs(self.other)
        with open(os.path.join(self.other, "secrets.env"), "w") as fh:
            fh.write("TOKEN=secret\n")
        with open(os.path.join(self.root, "media", "out.png"), "w") as fh:
            fh.write("x")
        os.symlink(self.other, os.path.join(self.root, "bridge"))
        os.symlink(os.path.join(self.root, "sub"),
                   os.path.join(self.root, "inlink"))
        # Loop outside the base then back in: ".." from the external hop
        # lands in base, one more ".." plus projectB reaches the third root.
        self.loop = os.path.join(self.base, "elsewhere")
        os.makedirs(self.loop)
        os.symlink(self.loop, os.path.join(self.root, "loop"))
        self.boundary = eb.RootBoundary(self.root)

    def test_lexical_normalization_is_the_bypass_vector(self):
        # Document the trap: normpath keeps bridge/../projectB inside root,
        # the raw OS resolution does not.
        joined = os.path.join(self.root, "bridge/../projectB/secrets.env")
        self.assertTrue(eb.is_within_root(
            self.boundary.root, os.path.normpath(joined)))
        self.assertFalse(eb.is_within_root(
            self.boundary.root, os.path.realpath(joined)))

    def test_relative_symlink_dotdot_escape_denied(self):
        d = self.boundary.resolve("bridge/../projectB/secrets.env")
        self.assertFalse(d.allowed)
        self.assertEqual(d.reason, "SYMLINK_ESCAPE")

    def test_absolute_symlink_dotdot_escape_denied(self):
        candidate = os.path.join(
            self.root, "bridge/../projectB/secrets.env")
        d = self.boundary.resolve(candidate)
        self.assertFalse(d.allowed)
        self.assertEqual(d.reason, "SYMLINK_ESCAPE")

    def test_dotdot_on_escaping_symlink_denied(self):
        # "bridge/.." resolves to the PARENT of projectB (scratch base),
        # not to the project root.
        d = self.boundary.resolve("bridge/..")
        self.assertFalse(d.allowed)
        self.assertEqual(d.reason, "SYMLINK_ESCAPE")
        real = os.path.realpath(os.path.join(self.root, "bridge/.."))
        self.assertFalse(eb.is_within_root(self.boundary.root, real))

    def test_multi_hop_symlink_dotdot_escape_denied(self):
        # normpath keeps this inside the root; OS resolution exits via loop.
        joined = os.path.join(self.root, "loop/../projectB/secrets.env")
        self.assertTrue(eb.is_within_root(
            self.boundary.root, os.path.normpath(joined)))
        d = self.boundary.resolve("loop/../projectB/secrets.env")
        self.assertFalse(d.allowed)
        self.assertEqual(d.reason, "SYMLINK_ESCAPE")

    def test_extra_dotdot_escape_denied_lexically(self):
        # One more ".." exits the root even lexically: fail-closed, cheaper
        # reason token, same denial.
        d = self.boundary.resolve("loop/../../projectB/secrets.env")
        self.assertFalse(d.allowed)
        self.assertEqual(d.reason, "PATH_OUTSIDE_ROOT")

    def test_symlink_dotdot_then_descend_denied(self):
        d = self.boundary.resolve("bridge/../projectB/secrets.env",
                                  must_exist=True)
        self.assertFalse(d.allowed)
        self.assertEqual(d.reason, "SYMLINK_ESCAPE")

    def test_media_via_symlink_dotdot_denied(self):
        d = eb.check_media("bridge/../projectB/secrets.env", self.boundary)
        self.assertFalse(d.allowed)
        self.assertEqual(d.reason, "MEDIA_OUTSIDE_ROOT")

    def test_benign_dotdot_inside_root_still_allowed(self):
        d = self.boundary.resolve("media/../media/out.png", must_exist=True)
        self.assertTrue(d.allowed, d.reason)
        self.assertEqual(d.path, os.path.realpath(
            os.path.join(self.root, "media", "out.png")))

    def test_benign_dotdot_via_internal_symlink_allowed(self):
        d = self.boundary.resolve("inlink/..", must_exist=False)
        self.assertTrue(d.allowed, d.reason)
        self.assertTrue(eb.is_within_root(self.boundary.root, d.path))

    def test_egress_request_with_dotdot_media_text_denied(self):
        # The escape path also must not be disclosed to another client.
        policy = eb.EgressPolicy(allowed_hosts=("203.0.113.7",))
        boundary = self.boundary
        d = eb.evaluate_egress_request(
            "https://203.0.113.7/report", eb.DEST_SAME_CLIENT,
            (eb.Field("changelog", eb.CLASS_PUBLIC, "ok"),),
            "read via " + boundary.root + "/bridge/../projectB/secrets.env",
            policy, boundary)
        # The absolute path itself is outside the root after OS resolution:
        # it must be flagged, not treated as an in-root reference.
        self.assertFalse(d.allowed)
        self.assertTrue(any(f.startswith("ABSOLUTE_PATH_DISCLOSURE")
                            for f in d.reasons), d.reasons)


class DisclosureTests(unittest.TestCase):
    def setUp(self):
        self.fields = (
            eb.Field("owner_email", eb.CLASS_PERSONAL, "owner@example.com"),
            eb.Field("trade_strategy", eb.CLASS_PROFESSIONAL, "entry rules"),
            eb.Field("changelog", eb.CLASS_PUBLIC, "v27 released"),
        )

    def test_owner_local_allows_everything(self):
        report = eb.scan_record(eb.DEST_OWNER_LOCAL, self.fields)
        self.assertTrue(report.ok, report.findings)

    def test_same_client_continuity_keeps_professional_blocks_personal(self):
        report = eb.scan_record(eb.DEST_SAME_CLIENT, self.fields)
        self.assertFalse(report.ok)
        self.assertTrue(any(f.startswith("PERSONAL_LEAK:owner_email")
                            for f in report.findings))
        self.assertFalse(any(f.startswith("PROFESSIONAL_LEAK")
                             for f in report.findings))

    def test_cross_client_leaks_personal_and_professional(self):
        report = eb.scan_record(eb.DEST_OTHER_CLIENT, self.fields)
        self.assertFalse(report.ok)
        kinds = {f.split(":")[0] for f in report.findings}
        self.assertEqual(kinds, {"PERSONAL_LEAK", "PROFESSIONAL_LEAK"})

    def test_external_public_only(self):
        report = eb.scan_record(eb.DEST_EXTERNAL, (self.fields[2],))
        self.assertTrue(report.ok, report.findings)

    def test_unclassified_fails_closed(self):
        field = eb.Field("raw_dump", eb.CLASS_UNCLASSIFIED, "…")
        self.assertTrue(eb.scan_record(eb.DEST_OWNER_LOCAL, (field,)).ok)
        for dest in (eb.DEST_SAME_CLIENT, eb.DEST_OTHER_CLIENT,
                     eb.DEST_EXTERNAL):
            report = eb.scan_record(dest, (field,))
            self.assertFalse(report.ok, dest)
            self.assertIn("UNCLASSIFIED_DISCLOSURE:raw_dump", report.findings)

    def test_unknown_classification_treated_as_unclassified(self):
        field = eb.Field("x", "mystery-class", "data")
        report = eb.scan_record(eb.DEST_EXTERNAL, (field,))
        self.assertFalse(report.ok)
        self.assertIn("CLASSIFICATION_UNKNOWN:x", report.findings)
        self.assertIn("UNCLASSIFIED_DISCLOSURE:x", report.findings)

    def test_unknown_destination_fail_closed(self):
        report = eb.scan_record("attacker-relay", self.fields)
        self.assertFalse(report.ok)
        self.assertIn("DESTINATION_NOT_TRUSTED", report.findings)

    def test_absolute_path_disclosure_scanned(self):
        tmp = tempfile.TemporaryDirectory(prefix="f23-disc-")
        self.addCleanup(tmp.cleanup)
        base = os.path.realpath(tmp.name)
        root = os.path.join(base, "project")
        os.makedirs(root)
        boundary = eb.RootBoundary(root)
        text = ("saved to " + os.path.join(root, "media/out.png")
                + " see also /home/other-project/config.yaml")
        owner = eb.scan_path_disclosure(eb.DEST_OWNER_LOCAL, text, boundary)
        self.assertTrue(owner.ok)
        report = eb.scan_path_disclosure(eb.DEST_OTHER_CLIENT, text, boundary)
        self.assertFalse(report.ok)
        joined = " ".join(report.findings)
        self.assertIn("ABSOLUTE_PATH_DISCLOSURE:/home/other-project", joined)
        self.assertNotIn(os.path.join("media/out.png").replace("\\", "/"),
                         "".join(f for f in report.findings
                                 if "media/out.png" in f))


class SandboxEvidenceTests(unittest.TestCase):
    def test_policy_socket_alone_is_not_a_sandbox(self):
        verdict = eb.sandbox_verdict(policy_socket_present=True)
        self.assertEqual(verdict.status, eb.STATUS_NOT_A_SANDBOX)
        self.assertIn("OS_PROOF_MISSING", verdict.gaps)

    def test_nothing_recorded_is_not_a_sandbox(self):
        verdict = eb.sandbox_verdict(policy_socket_present=False)
        self.assertEqual(verdict.status, eb.STATUS_NOT_A_SANDBOX)
        self.assertIn("POLICY_SOCKET_MISSING", verdict.gaps)
        self.assertIn("OS_PROOF_MISSING", verdict.gaps)

    def test_self_reported_controls_stay_unknown(self):
        verdict = eb.sandbox_verdict(
            True, ("landlock", "seccomp"), observed_independently=False)
        self.assertEqual(verdict.status, eb.STATUS_UNKNOWN)
        self.assertIn("OS_PROOF_NOT_INDEPENDENT", verdict.gaps)

    def test_unrecognized_control_blocks_qualification(self):
        verdict = eb.sandbox_verdict(
            True, ("landlock", "magic-firewall"), observed_independently=True)
        self.assertEqual(verdict.status, eb.STATUS_UNKNOWN)
        self.assertIn("OS_CONTROL_UNRECOGNIZED:magic-firewall", verdict.gaps)

    def test_independent_os_evidence_qualifies(self):
        verdict = eb.sandbox_verdict(
            True, ("landlock", "seccomp", "no-root-socket"),
            observed_independently=True)
        self.assertEqual(verdict.status, eb.STATUS_QUALIFIED)
        self.assertEqual(verdict.gaps, ())


class CombinedRequestTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="f23-e2e-")
        self.addCleanup(self._tmp.cleanup)
        base = os.path.realpath(self._tmp.name)
        self.root = os.path.join(base, "project")
        os.makedirs(self.root)
        self.boundary = eb.RootBoundary(self.root)
        self.policy = eb.EgressPolicy(allowed_hosts=("api.permitted.example",))
        self.resolver = resolver_for({"api.permitted.example": ["93.184.216.34"]})

    def test_nominal_owner_report_allowed(self):
        d = eb.evaluate_egress_request(
            "https://api.permitted.example/v1/report",
            eb.DEST_OWNER_LOCAL,
            (eb.Field("note", eb.CLASS_PERSONAL, "private note"),),
            "log at " + os.path.join(self.root, "out.log"),
            self.policy, self.boundary, resolver=self.resolver)
        self.assertTrue(d.allowed, d.reasons)

    def test_metadata_url_with_leaking_record_denied_with_all_reasons(self):
        d = eb.evaluate_egress_request(
            "https://169.254.169.254/latest/user-data",
            eb.DEST_EXTERNAL,
            (eb.Field("email", eb.CLASS_PERSONAL, "owner@example.com"),),
            "/home/tenantB/project/plan.md",
            self.policy, self.boundary, resolver=self.resolver)
        self.assertFalse(d.allowed)
        self.assertIn("METADATA_ENDPOINT", d.reasons)
        self.assertIn("PERSONAL_LEAK:email", d.reasons)
        self.assertTrue(any(f.startswith("ABSOLUTE_PATH_DISCLOSURE")
                            for f in d.reasons))

    def test_symlink_media_escape_denied(self):
        other = os.path.join(os.path.dirname(self.boundary.root), "other")
        os.makedirs(other)
        os.symlink(other, os.path.join(self.boundary.root, "lnk"))
        d = eb.check_media("lnk/data.bin", self.boundary)
        self.assertFalse(d.allowed)
        self.assertEqual(d.reason, "MEDIA_OUTSIDE_ROOT")


if __name__ == "__main__":
    unittest.main()
