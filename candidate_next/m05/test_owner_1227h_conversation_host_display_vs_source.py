"""Tests OWNER-20261227-H — provenance du libellé d'hôte affiché vs source.

Positive : sur structures d'en-têtes entièrement fictives, le rapport de
lecture du contrat ``host_for`` distingue le libellé retourné de la provenance
du champ, sans authentifier de connexion.

Négatif : l'hôte d'affichage n'est jamais présenté comme une identité
autorisée, aucun en-tête non conforme n'est corrigé, aucune connexion réseau
n'est ouverte, aucun fichier n'est créé hors des chemins du candidat.
"""

import json
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import owner_1227h_conversation_host_display_vs_source as cand

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
IDENTITY_KEYS = (
    "authent",
    "authoriz",
    "identity",
    "principal",
    "trusted",
    "allowed",
)
IDENTITY_NEGATIVE_VALUES = ("not_performed", "not_established")


class VersionedSourceReadingTests(unittest.TestCase):
    """Le contrat est lu dans la source versionnée, pas réécrit."""

    @classmethod
    def setUpClass(cls):
        cls.contract = cand.load_contract()

    def test_source_digest_matches_versioned_scope(self):
        self.assertEqual(
            self.contract.sha256,
            cand.SOURCE_SHA256,
            "deploy/conversation/chat.py ne correspond pas à la révision lue",
        )
        self.assertEqual(cand.BASE_REVISION, "631367edd514c0bc2f2c27147369a21398ef07b3")
        self.assertTrue(
            self.contract.path.as_posix().endswith(cand.SOURCE_REL),
            self.contract.path,
        )

    def test_host_for_location_read_from_source_lines(self):
        start, end = self.contract.lines["host_for"]
        source = self.contract.path.read_text(encoding="utf-8").splitlines()
        self.assertLessEqual(start, end)
        self.assertIn("def host_for(headers):", source[start - 1])
        self.assertEqual(source[end - 1], "    return host")
        body = "\n".join(source[start - 1 : end])
        self.assertIn('headers.get_all("Host", [])', body)
        self.assertIn('headers.get_all("X-Forwarded-Host") == [DOMAIN]', body)
        self.assertIn('headers.get_all("X-Forwarded-Proto") == ["https"]', body)
        self.assertIn("need(host in HOSTS)", body)

    def test_extraction_does_not_import_production_module(self):
        for module in ("chat", "workshop", "p0_missions", "learning", "p0_core"):
            self.assertNotIn(module, sys.modules, "le candidat importe %s" % module)
        self.assertTrue(callable(self.contract.host_for))
        self.assertNotEqual(self.contract.host_for.__module__, "chat")

    def test_extracted_contract_keeps_versioned_refusal_default(self):
        with self.assertRaises(self.contract.reject) as caught:
            self.contract.host_for(cand.fictitious_headers())
        self.assertEqual(str(caught.exception), "Accès refusé")
        self.assertIn(self.contract.domain, self.contract.hosts)
        self.assertIn("localhost:18765", self.contract.hosts)
        self.assertNotIn("localhost", self.contract.hosts)


class LabelProvenanceReportTests(unittest.TestCase):
    """Le rapport distingue libellé retourné et provenance du champ."""

    @classmethod
    def setUpClass(cls):
        cls.contract = cand.load_contract()

    def test_same_label_two_different_field_provenances(self):
        direct = cand.inspect_headers(
            self.contract, cand.fictitious_headers(("Host", self.contract.domain))
        )
        forwarded = cand.inspect_headers(
            self.contract,
            cand.fictitious_headers(
                ("Host", "localhost"),
                ("X-Forwarded-Host", self.contract.domain),
                ("X-Forwarded-Proto", "https"),
            ),
        )
        self.assertEqual(direct["label"], self.contract.domain)
        self.assertEqual(forwarded["label"], self.contract.domain)
        self.assertEqual(direct["label"], forwarded["label"])
        # Libellé identique, provenance différente : le diagnostic central.
        self.assertEqual(direct["provenance"]["field"], "Host")
        self.assertEqual(forwarded["provenance"]["field"], "X-Forwarded-Host")
        self.assertNotEqual(
            direct["provenance"]["field"], forwarded["provenance"]["field"]
        )
        self.assertEqual(direct["source_fields"]["Host"], [self.contract.domain])
        self.assertEqual(forwarded["source_fields"]["Host"], ["localhost"])
        self.assertEqual(direct["provenance"]["branch"], "direct")
        self.assertEqual(forwarded["provenance"]["branch"], "forwarded")
        self.assertTrue(direct["accepted"] and forwarded["accepted"])

    def test_direct_branch_label_is_verbatim_host_header(self):
        for host in ("127.0.0.1:18765", "localhost:18765", self.contract.domain):
            with self.subTest(host=host):
                report = cand.inspect_headers(
                    self.contract, cand.fictitious_headers(("Host", host))
                )
                self.assertTrue(report["accepted"])
                self.assertEqual(report["label"], host)
                self.assertEqual(report["provenance"]["branch"], "direct")
                self.assertEqual(report["provenance"]["field"], "Host")
                self.assertEqual(report["provenance"]["field_values"], [host])
                self.assertEqual(
                    report["provenance"]["contributing_fields"], ["Host"]
                )

    def test_forwarded_branch_reports_both_contributing_fields(self):
        report = cand.inspect_headers(
            self.contract,
            cand.fictitious_headers(
                ("Host", "localhost"),
                ("X-Forwarded-Host", self.contract.domain),
                ("X-Forwarded-Proto", "https"),
            ),
        )
        self.assertEqual(report["label"], self.contract.domain)
        self.assertEqual(report["provenance"]["field"], "X-Forwarded-Host")
        self.assertEqual(
            report["provenance"]["contributing_fields"],
            ["X-Forwarded-Host", "X-Forwarded-Proto"],
        )
        self.assertEqual(
            report["source_fields"]["X-Forwarded-Proto"], ["https"]
        )
        self.assertEqual(
            report["provenance"]["field_values"], [self.contract.domain]
        )

    def test_static_contract_report_maps_label_to_field(self):
        report = cand.contract_report(self.contract)
        self.assertTrue(report["source"]["matches_versioned_source"])
        self.assertEqual(report["source"]["sha256"], cand.SOURCE_SHA256)
        self.assertEqual(report["source"]["base_revision"], cand.BASE_REVISION)
        branches = {b["id"]: b for b in report["branches"]}
        self.assertEqual(set(branches), {"host_count", "forwarded", "direct"})
        self.assertIsNone(branches["host_count"]["label"])
        self.assertIsNone(branches["host_count"]["provenance_field"])
        self.assertEqual(branches["forwarded"]["label"], self.contract.domain)
        self.assertEqual(
            branches["forwarded"]["provenance_field"], "X-Forwarded-Host"
        )
        self.assertEqual(branches["direct"]["provenance_field"], "Host")
        self.assertEqual(
            branches["direct"]["label"], "valeur verbatim de l'en-tête Host"
        )
        self.assertIn("aucune connexion", report["display_host_note"])
        self.assertEqual(report["network"], "none")

    def test_every_fixture_report_is_consistent_and_serialisable(self):
        payload = cand.reading_report(self.contract)
        serialised = json.dumps(payload, ensure_ascii=False)
        self.assertIn("host_for", serialised)
        fixtures = payload["fixtures"]
        self.assertTrue(
            any(v["accepted"] for v in fixtures.values()), "aucun cas nominal"
        )
        self.assertTrue(
            any(not v["accepted"] for v in fixtures.values()), "aucun cas limite"
        )
        for name, report in fixtures.items():
            with self.subTest(fixture=name):
                self.assertTrue(report["headers_unchanged"], name)
                self.assertEqual(report["network"], "none")
                if not report["accepted"]:
                    self.assertIsNone(report["label"], name)
                    self.assertIsNone(report["provenance"]["field"], name)
                    self.assertEqual(report["provenance"]["branch"], "refused")
                    continue
                self.assertIsInstance(report["label"], str)
                self.assertTrue(report["label"])
                if report["provenance"]["branch"] == "forwarded":
                    self.assertEqual(report["label"], self.contract.domain)
                    self.assertEqual(
                        report["provenance"]["field"], "X-Forwarded-Host"
                    )
                else:
                    self.assertEqual(report["provenance"]["field"], "Host")
                    self.assertEqual(
                        report["provenance"]["field_values"], [report["label"]]
                    )


class RefusedStructuresTests(unittest.TestCase):
    """Négatif : rien n'est normalisé ni corrigé, aucun libellé inventé."""

    @classmethod
    def setUpClass(cls):
        cls.contract = cand.load_contract()

    def inspect(self, *pairs):
        return cand.inspect_headers(
            self.contract, cand.fictitious_headers(*pairs)
        )

    def assertRefused(self, report, context=""):
        self.assertFalse(report["accepted"], context)
        self.assertIsNone(report["label"], context)
        self.assertIsNone(report["provenance"]["field"], context)
        self.assertEqual(report["provenance"]["branch"], "refused")
        self.assertEqual(report["provenance"]["field_values"], [])
        self.assertEqual(report["refusal"], "Accès refusé")
        self.assertTrue(report["headers_unchanged"], context)

    def test_missing_and_duplicate_host_refused(self):
        domain = self.contract.domain
        self.assertRefused(self.inspect(), "Host absent")
        self.assertRefused(
            self.inspect(("Host", domain), ("Host", domain)), "Host en double"
        )
        self.assertRefused(
            self.inspect(("Host", domain), ("Host", "localhost:18765")),
            "Host en double distinct",
        )

    def test_display_host_variants_refused_without_normalisation(self):
        domain = self.contract.domain
        variants = (
            ("Host", "evil.invalid:18765"),
            ("Host", domain + ":443"),
            ("Host", "https://" + domain),
            ("Host", "LOCALHOST"),
            ("Host", "localhost:"),
        )
        for pair in variants:
            with self.subTest(pair=pair):
                report = self.inspect(pair)
                self.assertRefused(report, str(pair))
                self.assertEqual(report["source_fields"]["Host"], [pair[1]])

    def test_localhost_forwarding_variants_refused(self):
        domain = self.contract.domain
        variants = (
            (("Host", "localhost"),),
            (("Host", "localhost"), ("X-Forwarded-Proto", "https")),
            (("Host", "localhost"), ("X-Forwarded-Host", domain)),
            (
                ("Host", "localhost"),
                ("X-Forwarded-Host", domain),
                ("X-Forwarded-Proto", "http"),
            ),
            (
                ("Host", "localhost"),
                ("X-Forwarded-Host", "evil.invalid"),
                ("X-Forwarded-Proto", "https"),
            ),
            (
                ("Host", "localhost"),
                ("X-Forwarded-Host", domain),
                ("X-Forwarded-Host", domain),
                ("X-Forwarded-Proto", "https"),
            ),
            (
                ("Host", "localhost"),
                ("X-Forwarded-Host", domain),
                ("X-Forwarded-Proto", "https"),
                ("X-Forwarded-Proto", "https"),
            ),
        )
        for pairs in variants:
            with self.subTest(pairs=pairs):
                self.assertRefused(self.inspect(*pairs))

    def test_refused_structures_keep_their_header_pairs(self):
        domain = self.contract.domain
        structures = [
            (),
            (("Host", "evil.invalid:18765"),),
            (("Host", domain), ("Host", domain)),
            (("Host", "localhost"),),
            (
                ("Host", "localhost"),
                ("X-Forwarded-Host", domain),
                ("X-Forwarded-Proto", "http"),
            ),
        ]
        for pairs in structures:
            headers = cand.fictitious_headers(*pairs)
            before = list(headers.items())
            report = cand.inspect_headers(self.contract, headers)
            self.assertFalse(report["accepted"])
            self.assertEqual(list(headers.items()), before)
            self.assertEqual(before, list(headers.items()))

    def test_refused_report_carries_no_label_even_with_known_domain(self):
        report = self.inspect(
            ("Host", "localhost"),
            ("X-Forwarded-Host", self.contract.domain),
            ("X-Forwarded-Proto", "http"),
        )
        self.assertRefused(report)
        self.assertEqual(
            report["source_fields"]["X-Forwarded-Host"], [self.contract.domain]
        )
        self.assertIsNone(report["label"])


class NoIdentityNoNetworkTests(unittest.TestCase):
    """Négatif : ni identité autorisée, ni connexion réseau."""

    @classmethod
    def setUpClass(cls):
        cls.contract = cand.load_contract()
        cls.payload = cand.reading_report(cls.contract)

    def identity_claims(self, node, path="$"):
        if isinstance(node, dict):
            for key, value in node.items():
                lowered = str(key).lower()
                if any(token in lowered for token in IDENTITY_KEYS):
                    yield "%s.%s" % (path, key), value
                yield from self.identity_claims(value, "%s.%s" % (path, key))
        elif isinstance(node, (list, tuple)):
            for index, value in enumerate(node):
                yield from self.identity_claims(value, "%s[%s]" % (path, index))

    def test_no_report_field_asserts_an_allowed_identity(self):
        claims = list(self.identity_claims(self.payload))
        self.assertTrue(claims, "le rapport doit déclarer son statut d'authentification")
        for path, value in claims:
            self.assertIn(
                value,
                IDENTITY_NEGATIVE_VALUES,
                "%s affirme une identité : %r" % (path, value),
            )

    def test_accepted_display_host_never_becomes_authorization(self):
        for name, report in self.payload["fixtures"].items():
            with self.subTest(fixture=name):
                self.assertEqual(report["authentication"], "not_performed")
                self.assertEqual(
                    report["identity_authorization"], "not_established"
                )
        accepted = [
            r for r in self.payload["fixtures"].values() if r["accepted"]
        ]
        self.assertTrue(accepted)
        report = self.payload["report"]
        self.assertEqual(report["authentication"], "not_performed")
        self.assertEqual(report["identity_authorization"], "not_established")

    def test_reading_report_opens_no_network_connection(self):
        def forbidden(*args, **kwargs):
            raise AssertionError("network forbidden")

        with mock.patch.object(socket, "create_connection", side_effect=forbidden), \
                mock.patch.object(socket, "getaddrinfo", side_effect=forbidden), \
                mock.patch.object(socket.socket, "connect", side_effect=forbidden):
            payload = cand.reading_report(cand.load_contract())
        self.assertEqual(payload["report"]["network"], "none")
        self.assertTrue(payload["fixtures"])
        for name, report in payload["fixtures"].items():
            self.assertEqual(report["network"], "none", name)


class ExecutableCandidateTests(unittest.TestCase):
    """Le candidat est exécutable en isolation et ne crée aucun fichier."""

    def test_cli_emits_json_reading_report_from_any_working_directory(self):
        module_dir = pathlib.Path(cand.__file__).resolve().parent
        before = sorted(os.listdir(module_dir))
        with tempfile.TemporaryDirectory(prefix="m05-host-for-") as sandbox:
            proc = subprocess.run(
                [sys.executable, str(pathlib.Path(cand.__file__).resolve())],
                capture_output=True,
                text=True,
                timeout=60,
                cwd=sandbox,
            )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["report"]["source"]["sha256"], cand.SOURCE_SHA256)
        self.assertTrue(payload["report"]["source"]["matches_versioned_source"])
        self.assertEqual(payload["report"]["network"], "none")
        accepted = [k for k, v in payload["fixtures"].items() if v["accepted"]]
        refused = [k for k, v in payload["fixtures"].items() if not v["accepted"]]
        self.assertTrue(accepted, "aucun cas nominal")
        self.assertTrue(refused, "aucun cas limite")
        self.assertTrue(
            all(
                v["label"] is None and v["provenance"]["field"] is None
                for v in payload["fixtures"].values()
                if not v["accepted"]
            ),
            "un en-tête refusé a produit un libellé",
        )
        # Un même libellé DOMAIN ressort avec deux provenances distinctes.
        provenances_by_label = {}
        for key in accepted:
            report = payload["fixtures"][key]
            provenances_by_label.setdefault(report["label"], set()).add(
                report["provenance"]["field"]
            )
        self.assertEqual(
            provenances_by_label[payload["report"]["domain"]],
            {"Host", "X-Forwarded-Host"},
        )
        after = sorted(os.listdir(module_dir))
        self.assertEqual(before, after, "le candidat a créé ou supprimé un fichier")


if __name__ == "__main__":
    unittest.main()
