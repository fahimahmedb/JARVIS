"""Nominal and negative tests for the plan-inspection-mode projection candidate.

Run: python3 -m unittest discover -s candidate_next/m04 -p test_owner_1227g_plan_inspection_mode_observation.py
Scope: local synthetic fixtures only; no network, no model, no product change.
The observed results are produced by the real inspect_plan on a real local Git
repository and on a synthetic historical capture.
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parents[1]
for _path in (str(_ROOT), str(_HERE)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import owner_1227g_plan_inspection_mode_observation as projection
from jarvis.core import Refusal, canonical, digest
from jarvis.m04_plan import inspect_plan

_UNSET = object()

DOC_NAME = "notes.md"
QUERIES = ["ALPHA", "BETA"]
DOC_TEXT = "Ligne ALPHA de travail.\nLigne BETA de reference.\nLigne sans marqueur.\n"
REPOSITORY = "fahimahmedb/JARVIS"


def _git(cwd, *args):
    env = {"PATH": os.defpath, "LANG": "C", "LC_ALL": "C",
           "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null",
           "GIT_TERMINAL_PROMPT": "0"}
    return subprocess.run(["git", *args], cwd=str(cwd), check=True, capture_output=True,
                          env=env, timeout=30, text=True).stdout.strip()


def _build_repo(base):
    repo = base / "local_copy"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    (repo / DOC_NAME).write_text(DOC_TEXT, encoding="utf-8")
    _git(repo, "add", DOC_NAME)
    _git(repo, "-c", "user.name=JARVIS Fixture", "-c", "user.email=fixture@example.invalid",
         "-c", "commit.gpgsign=false", "commit", "-m", "synthetic fixture")
    head = _git(repo, "rev-parse", "--verify", "refs/heads/main")
    tree = _git(repo, "rev-parse", "--verify", "refs/heads/main^{tree}")
    listing = _git(repo, "ls-tree", "refs/heads/main", "--", DOC_NAME)
    blob = listing.split("\t")[0].split()[2]
    return repo, head, tree, blob


def _build_capture(base, head, tree, blob):
    capture = base / "capture"
    capture.mkdir()
    size = len(DOC_TEXT.encode("utf-8"))
    ref = {"ref": "refs/heads/main", "object": {"type": "commit", "sha": head}}
    meta = {"repository": REPOSITORY, "initial": ref, "final": ref,
            "commit": {"sha": head, "tree": {"sha": tree}},
            "trees": {tree: {"sha": tree, "truncated": False,
                             "tree": [{"path": DOC_NAME, "mode": "100644", "type": "blob",
                                       "sha": blob, "size": size}]}}}
    (capture / "github-real-meta.json").write_text(json.dumps(meta), encoding="utf-8")
    blob_body = {"sha": blob, "size": size, "encoding": "base64",
                 "content": base64.b64encode(DOC_TEXT.encode("utf-8")).decode("ascii")}
    (capture / ("github-real-blob-%s.json" % blob)).write_text(
        json.dumps(blob_body), encoding="utf-8")
    return capture


def _plan_body(mode, commit, blob, *, objective="Lier mode, plan epingle et observation"):
    return {"schema": "JARVIS-M04-OFFLINE-PLAN/1", "repository": REPOSITORY, "mode": mode,
            "commit": commit, "objective": objective,
            "sources": [{"path": DOC_NAME, "blob": blob}],
            "queries": list(QUERIES), "minimum_contents": 1, "max_lines": 5}


def _plan_raw(body):
    return json.dumps(body, ensure_ascii=True).encode("utf-8")


def _tampered(observed, mutate):
    copy = json.loads(json.dumps(observed))
    mutate(copy)
    body = {key: value for key, value in copy.items() if key != "result_sha256"}
    copy["result_sha256"] = digest(canonical(body).encode("utf-8"))
    return copy


class PlanInspectionModeObservationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="m04-1227g-")
        cls.base = Path(cls._tmp.name).resolve()
        cls.repo, cls.head, cls.tree, cls.blob = _build_repo(cls.base)
        cls.capture = _build_capture(cls.base, cls.head, cls.tree, cls.blob)
        cls.raw = _plan_raw(_plan_body("LOCAL_MAIN_ONLY", cls.head, cls.blob))
        cls.pin = digest(cls.raw)
        cls.observed = inspect_plan(cls.raw, expected_plan_sha256=cls.pin,
                                    root=str(cls.repo), mode="LOCAL_MAIN_ONLY")
        cls.capture_raw = _plan_raw(
            _plan_body("HISTORICAL_CAPTURE_ONLY", cls.head, cls.blob))
        cls.capture_pin = digest(cls.capture_raw)
        cls.capture_observed = inspect_plan(
            cls.capture_raw, expected_plan_sha256=cls.capture_pin,
            root=str(cls.capture), mode="HISTORICAL_CAPTURE_ONLY")

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def project(self, raw=_UNSET, pin=_UNSET, mode="LOCAL_MAIN_ONLY", observed=_UNSET):
        return projection.project_observation(
            self.raw if raw is _UNSET else raw,
            expected_plan_sha256=self.pin if pin is _UNSET else pin,
            mode=mode,
            observed=self.observed if observed is _UNSET else observed)

    # --- nominal projections -------------------------------------------------

    def test_local_projection_binds_mode_plan_and_observed_result(self):
        result = self.project()
        self.assertEqual(set(result), set(projection.PROJECTION_KEYS))
        self.assertEqual(result["schema"], projection.SCHEMA)
        self.assertEqual(result["status"], "PROJECTED")
        self.assertEqual(result["mode"], "LOCAL_MAIN_ONLY")
        self.assertEqual(result["provenance"], "LOCAL_GIT_MEMORY_MAIN_ONLY")
        self.assertEqual(result["verification_scope"], "LOCAL_INSPECTION_ONLY")
        self.assertEqual(result["distant_verification"], "NOT_ESTABLISHED")
        self.assertEqual(result["plan_sha256"], self.pin)
        self.assertEqual(result["project"], "JARVIS")
        self.assertEqual(result["commit"], self.head)
        self.assertEqual(result["objective"], "Lier mode, plan epingle et observation")
        self.assertEqual(result["observed_result_sha256"], self.observed["result_sha256"])
        for key in ("authority_granted", "mission_qualified", "model_used"):
            self.assertIs(result[key], False)
        self.assertEqual(result["task_finish"], "NOT_EXECUTED")
        body = {key: value for key, value in result.items() if key != "projection_sha256"}
        self.assertEqual(result["projection_sha256"], digest(canonical(body).encode("utf-8")))

    def test_historical_capture_projection_binds_capture_mode(self):
        result = self.project(raw=self.capture_raw, pin=self.capture_pin,
                              mode="HISTORICAL_CAPTURE_ONLY",
                              observed=self.capture_observed)
        self.assertEqual(result["mode"], "HISTORICAL_CAPTURE_ONLY")
        self.assertEqual(result["provenance"], "HISTORICAL_CAPTURE_READER_ONLY")
        self.assertEqual(result["plan_sha256"], self.capture_pin)
        self.assertEqual(result["observed_result_sha256"],
                         self.capture_observed["result_sha256"])
        self.assertEqual(result["distant_verification"], "NOT_ESTABLISHED")

    def test_projection_is_deterministic(self):
        self.assertEqual(self.project(), self.project())

    def test_observed_summary_keeps_the_distant_caveat(self):
        # The bound observation itself must state that distant currency was not checked.
        self.assertIn("actualité distante non vérifiée", self.observed["summary_fr"])
        self.assertEqual(self.observed["remote_freshness"], "NOT_ESTABLISHED_BY_THIS_COMMAND")

    # --- plan discrepancies --------------------------------------------------

    def test_different_plan_bytes_against_the_held_pin_is_refused(self):
        other = _plan_raw(_plan_body("LOCAL_MAIN_ONLY", self.head, self.blob,
                                     objective="Autre objectif"))
        with self.assertRaises(Refusal) as ctx:
            self.project(raw=other)
        self.assertEqual(str(ctx.exception), "M04_PLAN_PIN")

    def test_different_validly_pinned_plan_gives_plan_mismatch(self):
        other_raw = _plan_raw(_plan_body("LOCAL_MAIN_ONLY", self.head, self.blob,
                                         objective="Autre objectif"))
        with self.assertRaises(Refusal) as ctx:
            self.project(raw=other_raw, pin=digest(other_raw))
        self.assertEqual(str(ctx.exception), "M04_PROJECTION_PLAN_MISMATCH")

    def test_altered_source_rows_are_refused(self):
        copy = _tampered(self.observed, lambda value: value["sources"].pop())
        with self.assertRaises(Refusal) as ctx:
            self.project(observed=copy)
        self.assertEqual(str(ctx.exception), "M04_PROJECTION_SOURCE_MISMATCH")

    def test_altered_brief_queries_are_refused(self):
        def mutate(value):
            value["comparison"]["findings"][0]["query"] = "GAMMA"
        with self.assertRaises(Refusal) as ctx:
            self.project(observed=_tampered(self.observed, mutate))
        self.assertEqual(str(ctx.exception), "M04_PROJECTION_BRIEF_MISMATCH")

    # --- mode discrepancies ---------------------------------------------------

    def test_missing_declared_mode_is_explicit(self):
        for mode in (None, ""):
            with self.assertRaises(Refusal) as ctx:
                self.project(mode=mode)
            self.assertEqual(str(ctx.exception), "M04_PROJECTION_MODE_MISSING")

    def test_live_or_unknown_mode_is_refused(self):
        with self.assertRaises(Refusal) as ctx:
            self.project(mode="LIVE_GITHUB_GET_ONLY")
        self.assertEqual(str(ctx.exception), "M04_PROJECTION_MODE_UNKNOWN")

    def test_declared_mode_conflicting_with_plan_is_explicit(self):
        with self.assertRaises(Refusal) as ctx:
            self.project(mode="HISTORICAL_CAPTURE_ONLY")
        self.assertEqual(str(ctx.exception), "M04_PROJECTION_MODE_PLAN_MISMATCH")

    def test_observed_mode_mismatch_is_explicit(self):
        copy = _tampered(self.observed, lambda value: value.update(
            {"mode": "HISTORICAL_CAPTURE_ONLY"}))
        with self.assertRaises(Refusal) as ctx:
            self.project(observed=copy)
        self.assertEqual(str(ctx.exception), "M04_PROJECTION_OBSERVED_MODE_MISMATCH")

    # --- observation integrity and claims ------------------------------------

    def test_observed_not_a_dict_is_explicit(self):
        with self.assertRaises(Refusal) as ctx:
            self.project(observed=None)
        self.assertEqual(str(ctx.exception), "M04_PROJECTION_OBSERVED_INVALID")

    def test_injected_distant_verification_field_is_explicit(self):
        copy = json.loads(json.dumps(self.observed))
        copy["remote_verified"] = True
        with self.assertRaises(Refusal) as ctx:
            self.project(observed=copy)
        self.assertEqual(str(ctx.exception), "M04_PROJECTION_OBSERVED_SHAPE")

    def test_tampered_observation_without_reseal_is_explicit(self):
        copy = json.loads(json.dumps(self.observed))
        copy["remote_freshness"] = "PINNED_MAIN_MATCHED_AT_TRANSPORT_CHECKS_ONLY"
        with self.assertRaises(Refusal) as ctx:
            self.project(observed=copy)
        self.assertEqual(str(ctx.exception), "M04_PROJECTION_RESULT_DIGEST_MISMATCH")

    def test_local_inspection_relabelled_as_distant_is_refused(self):
        copy = _tampered(self.observed, lambda value: value.update(
            {"remote_freshness": "PINNED_MAIN_MATCHED_AT_TRANSPORT_CHECKS_ONLY"}))
        with self.assertRaises(Refusal) as ctx:
            self.project(observed=copy)
        self.assertEqual(str(ctx.exception), "M04_PROJECTION_REMOTE_CLAIM_REFUSED")

    def test_authority_claim_is_refused(self):
        copy = _tampered(self.observed, lambda value: value.update(
            {"authority_granted": True}))
        with self.assertRaises(Refusal) as ctx:
            self.project(observed=copy)
        self.assertEqual(str(ctx.exception), "M04_PROJECTION_AUTHORITY_CLAIM_REFUSED")

    def test_independent_review_claim_is_refused(self):
        def mutate(value):
            value["comparison"]["review"] = "DEV_TEXT_REVIEWED"
        with self.assertRaises(Refusal) as ctx:
            self.project(observed=_tampered(self.observed, mutate))
        self.assertEqual(str(ctx.exception), "M04_PROJECTION_REVIEW_CLAIM_REFUSED")

    def test_altered_summary_is_refused(self):
        def mutate(value):
            value["summary_fr"] = value["summary_fr"] + " (formule changee)"
        with self.assertRaises(Refusal) as ctx:
            self.project(observed=_tampered(self.observed, mutate))
        self.assertEqual(str(ctx.exception), "M04_PROJECTION_SUMMARY_UNREPRODUCIBLE")

    # --- executable candidate ------------------------------------------------

    def _write_cli_inputs(self, directory, raw, observed):
        plan_path = directory / "plan.json"
        plan_path.write_bytes(raw)
        observed_path = directory / "observed.json"
        observed_path.write_text(json.dumps(observed), encoding="utf-8")
        return plan_path, observed_path

    def test_cli_projects_and_prints_json(self):
        with tempfile.TemporaryDirectory(prefix="m04-1227g-cli-") as tmp:
            plan_path, observed_path = self._write_cli_inputs(Path(tmp), self.raw, self.observed)
            out = StringIO()
            with redirect_stdout(out):
                code = projection.main(["--plan", str(plan_path),
                                         "--expected-plan-sha256", self.pin,
                                         "--observed", str(observed_path),
                                         "--mode", "LOCAL_MAIN_ONLY"])
            self.assertEqual(code, 0)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload["schema"], projection.SCHEMA)
            self.assertEqual(payload["plan_sha256"], self.pin)
            self.assertEqual(payload["mode"], "LOCAL_MAIN_ONLY")

    def test_cli_refuses_wrong_pin(self):
        with tempfile.TemporaryDirectory(prefix="m04-1227g-cli-") as tmp:
            plan_path, observed_path = self._write_cli_inputs(Path(tmp), self.raw, self.observed)
            err = StringIO()
            with redirect_stderr(err):
                code = projection.main(["--plan", str(plan_path),
                                         "--expected-plan-sha256", "0" * 64,
                                         "--observed", str(observed_path),
                                         "--mode", "LOCAL_MAIN_ONLY"])
            self.assertEqual(code, 2)
            self.assertIn("M04_PROJECTION_REFUSED", err.getvalue())

    def test_cli_missing_mode_exits_with_block(self):
        err = StringIO()
        with redirect_stderr(err):
            with self.assertRaises(SystemExit) as ctx:
                projection.main(["--plan", "plan.json", "--expected-plan-sha256", self.pin,
                                 "--observed", "observed.json"])
        self.assertEqual(ctx.exception.code, 2)
        self.assertIn("M04_PROJECTION_ARGUMENTS_INVALID", err.getvalue())


if __name__ == "__main__":
    unittest.main()
