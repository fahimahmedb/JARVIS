"""Nominal, boundary and adversarial tests for v28_w2_doc_pipeline (DEV candidate).

Run: python3 -m unittest discover -s candidate_next/m04 -p test_v28_w2_doc_pipeline.py
Scope: local bounded fixtures only, no model call, no network call, no external
effect, zero skipped tests.
"""
import copy
import hashlib
import io
import json
import os
import pathlib
import socket
import subprocess
import sys
import unittest
import urllib.request
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import v28_w2_doc_pipeline as vp

NOW = 1766100000
MAX_AGE = 86400
MAX_LEN = 8
DEFAULT_LIMITS = list(vp.LIMITS)


def sha(name):
    return hashlib.sha256(name.encode("utf-8")).hexdigest()


def registry(**over):
    doc = {
        "schema": vp.REGISTRY,
        "projects": ["jarvis"],
        "revision": 3,
        "issued_at_epoch": NOW - 3600,
        "max_age_seconds": MAX_AGE,
        "allowed_types": ["char", "varchar", "text", "integer", "decimal",
                          "timestamp"],
        "arity": {"char": 1, "varchar": 1, "text": 0, "integer": 0,
                  "decimal": 2, "timestamp": 0},
        "max_len": MAX_LEN,
    }
    doc.update(over)
    doc["manifest_sha256"] = vp.manifest_digest(doc)
    return doc


def evidence(observed="integer", snapshot="snap-1", observed_at=NOW - 30):
    return {"snapshot_sha256": sha(snapshot), "observed_at_epoch": observed_at,
            "observed_type": observed}


DEFAULT = object()


def column(name="id", ctype="integer", ev=DEFAULT):
    return {"name": name, "type": ctype,
            "source_evidence": evidence() if ev is DEFAULT else ev}


def envelope(reg_over=None, req_over=None, columns=None, pin_over=None,
             table_over=None):
    reg = registry(**(reg_over or {}))
    pin = {"sha256": reg["manifest_sha256"], "revision": reg["revision"],
           "observed_at_epoch": NOW - 60}
    pin.update(pin_over or {})
    table = {"name": "orders", "columns": list(columns) if columns is not None
             else [column()]}
    table.update(table_over or {})
    req = {"schema": vp.REQUEST, "project": "jarvis", "table": table,
           "pin": pin, "now_epoch": NOW}
    req.update(req_over or {})
    return {"request": req, "registry": reg}


def run_main(raw):
    out = io.StringIO()
    err = io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        rc = vp.main([], source=io.BytesIO(raw))
    return rc, out.getvalue()


def run_assess(env):
    doc = vp.assess(env)
    json.loads(vp.canonical(doc))
    return doc


class TestNominal(unittest.TestCase):
    def test_full_grant(self):
        cols = [column("id", "integer"),
                column("code", "varchar(4)", evidence("varchar(4)")),
                column("price", "decimal(8,2)", evidence("decimal(8,2)")),
                column("label", "text", evidence("text")),
                column("created_at", "timestamp", evidence("timestamp"))]
        doc = run_assess(envelope(columns=cols))
        self.assertEqual(doc["schema"], vp.OUTPUT)
        self.assertEqual(doc["decision"], vp.GRANT)
        self.assertEqual(doc["project"], "jarvis")
        self.assertEqual(doc["table"], "orders")
        self.assertEqual(doc["reasons"], [])
        self.assertEqual([row["decision"] for row in doc["columns"]],
                         [vp.GRANT] * 5)
        self.assertEqual(doc["limits"], DEFAULT_LIMITS)

    def test_provenance_digests_match_payloads(self):
        env = envelope()
        doc = run_assess(env)
        self.assertEqual(doc["provenance"]["envelope_sha256"],
                         vp.digest_value(env))
        self.assertEqual(doc["provenance"]["request_sha256"],
                         vp.digest_value(env["request"]))
        self.assertEqual(doc["provenance"]["registry_sha256"],
                         vp.digest_value(env["registry"]))
        self.assertEqual(doc["provenance"]["registry_manifest_sha256"],
                         env["registry"]["manifest_sha256"])
        self.assertEqual(doc["provenance"]["registry_revision"], 3)
        self.assertEqual(doc["provenance"]["pin"]["sha256"],
                         env["request"]["pin"]["sha256"])

    def test_type_digest_is_canonical(self):
        cols = [column("price", "decimal(8,2)", evidence("decimal(8,2)"))]
        doc = run_assess(envelope(columns=cols))
        row = doc["columns"][0]
        self.assertEqual(row["declared"]["canonical_type"], "decimal(8,2)")
        self.assertEqual(row["declared"]["type_sha256"], sha("decimal(8,2)"))

    def test_boundary_fresh_age_exactly_max(self):
        cols = [column(ev=evidence(observed_at=NOW - MAX_AGE))]
        doc = run_assess(envelope(columns=cols))
        self.assertEqual(doc["decision"], vp.GRANT)

    def test_boundary_pin_age_exactly_max(self):
        env = envelope(pin_over={"observed_at_epoch": NOW - MAX_AGE})
        self.assertEqual(run_assess(env)["decision"], vp.GRANT)

    def test_main_grant_exit_zero_canonical_json(self):
        rc, text = run_main(vp.canonical(envelope()).encode("utf-8"))
        self.assertEqual(rc, 0)
        doc = json.loads(text)
        self.assertEqual(doc["decision"], vp.GRANT)
        self.assertEqual(text.strip(), vp.canonical(doc))

    def test_unknown_provenance_shape_present_on_grant(self):
        doc = run_assess(envelope())
        self.assertEqual(set(doc["provenance"]),
                         {"envelope_sha256", "request_sha256", "registry_sha256",
                          "registry_manifest_sha256", "registry_revision", "pin"})
        self.assertNotIn(vp.UNKNOWN,
                         [doc["provenance"]["envelope_sha256"],
                          doc["provenance"]["registry_manifest_sha256"]])


class TestUnknownEvidence(unittest.TestCase):
    def test_absent_evidence_is_unknown_never_grant(self):
        doc = run_assess(envelope(columns=[column(ev=None)]))
        self.assertEqual(doc["decision"], vp.UNKNOWN)
        self.assertEqual(doc["columns"][0]["reasons"], ["SNAPSHOT_EVIDENCE_ABSENT"])
        self.assertEqual(doc["columns"][0]["evidence"]["state"], "ABSENT")
        self.assertEqual(doc["columns"][0]["evidence"]["snapshot_sha256"],
                         vp.UNKNOWN)
        rc, text = run_main(vp.canonical(envelope(columns=[column(ev=None)]))
                            .encode("utf-8"))
        self.assertEqual(rc, 3)

    def test_stale_evidence_is_unknown(self):
        doc = run_assess(envelope(
            columns=[column(ev=evidence(observed_at=NOW - MAX_AGE - 1))]))
        self.assertEqual(doc["decision"], vp.UNKNOWN)
        self.assertEqual(doc["columns"][0]["reasons"], ["SNAPSHOT_EVIDENCE_STALE"])

    def test_future_evidence_is_unknown(self):
        doc = run_assess(envelope(
            columns=[column(ev=evidence(observed_at=NOW + 1))]))
        self.assertEqual(doc["decision"], vp.UNKNOWN)
        self.assertEqual(doc["columns"][0]["reasons"], ["SNAPSHOT_EVIDENCE_STALE"])

    def test_mixed_columns_worst_wins(self):
        cols = [column("id", "integer"), column("x", "text", evidence("text")),
                column("y", "text", None)]
        doc = run_assess(envelope(columns=cols))
        self.assertEqual(doc["decision"], vp.UNKNOWN)
        self.assertEqual(doc["reasons"], ["SNAPSHOT_EVIDENCE_ABSENT"])

    def test_empty_evidence_dict_refused(self):
        doc = run_assess(envelope(columns=[column(ev={})]))
        self.assertEqual(doc["decision"], vp.REFUSE)
        self.assertEqual(doc["columns"][0]["reasons"], ["EVIDENCE_FIELDS_MISSING"])

    def test_evidence_unexpected_field_refused(self):
        ev = evidence()
        ev["ttl"] = 5
        doc = run_assess(envelope(columns=[column(ev=ev)]))
        self.assertEqual(doc["columns"][0]["reasons"], ["EVIDENCE_FIELDS_UNEXPECTED"])

    def test_evidence_bad_snapshot_sha_refused(self):
        ev = evidence()
        ev["snapshot_sha256"] = "deadbeef"
        doc = run_assess(envelope(columns=[column(ev=ev)]))
        self.assertEqual(doc["columns"][0]["reasons"], ["SNAPSHOT_EVIDENCE_INVALID"])

    def test_evidence_bad_observed_at_type_refused(self):
        ev = evidence()
        ev["observed_at_epoch"] = "yesterday"
        doc = run_assess(envelope(columns=[column(ev=ev)]))
        self.assertEqual(doc["columns"][0]["reasons"], ["SNAPSHOT_EVIDENCE_INVALID"])

    def test_evidence_non_dict_refused(self):
        doc = run_assess(envelope(columns=[column(ev="seen last week")]))
        self.assertEqual(doc["columns"][0]["decision"], vp.REFUSE)


class TestTypeGrammar(unittest.TestCase):
    BAD = [
        ("", "TYPE_EMPTY"),
        ("INTEGER", "TYPE_MALFORMED"),
        (" integer", "TYPE_UNTRIMMED"),
        ("integer ", "TYPE_UNTRIMMED"),
        ("integer(10 ", "TYPE_UNTRIMMED"),
        ("integer()", "TYPE_MALFORMED"),
        ("varchar(064)", "TYPE_PARAM_NON_CANONICAL"),
        ("varchar(64,)", "TYPE_MALFORMED"),
        ("varchar(,64)", "TYPE_MALFORMED"),
        ("varchar(6 4)", "TYPE_MALFORMED"),
        ("varchar(6;4)", "TYPE_MALFORMED"),
        ("decimal(8,2,1)", "TYPE_MALFORMED"),
        ("1integer", "TYPE_MALFORMED"),
        ("int-32", "TYPE_MALFORMED"),
        ("varchar(6\n)", "TYPE_CONTROL_CHARACTER"),
        ("text\t", "TYPE_UNTRIMMED"),
        ("x" * 97, "TYPE_TOO_LONG"),
        ("char\x01(2)", "TYPE_CONTROL_CHARACTER"),
    ]

    def test_malformed_types_refused_per_column(self):
        for raw, code in self.BAD:
            with self.subTest(raw=raw):
                doc = run_assess(envelope(columns=[column(ctype=raw, ev=None)]))
                self.assertEqual(doc["decision"], vp.REFUSE)
                self.assertEqual(doc["columns"][0]["reasons"], [code])

    def test_non_text_type_refused_envelope(self):
        doc = run_assess(envelope(columns=[column(ctype=42, ev=None)]))
        self.assertEqual(doc["decision"], vp.REFUSE)
        self.assertEqual(doc["reasons"], ["TYPE_NOT_TEXT"])
        self.assertEqual(doc["columns"], [])

    def test_canonical_param_rendering_has_no_spaces(self):
        parsed = vp.parse_type("decimal(8,2)")
        self.assertEqual(parsed["canonical_type"], "decimal(8,2)")
        self.assertEqual(parsed["params"], [8, 2])


class TestAdmissionAndBounds(unittest.TestCase):
    def refused(self, cols, reg_over=None):
        doc = run_assess(envelope(columns=cols, reg_over=reg_over or {}))
        self.assertEqual(doc["decision"], vp.REFUSE)
        return doc["columns"][0]["reasons"]

    def test_unknown_type_not_admitted(self):
        self.assertEqual(self.refused([column(ctype="uint12", ev=None)]),
                         ["TYPE_NOT_ADMITTED"])

    def test_known_but_not_in_registry_not_admitted(self):
        self.assertEqual(self.refused([column(ctype="json", ev=None)]),
                         ["TYPE_NOT_ADMITTED"])

    def test_missing_param_arity(self):
        self.assertEqual(self.refused([column(ctype="varchar", ev=None)]),
                         ["TYPE_PARAM_ARITY"])

    def test_extra_param_arity(self):
        self.assertEqual(self.refused([column(ctype="integer(10)", ev=None)]),
                         ["TYPE_PARAM_ARITY"])

    def test_zero_length_out_of_range(self):
        self.assertEqual(self.refused([column(ctype="varchar(0)", ev=None)]),
                         ["TYPE_PARAM_OUT_OF_RANGE"])

    def test_max_length_boundary_granted(self):
        cols = [column("code", "varchar(%d)" % MAX_LEN,
                       evidence("varchar(%d)" % MAX_LEN))]
        doc = run_assess(envelope(columns=cols))
        self.assertEqual(doc["decision"], vp.GRANT)

    def test_max_length_plus_one_refused(self):
        self.assertEqual(
            self.refused([column(ctype="varchar(%d)" % (MAX_LEN + 1), ev=None)]),
            ["TYPE_PARAM_OUT_OF_RANGE"])

    def test_scale_equal_precision_granted(self):
        cols = [column("price", "decimal(%d,%d)" % (MAX_LEN, MAX_LEN),
                       evidence("decimal(%d,%d)" % (MAX_LEN, MAX_LEN)))]
        doc = run_assess(envelope(columns=cols))
        self.assertEqual(doc["decision"], vp.GRANT)

    def test_scale_zero_granted(self):
        cols = [column("price", "decimal(8,0)", evidence("decimal(8,0)"))]
        doc = run_assess(envelope(columns=cols))
        self.assertEqual(doc["decision"], vp.GRANT)

    def test_scale_gt_precision_refused(self):
        self.assertEqual(
            self.refused([column(ctype="decimal(8,9)", ev=None)]),
            ["TYPE_SCALE_GT_PRECISION"])

    def test_precision_zero_refused(self):
        self.assertEqual(
            self.refused([column(ctype="decimal(0,0)", ev=None)]),
            ["TYPE_PARAM_OUT_OF_RANGE"])

    def test_type_drift_refused(self):
        cols = [column("code", "varchar(4)", evidence("varchar(6)"))]
        doc = run_assess(envelope(columns=cols))
        self.assertEqual(doc["decision"], vp.REFUSE)
        self.assertEqual(doc["columns"][0]["reasons"], ["TYPE_DRIFT"])

    def test_type_drift_same_name_other_scale(self):
        cols = [column("price", "decimal(8,2)", evidence("decimal(8,1)"))]
        doc = run_assess(envelope(columns=cols))
        self.assertEqual(doc["columns"][0]["reasons"], ["TYPE_DRIFT"])

    def test_drift_wins_over_unknown_mixed(self):
        cols = [column("a", "text", None),
                column("b", "varchar(4)", evidence("varchar(6)"))]
        doc = run_assess(envelope(columns=cols))
        self.assertEqual(doc["decision"], vp.REFUSE)
        self.assertIn("TYPE_DRIFT", doc["reasons"])


class TestTableAndColumnShape(unittest.TestCase):
    def test_empty_columns_refused(self):
        doc = run_assess(envelope(columns=[]))
        self.assertEqual(doc["decision"], vp.REFUSE)
        self.assertEqual(doc["reasons"], ["TABLE_COLUMNS_EMPTY"])

    def test_too_many_columns_refused(self):
        cols = [column("c%d" % i, ev=None) for i in range(vp.MAX_COLUMNS + 1)]
        doc = run_assess(envelope(columns=cols))
        self.assertEqual(doc["reasons"], ["TABLE_TOO_MANY_COLUMNS"])

    def test_max_columns_boundary_accepted(self):
        cols = [column("c%d" % i, ev=None) for i in range(vp.MAX_COLUMNS)]
        doc = run_assess(envelope(columns=cols))
        self.assertEqual(doc["decision"], vp.UNKNOWN)
        self.assertEqual(len(doc["columns"]), vp.MAX_COLUMNS)

    def test_invalid_column_name_refused(self):
        for bad in ("Id", "with space", "9lead", "a-b", ""):
            with self.subTest(bad=bad):
                doc = run_assess(envelope(columns=[column(bad, ev=None)]))
                self.assertEqual(doc["decision"], vp.REFUSE)
                self.assertEqual(doc["columns"][0]["reasons"],
                                 ["COLUMN_NAME_INVALID"])

    def test_duplicate_column_envelope_refused(self):
        cols = [column("dup", ev=None), column("dup", ev=None)]
        doc = run_assess(envelope(columns=cols))
        self.assertEqual(doc["decision"], vp.REFUSE)
        self.assertEqual(doc["reasons"], ["COLUMN_NAME_DUPLICATE"])

    def test_missing_column_field(self):
        col = column()
        del col["source_evidence"]
        doc = run_assess(envelope(columns=[col]))
        self.assertEqual(doc["reasons"], ["COLUMN_FIELDS_MISSING"])

    def test_unexpected_column_field(self):
        col = column()
        col["comment"] = "hello"
        doc = run_assess(envelope(columns=[col]))
        self.assertEqual(doc["reasons"], ["COLUMN_FIELDS_UNEXPECTED"])

    def test_non_dict_column(self):
        doc = run_assess(envelope(columns=["integer"]))
        self.assertEqual(doc["reasons"], ["COLUMN_SHAPE_INVALID"])

    def test_bad_table_name(self):
        doc = run_assess(envelope(table_over={"name": "Bad Table"}))
        self.assertEqual(doc["reasons"], ["TABLE_NAME_INVALID"])

    def test_missing_columns_key(self):
        doc = run_assess(envelope(table_over={"columns": [column(ev=None)],
                                              "extra": 1}))
        self.assertEqual(doc["reasons"], ["TABLE_FIELDS_INVALID"])

    def test_table_not_dict(self):
        doc = run_assess(envelope(req_over={"table": "orders"}))
        self.assertEqual(doc["reasons"], ["TABLE_SHAPE_INVALID"])


class TestPinAndScope(unittest.TestCase):
    def test_pin_digest_mismatch_stale_pin_refused(self):
        env = envelope()
        env["request"]["pin"]["sha256"] = sha("other-registry-revision")
        doc = run_assess(env)
        self.assertEqual(doc["decision"], vp.REFUSE)
        self.assertIn("PIN_DIGEST_MISMATCH", doc["reasons"])
        self.assertTrue(all(row["decision"] == vp.REFUSE for row in doc["columns"]))

    def test_pin_revision_mismatch(self):
        doc = run_assess(envelope(pin_over={"revision": 2}))
        self.assertIn("PIN_REVISION_MISMATCH", doc["reasons"])

    def test_stale_sha_pin(self):
        doc = run_assess(envelope(pin_over={"observed_at_epoch": NOW - MAX_AGE - 1}))
        self.assertIn("STALE_SHA_PIN", doc["reasons"])
        self.assertEqual(doc["decision"], vp.REFUSE)

    def test_pin_from_future(self):
        doc = run_assess(envelope(pin_over={"observed_at_epoch": NOW + 1}))
        self.assertIn("PIN_FROM_FUTURE", doc["reasons"])

    def test_project_scope_mismatch(self):
        doc = run_assess(envelope(req_over={"project": "quant-trade"}))
        self.assertEqual(doc["decision"], vp.REFUSE)
        self.assertEqual(doc["reasons"], ["PROJECT_SCOPE_MISMATCH"])
        self.assertEqual(doc["project"], "quant-trade")

    def test_registry_tampered_manifest_fails_closed(self):
        env = envelope()
        env["registry"]["max_len"] = 9999
        doc = run_assess(env)
        self.assertEqual(doc["decision"], vp.REFUSE)
        self.assertEqual(doc["reasons"], ["REGISTRY_DIGEST_MISMATCH"])

    def test_envelope_refusal_still_carries_pin_provenance_as_known(self):
        env = envelope(pin_over={"revision": 9})
        doc = run_assess(env)
        self.assertEqual(doc["provenance"]["pin"]["revision"], 9)
        self.assertEqual(doc["provenance"]["registry_manifest_sha256"],
                         env["registry"]["manifest_sha256"])


class TestRegistryShape(unittest.TestCase):
    def test_missing_field(self):
        env = envelope()
        del env["registry"]["max_len"]
        doc = run_assess(env)
        self.assertEqual(doc["reasons"], ["REGISTRY_FIELDS_MISSING"])

    def test_unexpected_field(self):
        env = envelope()
        env["registry"]["fallback_type"] = "text"
        doc = run_assess(env)
        self.assertEqual(doc["reasons"], ["REGISTRY_FIELDS_UNEXPECTED"])

    def test_empty_allowlist(self):
        doc = run_assess(envelope(reg_over={"allowed_types": []}))
        self.assertEqual(doc["decision"], vp.REFUSE)
        self.assertEqual(doc["reasons"], ["REGISTRY_ALLOWLIST_EMPTY"])

    def test_unknown_type_in_registry(self):
        doc = run_assess(envelope(
            reg_over={"allowed_types": ["uuid"], "arity": {"uuid": 0}}))
        self.assertEqual(doc["reasons"], ["REGISTRY_SHAPE_INVALID"])

    def test_duplicate_allowed_types(self):
        doc = run_assess(envelope(
            reg_over={"allowed_types": ["text", "text"],
                      "arity": {"text": 0}}))
        self.assertEqual(doc["reasons"], ["REGISTRY_SHAPE_INVALID"])

    def test_arity_key_set_mismatch(self):
        reg_over = {"allowed_types": ["text"], "arity": {"text": 0, "integer": 0}}
        doc = run_assess(envelope(reg_over=reg_over))
        self.assertEqual(doc["reasons"], ["REGISTRY_ARITY_MISMATCH"])

    def test_scaled_type_wrong_arity_in_registry(self):
        doc = run_assess(envelope(
            reg_over={"allowed_types": ["decimal"], "arity": {"decimal": 0}}))
        self.assertEqual(doc["reasons"], ["REGISTRY_ARITY_MISMATCH"])

    def test_registry_bad_schema_id(self):
        doc = run_assess(envelope(reg_over={"schema": "WRONG/1"}))
        self.assertEqual(doc["reasons"], ["REGISTRY_SHAPE_INVALID"])

    def test_registry_max_len_zero(self):
        doc = run_assess(envelope(reg_over={"max_len": 0}))
        self.assertEqual(doc["reasons"], ["REGISTRY_SHAPE_INVALID"])

    def test_registry_bad_project_id(self):
        doc = run_assess(envelope(reg_over={"projects": ["Bad Project"]}))
        self.assertEqual(doc["reasons"], ["REGISTRY_SHAPE_INVALID"])


class TestRequestShape(unittest.TestCase):
    def test_missing_field(self):
        env = envelope()
        del env["request"]["now_epoch"]
        doc = run_assess(env)
        self.assertEqual(doc["reasons"], ["REQUEST_FIELDS_MISSING"])

    def test_unexpected_field(self):
        env = envelope()
        env["request"]["priority"] = 1
        doc = run_assess(env)
        self.assertEqual(doc["reasons"], ["REQUEST_FIELDS_UNEXPECTED"])

    def test_bad_schema_id(self):
        doc = run_assess(envelope(req_over={"schema": "WRONG/1"}))
        self.assertEqual(doc["reasons"], ["REQUEST_SHAPE_INVALID"])

    def test_negative_now_epoch(self):
        doc = run_assess(envelope(req_over={"now_epoch": -1}))
        self.assertEqual(doc["reasons"], ["REQUEST_SHAPE_INVALID"])

    def test_bool_now_epoch_rejected(self):
        doc = run_assess(envelope(req_over={"now_epoch": True}))
        self.assertEqual(doc["reasons"], ["REQUEST_SHAPE_INVALID"])

    def test_pin_missing_field(self):
        env = envelope()
        del env["request"]["pin"]["revision"]
        doc = run_assess(env)
        self.assertEqual(doc["reasons"], ["PIN_FIELDS_INVALID"])

    def test_pin_bad_sha_shape(self):
        doc = run_assess(envelope(pin_over={"sha256": "nothex"}))
        self.assertEqual(doc["reasons"], ["REQUEST_SHAPE_INVALID"])

    def test_envelope_extra_key(self):
        env = envelope()
        env["extra"] = {}
        doc = run_assess(env)
        self.assertEqual(doc["reasons"], ["INPUT_MALFORMED"])

    def test_envelope_not_dict(self):
        doc = run_assess([envelope()])
        self.assertEqual(doc["reasons"], ["INPUT_MALFORMED"])
        self.assertEqual(doc["provenance"]["envelope_sha256"], vp.UNKNOWN)

    def test_unserializable_envelope_digest_unknown_not_crash(self):
        doc = vp.assess({"request": object(), "registry": object()})
        self.assertEqual(doc["decision"], vp.REFUSE)
        self.assertEqual(doc["provenance"]["request_sha256"], vp.UNKNOWN)


class TestEmptyAndUndecodableInput(unittest.TestCase):
    def test_empty_stdin_refused(self):
        rc, text = run_main(b"")
        self.assertEqual(rc, 2)
        doc = json.loads(text)
        self.assertEqual(doc["decision"], vp.REFUSE)
        self.assertEqual(doc["reasons"], ["INPUT_TOO_LARGE"])
        self.assertEqual(doc["provenance"]["envelope_sha256"], vp.UNKNOWN)

    def test_undecodable_json_refused_with_raw_digest(self):
        raw = b"{not json"
        rc, text = run_main(raw)
        self.assertEqual(rc, 2)
        doc = json.loads(text)
        self.assertEqual(doc["decision"], vp.REFUSE)
        self.assertEqual(doc["reasons"], ["INPUT_UNDECODABLE"])
        self.assertEqual(doc["provenance"]["envelope_sha256"],
                         hashlib.sha256(raw).hexdigest())

    def test_invalid_utf8_refused(self):
        rc, text = run_main(b"\xff\xfe\x00garbage")
        self.assertEqual(rc, 2)
        self.assertEqual(json.loads(text)["reasons"], ["INPUT_UNDECODABLE"])

    def test_oversized_input_refused(self):
        rc, text = run_main(b"x" * (vp.MAX_ENVELOPE + 1))
        self.assertEqual(rc, 2)
        self.assertEqual(json.loads(text)["reasons"], ["INPUT_TOO_LARGE"])

    def test_json_scalar_not_dict(self):
        rc, text = run_main(b"42")
        self.assertEqual(rc, 2)
        self.assertEqual(json.loads(text)["decision"], vp.REFUSE)

    def test_refused_document_has_empty_columns_and_limits(self):
        rc, text = run_main(b"null")
        doc = json.loads(text)
        self.assertEqual(rc, 2)
        self.assertEqual(doc["columns"], [])
        self.assertEqual(doc["limits"], DEFAULT_LIMITS)
        self.assertEqual(doc["project"], vp.UNKNOWN)
        self.assertEqual(doc["table"], vp.UNKNOWN)


class TestDeterminismAndPurity(unittest.TestCase):
    def test_repeated_assessment_identical(self):
        env = envelope(columns=[column(), column("t", "text", None),
                                column("d", "decimal(8,2)",
                                       evidence("decimal(8,1)"))])
        first = vp.canonical(vp.assess(env))
        second = vp.canonical(vp.assess(copy.deepcopy(env)))
        self.assertEqual(first, second)

    def test_assess_does_not_mutate_input(self):
        env = envelope(columns=[column(), column("x", "varchar", ev=None)])
        before = copy.deepcopy(env)
        vp.assess(env)
        self.assertEqual(env, before)

    def test_manifest_digest_excludes_manifest_field(self):
        reg = registry()
        payload = {k: v for k, v in reg.items() if k != "manifest_sha256"}
        self.assertEqual(vp.manifest_digest(reg), vp.digest_value(payload))

    def test_zero_external_effects_during_full_run(self):
        def explode(*args, **kwargs):
            raise AssertionError("external effect attempted")

        raw = vp.canonical(envelope()).encode("utf-8")
        with patch.object(socket, "socket", explode), \
                patch.object(socket, "create_connection", explode), \
                patch.object(socket, "getaddrinfo", explode), \
                patch.object(urllib.request, "urlopen", explode), \
                patch.object(subprocess, "Popen", explode), \
                patch.dict(os.environ, {}, clear=False):
            rc, text = run_main(raw)
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(text)["decision"], vp.GRANT)

    def test_no_module_state_changes_between_runs(self):
        before = (vp.GRANT, vp.UNKNOWN, vp.REFUSE, list(vp.LIMITS))
        run_assess(envelope())
        run_assess(envelope(req_over={"project": "nope"}))
        self.assertEqual((vp.GRANT, vp.UNKNOWN, vp.REFUSE, list(vp.LIMITS)), before)


class TestParseEnvelopeApi(unittest.TestCase):
    def test_parse_envelope_ok_returns_pair(self):
        env = envelope()
        request, reg = vp.parse_envelope(env)
        self.assertEqual(request["project"], "jarvis")
        self.assertEqual(reg["revision"], 3)

    def test_parse_envelope_raises_on_bad_input(self):
        with self.assertRaises(vp.Refusal):
            vp.parse_envelope({"request": {}, "registry": {}})
        with self.assertRaises(vp.Refusal):
            vp.parse_envelope("nope")

    def test_assess_never_raises_on_hostile_input(self):
        hostile = [None, 1, "x", [], {}, {"request": None, "registry": None},
                   {"request": {"schema": vp.REQUEST}, "registry": None},
                   envelope(reg_over={"projects": [5]})]
        for value in hostile:
            with self.subTest(value=type(value).__name__):
                doc = vp.assess(value)
                self.assertIn(doc["decision"], (vp.REFUSE, vp.UNKNOWN))

    def test_safe_digest_of_unserializable_is_unknown(self):
        self.assertEqual(vp.safe_digest({"projects": {1, 2}}), vp.UNKNOWN)


class TestHostileRegistryFailClosed(unittest.TestCase):
    """Regression for independent check tour 1: an unhashable element inside
    allowed_types raised TypeError through assess instead of a fail-closed
    REFUSE. assess must always answer with a verdict document, never crash."""

    def test_unhashable_allowed_element_refused_not_type_error(self):
        for bad in ([], ["char"], {"arity": 1}, {}, True, 42, None):
            with self.subTest(bad=type(bad).__name__):
                doc = run_assess(envelope(
                    reg_over={"allowed_types": ["char", bad],
                              "arity": {"char": 1}}))
                self.assertEqual(doc["decision"], vp.REFUSE)
                self.assertEqual(doc["reasons"], ["REGISTRY_SHAPE_INVALID"])
                self.assertEqual(doc["columns"], [])

    def test_unserializable_unhashable_allowed_element_refused(self):
        env = envelope()
        env["registry"]["allowed_types"] = ["char", {1, 2}]
        doc = run_assess(env)
        self.assertEqual(doc["decision"], vp.REFUSE)
        self.assertEqual(doc["reasons"], ["REGISTRY_SHAPE_INVALID"])
        self.assertEqual(doc["provenance"]["registry_sha256"], vp.UNKNOWN)

    def test_parse_registry_api_raises_refusal_not_type_error(self):
        for bad in ([], {}, {1, 2}, 42, None):
            with self.subTest(bad=type(bad).__name__):
                reg = registry()
                reg["allowed_types"] = ["char", bad]
                reg["arity"] = {"char": 1}
                with self.assertRaises(vp.Refusal):
                    vp.parse_registry(reg)

    def test_hostile_projects_element_refused(self):
        for bad in ([], {}, [1, 2], {"jarvis": True}):
            with self.subTest(bad=type(bad).__name__):
                doc = run_assess(envelope(reg_over={"projects": [bad]}))
                self.assertEqual(doc["decision"], vp.REFUSE)
                self.assertEqual(doc["reasons"], ["REGISTRY_SHAPE_INVALID"])

    def test_assess_safety_net_refuses_on_unexpected_digest_error(self):
        with patch.object(vp, "safe_digest", side_effect=RuntimeError("boom")):
            doc = vp.assess(envelope())
        self.assertEqual(doc["decision"], vp.REFUSE)
        self.assertEqual(doc["reasons"], ["VALIDATOR_INTERNAL"])
        json.loads(vp.canonical(doc))

    def test_assess_safety_net_refuses_on_unexpected_column_error(self):
        with patch.object(vp, "decide_column", side_effect=RuntimeError("boom")):
            doc = vp.assess(envelope())
        self.assertEqual(doc["decision"], vp.REFUSE)
        self.assertEqual(doc["reasons"], ["VALIDATOR_INTERNAL"])
        self.assertEqual(doc["limits"], DEFAULT_LIMITS)


if __name__ == "__main__":
    unittest.main()
