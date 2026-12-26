"""Tests for Wave 2 M03 zero-AI page snapshot jitter filter (V28-W2-M03).

Covers nominal, edge, empty-input and adversarial/negative behaviors with
zero skipped cases. Pure stdlib, in-memory only.
"""
from __future__ import annotations

import copy
import hashlib
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v28_w2_zero_ai_ops as mod  # noqa: E402

PROJECT = "JARVIS"
BASE_SHA = "127728f6efa631d7d2988340688de92f6722bc10"
SOURCE = "docs/page.md"
PIN_SHA = hashlib.sha256(b"pin-source-v1").hexdigest()


def sha_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def make_pin(source=SOURCE, project=PROJECT, base_sha=BASE_SHA, digest=PIN_SHA):
    return {
        "source": source,
        "project": project,
        "base_sha": base_sha,
        "sha256": digest,
    }


def make_policy(**overrides):
    policy = {
        "project": PROJECT,
        "base_sha": BASE_SHA,
        "collapse_whitespace": False,
        "strip_volatile_lines": False,
        "volatile_literals": [],
        "min_changed_lines": 1,
        "min_change_ratio_bps": 0,
        "max_snapshots": 16,
    }
    policy.update(overrides)
    return policy


def make_snapshot(snapshot_id, epoch, content, source=SOURCE, pin_sha=PIN_SHA, digest=None):
    if digest is None:
        digest = sha_text(content)
    return {
        "id": snapshot_id,
        "observed_at_epoch": epoch,
        "source": source,
        "pin_sha256": pin_sha,
        "content": content,
        "content_sha256": digest,
    }


def make_request(snapshots=None, pins=None, policy=None, **overrides):
    request = {
        "schema": mod.REQUEST_SCHEMA,
        "project": PROJECT,
        "base_sha": BASE_SHA,
        "pins": [make_pin()] if pins is None else pins,
        "policy": make_policy() if policy is None else policy,
        "snapshots": snapshots if snapshots is not None else [],
    }
    if "schema" in overrides:
        request["schema"] = overrides.pop("schema")
    request.update(overrides)
    return request


class NominalTests(unittest.TestCase):
    def test_identical_raw_snapshots_yield_no_change(self):
        req = make_request(
            snapshots=[
                make_snapshot("s1", 100, "alpha\nbeta\n"),
                make_snapshot("s2", 200, "alpha\nbeta\n"),
            ]
        )
        report = mod.filter_snapshots(req)
        self.assertEqual(report["schema"], mod.OUTPUT_SCHEMA)
        self.assertEqual(report["verdict"], mod.NO_CHANGE)
        self.assertEqual(report["reason"], mod.REASON_NO_MATERIAL_CHANGE)
        self.assertEqual(report["unknowns"], [])
        self.assertEqual(report["events"], [])
        self.assertEqual(len(report["transitions"]), 1)
        transition = report["transitions"][0]
        self.assertEqual(transition["classification"], mod.NO_CHANGE)
        self.assertEqual(transition["reason"], mod.TRANSITION_IDENTICAL_RAW)
        self.assertFalse(transition["raw_changed"])
        self.assertFalse(transition["normalized_changed"])
        self.assertEqual(report["summary"]["ai_calls"], 0)
        self.assertEqual(report["summary"]["no_change"], 1)

    def test_material_change_emits_one_zero_ai_event(self):
        req = make_request(
            snapshots=[
                make_snapshot("s1", 100, "alpha\nbeta\n"),
                make_snapshot("s2", 200, "alpha\ngamma\n"),
            ]
        )
        report = mod.filter_snapshots(req)
        self.assertEqual(report["verdict"], mod.CHANGE)
        self.assertEqual(report["reason"], mod.REASON_MATERIAL_CHANGE_DETECTED)
        self.assertEqual(len(report["events"]), 1)
        event = report["events"][0]
        self.assertEqual(event["ai_calls"], 0)
        self.assertEqual(event["project"], PROJECT)
        self.assertEqual(event["base_sha"], BASE_SHA)
        self.assertEqual(event["source"], SOURCE)
        self.assertEqual(event["previous_snapshot_id"], "s1")
        self.assertEqual(event["current_snapshot_id"], "s2")
        self.assertEqual(event["event_id"], event["alert_key"])
        self.assertEqual(event["previous_content_sha256"], sha_text("alpha\nbeta\n"))
        self.assertEqual(event["current_content_sha256"], sha_text("alpha\ngamma\n"))
        self.assertEqual(report["summary"]["events"], 1)
        transition = report["transitions"][0]
        self.assertEqual(transition["classification"], mod.CHANGE)
        self.assertEqual(transition["reason"], mod.TRANSITION_MATERIAL_CHANGE)
        self.assertEqual(transition["diff_sha256"], event["diff_sha256"])

    def test_whitespace_jitter_is_filtered(self):
        policy = make_policy(collapse_whitespace=True)
        req = make_request(
            policy=policy,
            snapshots=[
                make_snapshot("s1", 100, "alpha   beta\n\ngamma\n"),
                make_snapshot("s2", 200, "alpha beta\ngamma\n"),
            ],
        )
        report = mod.filter_snapshots(req)
        self.assertEqual(report["verdict"], mod.NO_CHANGE)
        self.assertEqual(report["events"], [])
        transition = report["transitions"][0]
        self.assertEqual(transition["classification"], mod.JITTER_FILTERED)
        self.assertEqual(transition["reason"], mod.TRANSITION_NORMALIZED_IDENTICAL)
        self.assertTrue(transition["raw_changed"])
        self.assertFalse(transition["normalized_changed"])
        self.assertEqual(report["summary"]["jitter_filtered"], 1)

    def test_volatile_lines_are_filtered(self):
        policy = make_policy(
            strip_volatile_lines=True,
            volatile_literals=["generated-at", "request-id"],
            collapse_whitespace=True,
        )
        req = make_request(
            policy=policy,
            snapshots=[
                make_snapshot("s1", 100, "title\nrequest-id: 1\ngenerated-at: t1\nbody\n"),
                make_snapshot("s2", 200, "title\nrequest-id: 2\ngenerated-at: t2\nbody\n"),
            ],
        )
        report = mod.filter_snapshots(req)
        self.assertEqual(report["verdict"], mod.NO_CHANGE)
        self.assertEqual(report["events"], [])
        transition = report["transitions"][0]
        self.assertEqual(transition["classification"], mod.JITTER_FILTERED)
        self.assertEqual(transition["reason"], mod.TRANSITION_NORMALIZED_IDENTICAL)
        self.assertEqual(transition["previous_volatile_lines_filtered"], 2)
        self.assertEqual(transition["current_volatile_lines_filtered"], 2)
        self.assertEqual(report["snapshots"][0]["normalized_line_count"], 2)

    def test_crlf_jitter_is_filtered(self):
        policy = make_policy(collapse_whitespace=False)
        req = make_request(
            policy=policy,
            snapshots=[
                make_snapshot("s1", 100, "alpha\nbeta"),
                make_snapshot("s2", 200, "alpha\r\nbeta\r\n"),
            ],
        )
        report = mod.filter_snapshots(req)
        self.assertEqual(report["verdict"], mod.NO_CHANGE)
        self.assertEqual(
            report["transitions"][0]["classification"], mod.JITTER_FILTERED
        )
        self.assertEqual(
            report["transitions"][0]["reason"], mod.TRANSITION_NORMALIZED_IDENTICAL
        )

    def test_multiple_transitions_deterministic_and_unique_events(self):
        snapshots = [
            make_snapshot("s1", 100, "line-1\n"),
            make_snapshot("s2", 200, "line-2\n"),
            make_snapshot("s3", 300, "line-2\n"),
            make_snapshot("s4", 400, "line-4\n"),
        ]
        req = make_request(snapshots=snapshots)
        first = mod.filter_snapshots(req)
        second = mod.assess(req)
        self.assertEqual(first, second)
        self.assertEqual(mod.render_json(first), mod.render_json(second))
        self.assertEqual(first["verdict"], mod.CHANGE)
        self.assertEqual(len(first["transitions"]), 3)
        self.assertEqual(len(first["events"]), 2)
        self.assertNotEqual(
            first["events"][0]["event_id"], first["events"][1]["event_id"]
        )
        classes = [t["classification"] for t in first["transitions"]]
        self.assertEqual(classes, [mod.CHANGE, mod.NO_CHANGE, mod.CHANGE])
        self.assertEqual(first["summary"]["transitions"], 3)
        self.assertEqual(first["summary"]["events"], 2)
        self.assertEqual(first["summary"]["no_change"], 1)
        self.assertEqual(first["summary"]["ai_calls"], 0)

    def test_replay_is_idempotent_and_duplicate_free(self):
        req = make_request(
            snapshots=[
                make_snapshot("s1", 100, "a\nb\n"),
                make_snapshot("s2", 200, "a\nc\n"),
            ]
        )
        r1 = mod.filter_snapshots(req)
        r2 = mod.filter_snapshots(copy.deepcopy(req))
        self.assertEqual(r1["report_sha256"], r2["report_sha256"])
        self.assertEqual(r1["events_sha256"], r2["events_sha256"])
        self.assertEqual(len(r2["events"]), 1)
        self.assertEqual(len({e["event_id"] for e in r2["events"]}), 1)

    def test_provenance_digests_present_and_consistent(self):
        req = make_request(
            snapshots=[
                make_snapshot("s1", 100, "x\n"),
                make_snapshot("s2", 200, "y\n"),
            ]
        )
        report = mod.filter_snapshots(req)
        for field in (
            "policy_sha256",
            "pins_sha256",
            "snapshots_sha256",
            "transitions_sha256",
            "events_sha256",
            "request_sha256",
            "report_sha256",
        ):
            self.assertRegex(report[field], r"^[0-9a-f]{64}$")
        self.assertEqual(report["report_sha256"], mod.report_digest(report))
        self.assertEqual(report["request_sha256"], mod.provenance_digest(req))
        clean = mod.validate_request(req)
        self.assertEqual(report["policy_sha256"], mod.provenance_digest(clean["policy"]))
        self.assertEqual(report["pins_sha256"], mod.provenance_digest(clean["pins"]))
        self.assertEqual(
            report["transitions_sha256"], mod.provenance_digest(report["transitions"])
        )
        self.assertEqual(
            report["events_sha256"], mod.provenance_digest(report["events"])
        )

    def test_tampered_report_digest_is_detected(self):
        req = make_request(
            snapshots=[
                make_snapshot("s1", 100, "x\n"),
                make_snapshot("s2", 200, "y\n"),
            ]
        )
        report = mod.filter_snapshots(req)
        tampered = copy.deepcopy(report)
        tampered["verdict"] = mod.NO_CHANGE
        self.assertNotEqual(tampered["report_sha256"], mod.report_digest(tampered))

    def test_render_json_roundtrip_and_canonical(self):
        req = make_request(
            snapshots=[
                make_snapshot("s1", 100, "x\n"),
                make_snapshot("s2", 200, "x\n"),
            ]
        )
        report = mod.filter_snapshots(req)
        rendered = mod.render_json(report)
        self.assertEqual(rendered, mod.canonical_json(report))
        self.assertEqual(json.loads(rendered), report)
        self.assertNotIn(": ", rendered)
        self.assertNotIn(", ", rendered)
        self.assertTrue(rendered.startswith("{"))

    def test_input_is_not_mutated(self):
        policy = make_policy(
            strip_volatile_lines=True,
            volatile_literals=["ts="],
            collapse_whitespace=True,
        )
        req = make_request(
            policy=policy,
            pins=[make_pin(source="b.md"), make_pin(source="a.md")],
            snapshots=[
                make_snapshot("s1", 100, "ts=1\nhello\n", source="a.md"),
                make_snapshot("s2", 200, "ts=2\nhello\n", source="a.md"),
            ],
        )
        before = copy.deepcopy(req)
        mod.filter_snapshots(req)
        self.assertEqual(req, before)
        self.assertEqual(req["policy"]["volatile_literals"], ["ts="])
        self.assertEqual([p["source"] for p in req["pins"]], ["b.md", "a.md"])

    def test_pins_sorted_and_literals_sorted_in_normalized_output(self):
        policy = make_policy(
            strip_volatile_lines=True,
            volatile_literals=["zeta", "alpha"],
        )
        req = make_request(
            policy=policy,
            pins=[make_pin(source="b.md"), make_pin(source="a.md")],
            snapshots=[],
        )
        clean = mod.validate_request(req)
        self.assertEqual([p["source"] for p in clean["pins"]], ["a.md", "b.md"])
        self.assertEqual(clean["policy"]["volatile_literals"], ["alpha", "zeta"])


class EmptyAndUnknownTests(unittest.TestCase):
    def test_empty_snapshots_yield_explicit_unknown(self):
        report = mod.filter_snapshots(make_request(snapshots=[]))
        self.assertEqual(report["verdict"], mod.UNKNOWN)
        self.assertEqual(report["reason"], mod.REASON_NO_SNAPSHOT_EVIDENCE)
        self.assertEqual(report["unknowns"], [mod.REASON_NO_SNAPSHOT_EVIDENCE])
        self.assertEqual(report["transitions"], [])
        self.assertEqual(report["events"], [])
        self.assertEqual(report["summary"]["snapshots"], 0)
        self.assertEqual(report["summary"]["ai_calls"], 0)
        self.assertEqual(report["report_sha256"], mod.report_digest(report))

    def test_single_snapshot_yields_explicit_unknown(self):
        report = mod.filter_snapshots(
            make_request(snapshots=[make_snapshot("s1", 100, "only\n")])
        )
        self.assertEqual(report["verdict"], mod.UNKNOWN)
        self.assertEqual(report["reason"], mod.REASON_NO_TRANSITION_EVIDENCE)
        self.assertEqual(report["unknowns"], [mod.REASON_NO_TRANSITION_EVIDENCE])
        self.assertEqual(len(report["snapshots"]), 1)
        self.assertEqual(report["transitions"], [])
        self.assertEqual(report["events"], [])


class ThresholdBoundaryTests(unittest.TestCase):
    def _ten_line_request(self, changed_text, min_lines=1, min_ratio=0):
        base = "\n".join(f"line-{i}" for i in range(10)) + "\n"
        policy = make_policy(min_changed_lines=min_lines, min_change_ratio_bps=min_ratio)
        return make_request(
            policy=policy,
            snapshots=[
                make_snapshot("s1", 100, base),
                make_snapshot("s2", 200, changed_text),
            ],
        ), base

    def test_below_min_changed_lines_is_jitter(self):
        base = "\n".join(f"line-{i}" for i in range(10)) + "\n"
        changed = base.replace("line-0", "CHANGED")
        req, _ = self._ten_line_request(changed, min_lines=2, min_ratio=0)
        report = mod.filter_snapshots(req)
        self.assertEqual(report["verdict"], mod.NO_CHANGE)
        transition = report["transitions"][0]
        self.assertEqual(transition["classification"], mod.JITTER_FILTERED)
        self.assertEqual(transition["reason"], mod.TRANSITION_BELOW_MIN_CHANGED_LINES)
        self.assertEqual(transition["changed_lines"], 1)
        self.assertEqual(transition["change_ratio_bps"], 1000)

    def test_exact_min_changed_lines_boundary_is_material(self):
        base = "\n".join(f"line-{i}" for i in range(10)) + "\n"
        changed = base.replace("line-0", "CHANGED")
        req, _ = self._ten_line_request(changed, min_lines=1, min_ratio=1000)
        report = mod.filter_snapshots(req)
        self.assertEqual(report["verdict"], mod.CHANGE)
        self.assertEqual(
            report["transitions"][0]["classification"], mod.CHANGE
        )
        self.assertEqual(report["transitions"][0]["change_ratio_bps"], 1000)

    def test_below_min_ratio_is_jitter(self):
        base = "\n".join(f"line-{i}" for i in range(10)) + "\n"
        changed = base.replace("line-0", "CHANGED")
        req, _ = self._ten_line_request(changed, min_lines=1, min_ratio=1001)
        report = mod.filter_snapshots(req)
        self.assertEqual(report["verdict"], mod.NO_CHANGE)
        transition = report["transitions"][0]
        self.assertEqual(transition["classification"], mod.JITTER_FILTERED)
        self.assertEqual(transition["reason"], mod.TRANSITION_BELOW_MIN_CHANGE_RATIO)

    def test_large_rewrite_ratio_saturates(self):
        base = "\n".join(f"line-{i}" for i in range(20)) + "\n"
        changed = "\n".join(f"new-{i}" for i in range(20)) + "\n"
        policy = make_policy(min_changed_lines=1, min_change_ratio_bps=10000)
        req = make_request(
            policy=policy,
            snapshots=[
                make_snapshot("s1", 100, base),
                make_snapshot("s2", 200, changed),
            ],
        )
        report = mod.filter_snapshots(req)
        self.assertEqual(report["verdict"], mod.CHANGE)
        self.assertEqual(report["transitions"][0]["change_ratio_bps"], 10000)
        self.assertEqual(report["transitions"][0]["changed_lines"], 20)

    def test_empty_to_nonempty_transition(self):
        req = make_request(
            snapshots=[
                make_snapshot("s1", 100, ""),
                make_snapshot("s2", 200, "new line\n"),
            ]
        )
        report = mod.filter_snapshots(req)
        self.assertEqual(report["verdict"], mod.CHANGE)
        transition = report["transitions"][0]
        self.assertEqual(transition["total_lines"], 1)
        self.assertEqual(transition["changed_lines"], 1)
        self.assertEqual(transition["change_ratio_bps"], 10000)


class NormalizeContentTests(unittest.TestCase):
    def test_normalize_plain(self):
        policy = make_policy()
        result = mod.normalize_content("a\nb\n\n", policy)
        self.assertEqual(result["normalized_text"], "a\nb\n")
        self.assertEqual(result["normalized_line_count"], 3)
        self.assertEqual(result["lines"], ["a", "b", ""])
        self.assertEqual(result["normalized_sha256"], sha_text("a\nb\n"))
        self.assertEqual(result["volatile_lines_filtered"], 0)

    def test_normalize_collapse_drops_blank_lines(self):
        policy = make_policy(collapse_whitespace=True)
        result = mod.normalize_content("  a   b  \n\t\n c \n", policy)
        self.assertEqual(result["lines"], ["a b", "c"])
        self.assertEqual(result["normalized_text"], "a b\nc")

    def test_normalize_strip_volatile(self):
        policy = make_policy(strip_volatile_lines=True, volatile_literals=["TS="])
        result = mod.normalize_content("keep\nTS=1\nalso keep TS=2\n", policy)
        self.assertEqual(result["lines"], ["keep"])
        self.assertEqual(result["volatile_lines_filtered"], 2)

    def test_normalize_requires_valid_policy(self):
        with self.assertRaises(mod.Refusal) as ctx:
            mod.normalize_content("x", {"collapse_whitespace": "yes"})
        self.assertEqual(ctx.exception.code, "POLICY_BOOLEAN_INVALID")
        self.assertEqual(ctx.exception.path, "policy.collapse_whitespace")

    def test_normalize_rejects_non_string_content(self):
        with self.assertRaises(mod.Refusal) as ctx:
            mod.normalize_content(123, make_policy())
        self.assertEqual(ctx.exception.code, "SNAPSHOT_CONTENT_INVALID")

    def test_normalize_rejects_incoherent_volatile_literals(self):
        policy = make_policy(strip_volatile_lines=False, volatile_literals=["X"])
        with self.assertRaises(mod.Refusal) as ctx:
            mod.normalize_content("X", policy)
        self.assertEqual(ctx.exception.code, "VOLATILE_LITERALS_INCOHERENT")

    def test_normalize_rejects_duplicate_volatile_literals(self):
        policy = make_policy(strip_volatile_lines=True, volatile_literals=["X", "X"])
        with self.assertRaises(mod.Refusal) as ctx:
            mod.normalize_content("X", policy)
        self.assertEqual(ctx.exception.code, "DUPLICATE_VOLATILE_LITERAL")

    def test_normalize_rejects_non_list_literals(self):
        policy = make_policy(strip_volatile_lines=True, volatile_literals="X")
        with self.assertRaises(mod.Refusal) as ctx:
            mod.normalize_content("X", policy)
        self.assertEqual(ctx.exception.code, "VOLATILE_LITERALS_SHAPE_INVALID")

    def test_normalize_rejects_oversized_content(self):
        policy = make_policy()
        with self.assertRaises(mod.Refusal) as ctx:
            mod.normalize_content("a" * (mod.MAX_CONTENT_LENGTH + 1), policy)
        self.assertEqual(ctx.exception.code, "SNAPSHOT_CONTENT_INVALID")


class EnvelopeRefusalTests(unittest.TestCase):
    def assert_refuses(self, request, code, path=None):
        with self.assertRaises(mod.Refusal) as ctx:
            mod.filter_snapshots(request)
        self.assertEqual(ctx.exception.code, code)
        if path is not None:
            self.assertEqual(ctx.exception.path, path)
        return ctx.exception

    def test_non_dict_request(self):
        self.assert_refuses([], "ENVELOPE_SHAPE_INVALID", "request")
        self.assert_refuses(None, "ENVELOPE_SHAPE_INVALID", "request")
        self.assert_refuses("x", "ENVELOPE_SHAPE_INVALID", "request")

    def test_missing_required_fields(self):
        for key in ("schema", "project", "base_sha", "pins", "policy", "snapshots"):
            req = make_request()
            del req[key]
            self.assert_refuses(req, "ENVELOPE_FIELDS_MISSING", "request")

    def test_unexpected_field(self):
        req = make_request()
        req["extra"] = True
        self.assert_refuses(req, "ENVELOPE_FIELDS_UNEXPECTED", "request")

    def test_invalid_schema(self):
        self.assert_refuses(
            make_request(schema="OTHER/1"), "ENVELOPE_SCHEMA_INVALID", "request.schema"
        )

    def test_invalid_project(self):
        for bad in ("", " bad", "../etc", "a" * 65, 12, None):
            self.assert_refuses(
                make_request(project=bad), "PROJECT_INVALID", "request.project"
            )

    def test_invalid_base_sha(self):
        for bad in ("", "abc", "Z" * 40, BASE_SHA + "0", 123, None):
            self.assert_refuses(
                make_request(base_sha=bad), "BASE_SHA_INVALID", "request.base_sha"
            )

    def test_pins_shape_and_limit(self):
        self.assert_refuses(
            make_request(pins="nope"), "PINS_SHAPE_INVALID", "pins"
        )
        too_many = [
            make_pin(source=f"s{i}.md", digest=sha_text(str(i)))
            for i in range(mod.MAX_PINS + 1)
        ]
        self.assert_refuses(
            make_request(pins=too_many), "TOO_MANY_SOURCE_PINS", "pins"
        )

    def test_pin_field_errors(self):
        pin = make_pin()
        del pin["sha256"]
        self.assert_refuses(
            make_request(pins=[pin]), "PIN_FIELDS_MISSING", "pins[0]"
        )
        pin = make_pin()
        pin["extra"] = 1
        self.assert_refuses(
            make_request(pins=[pin]), "PIN_FIELDS_UNEXPECTED", "pins[0]"
        )
        self.assert_refuses(
            make_request(pins=[make_pin(source="")]),
            "PIN_SOURCE_INVALID",
            "pins[0].source",
        )
        self.assert_refuses(
            make_request(pins=[make_pin(source=" x")]),
            "PIN_SOURCE_INVALID",
            "pins[0].source",
        )
        self.assert_refuses(
            make_request(pins=[make_pin(source="a\nb")]),
            "PIN_SOURCE_INVALID",
            "pins[0].source",
        )
        self.assert_refuses(
            make_request(pins=[make_pin(digest="abc")]),
            "PIN_SHA256_INVALID",
            "pins[0].sha256",
        )

    def test_duplicate_source_pin(self):
        pins = [make_pin(source="a.md"), make_pin(source="a.md")]
        self.assert_refuses(
            make_request(pins=pins), "DUPLICATE_SOURCE_PIN", "pins[1].source"
        )

    def test_pin_project_scope_mismatch(self):
        self.assert_refuses(
            make_request(pins=[make_pin(project="OTHER")]),
            "PROJECT_SCOPE_MISMATCH",
            "pins[0].project",
        )

    def test_pin_stale_base_sha(self):
        stale = "0" * 40
        self.assert_refuses(
            make_request(pins=[make_pin(base_sha=stale)]),
            "STALE_BASE_SHA_PIN",
            "pins[0].base_sha",
        )


class PolicyRefusalTests(unittest.TestCase):
    def assert_refuses(self, policy, code, path=None):
        with self.assertRaises(mod.Refusal) as ctx:
            mod.filter_snapshots(make_request(policy=policy))
        self.assertEqual(ctx.exception.code, code)
        if path is not None:
            self.assertEqual(ctx.exception.path, path)

    def test_policy_shape(self):
        self.assert_refuses("x", "POLICY_SHAPE_INVALID", "policy")
        policy = make_policy()
        del policy["max_snapshots"]
        self.assert_refuses(policy, "POLICY_FIELDS_MISSING", "policy")
        policy = make_policy()
        policy["extra"] = 1
        self.assert_refuses(policy, "POLICY_FIELDS_UNEXPECTED", "policy")

    def test_policy_scope_and_base_sha(self):
        self.assert_refuses(
            make_policy(project="OTHER"), "PROJECT_SCOPE_MISMATCH", "policy.project"
        )
        self.assert_refuses(
            make_policy(base_sha="0" * 40),
            "STALE_BASE_SHA_PIN",
            "policy.base_sha",
        )

    def test_policy_booleans(self):
        self.assert_refuses(
            make_policy(collapse_whitespace=1),
            "POLICY_BOOLEAN_INVALID",
            "policy.collapse_whitespace",
        )
        self.assert_refuses(
            make_policy(strip_volatile_lines="no"),
            "POLICY_BOOLEAN_INVALID",
            "policy.strip_volatile_lines",
        )

    def test_policy_literals(self):
        self.assert_refuses(
            make_policy(volatile_literals="x"),
            "VOLATILE_LITERALS_SHAPE_INVALID",
            "policy.volatile_literals",
        )
        too_many = [f"lit-{i}" for i in range(mod.MAX_VOLATILE_LITERALS + 1)]
        self.assert_refuses(
            make_policy(strip_volatile_lines=True, volatile_literals=too_many),
            "TOO_MANY_VOLATILE_LITERALS",
            "policy.volatile_literals",
        )
        self.assert_refuses(
            make_policy(strip_volatile_lines=True, volatile_literals=["ok", "ok"]),
            "DUPLICATE_VOLATILE_LITERAL",
            "policy.volatile_literals[1]",
        )
        self.assert_refuses(
            make_policy(strip_volatile_lines=True, volatile_literals=[""]),
            "VOLATILE_LITERAL_INVALID",
            "policy.volatile_literals[0]",
        )
        self.assert_refuses(
            make_policy(strip_volatile_lines=False, volatile_literals=["x"]),
            "VOLATILE_LITERALS_INCOHERENT",
            "policy.volatile_literals",
        )

    def test_policy_integer_bounds(self):
        self.assert_refuses(
            make_policy(min_changed_lines=0),
            "MIN_CHANGED_LINES_INVALID",
            "policy.min_changed_lines",
        )
        self.assert_refuses(
            make_policy(min_changed_lines=True),
            "MIN_CHANGED_LINES_INVALID",
            "policy.min_changed_lines",
        )
        self.assert_refuses(
            make_policy(min_changed_lines=mod.MAX_CHANGED_LINES_THRESHOLD + 1),
            "MIN_CHANGED_LINES_INVALID",
            "policy.min_changed_lines",
        )
        self.assert_refuses(
            make_policy(min_change_ratio_bps=-1),
            "MIN_CHANGE_RATIO_INVALID",
            "policy.min_change_ratio_bps",
        )
        self.assert_refuses(
            make_policy(min_change_ratio_bps=mod.MAX_RATIO_BPS + 1),
            "MIN_CHANGE_RATIO_INVALID",
            "policy.min_change_ratio_bps",
        )
        self.assert_refuses(
            make_policy(max_snapshots=0),
            "MAX_SNAPSHOTS_INVALID",
            "policy.max_snapshots",
        )
        self.assert_refuses(
            make_policy(max_snapshots=mod.MAX_SNAPSHOTS + 1),
            "MAX_SNAPSHOTS_INVALID",
            "policy.max_snapshots",
        )


class SnapshotRefusalTests(unittest.TestCase):
    def assert_refuses(self, request, code, path=None):
        with self.assertRaises(mod.Refusal) as ctx:
            mod.filter_snapshots(request)
        self.assertEqual(ctx.exception.code, code)
        if path is not None:
            self.assertEqual(ctx.exception.path, path)

    def test_snapshots_shape_and_limit(self):
        self.assert_refuses(make_request(snapshots="x"), "SNAPSHOTS_SHAPE_INVALID", "snapshots")
        policy = make_policy(max_snapshots=1)
        req = make_request(
            policy=policy,
            snapshots=[
                make_snapshot("s1", 100, "a"),
                make_snapshot("s2", 200, "b"),
            ],
        )
        self.assert_refuses(req, "TOO_MANY_SNAPSHOTS", "snapshots")

    def test_snapshot_missing_and_unexpected_fields(self):
        snap = make_snapshot("s1", 100, "a")
        del snap["content_sha256"]
        self.assert_refuses(
            make_request(snapshots=[snap]), "SNAPSHOT_FIELDS_MISSING", "snapshots[0]"
        )
        snap = make_snapshot("s1", 100, "a")
        snap["extra"] = 1
        self.assert_refuses(
            make_request(snapshots=[snap]), "SNAPSHOT_FIELDS_UNEXPECTED", "snapshots[0]"
        )
        self.assert_refuses(
            make_request(snapshots=["nope"]), "SNAPSHOT_SHAPE_INVALID", "snapshots[0]"
        )

    def test_snapshot_id_invalid_and_duplicate(self):
        for bad in ("", "-x", "a b", "a" * 97, 12):
            snap = make_snapshot(bad, 100, "a")
            self.assert_refuses(
                make_request(snapshots=[snap]),
                "SNAPSHOT_ID_INVALID",
                "snapshots[0].id",
            )
        req = make_request(
            snapshots=[
                make_snapshot("same", 100, "a"),
                make_snapshot("same", 200, "b"),
            ]
        )
        self.assert_refuses(req, "DUPLICATE_SNAPSHOT_ID", "snapshots[1].id")

    def test_snapshot_time_invalid_and_order(self):
        for bad in (-1, "100", True, mod.MAX_EPOCH + 1, 1.5):
            snap = make_snapshot("s1", bad, "a")
            self.assert_refuses(
                make_request(snapshots=[snap]),
                "SNAPSHOT_TIME_INVALID",
                "snapshots[0].observed_at_epoch",
            )
        req = make_request(
            snapshots=[
                make_snapshot("s1", 200, "a"),
                make_snapshot("s2", 200, "b"),
            ]
        )
        self.assert_refuses(req, "SNAPSHOT_ORDER_INVALID", "snapshots[1].observed_at_epoch")
        req = make_request(
            snapshots=[
                make_snapshot("s1", 200, "a"),
                make_snapshot("s2", 100, "b"),
            ]
        )
        self.assert_refuses(req, "SNAPSHOT_ORDER_INVALID", "snapshots[1].observed_at_epoch")

    def test_snapshot_source_errors(self):
        self.assert_refuses(
            make_request(snapshots=[make_snapshot("s1", 100, "a", source="")]),
            "SNAPSHOT_SOURCE_INVALID",
            "snapshots[0].source",
        )
        self.assert_refuses(
            make_request(snapshots=[make_snapshot("s1", 100, "a", source="unknown.md")]),
            "UNKNOWN_SOURCE_PIN",
            "snapshots[0].source",
        )

    def test_snapshot_stale_sha_pin(self):
        req = make_request(
            snapshots=[
                make_snapshot("s1", 100, "a", pin_sha="5" * 64),
            ]
        )
        self.assert_refuses(req, "STALE_SHA_PIN", "snapshots[0].pin_sha256")

    def test_snapshot_pin_sha_format(self):
        req = make_request(snapshots=[make_snapshot("s1", 100, "a", pin_sha="nothex")])
        self.assert_refuses(req, "SNAPSHOT_PIN_SHA256_INVALID", "snapshots[0].pin_sha256")

    def test_snapshot_content_digest_mismatch(self):
        req = make_request(
            snapshots=[
                make_snapshot("s1", 100, "a", digest=sha_text("other")),
            ]
        )
        self.assert_refuses(
            req, "SNAPSHOT_CONTENT_DIGEST_MISMATCH", "snapshots[0].content_sha256"
        )

    def test_snapshot_content_sha256_format(self):
        req = make_request(snapshots=[make_snapshot("s1", 100, "a", digest="abc")])
        self.assert_refuses(
            req, "SNAPSHOT_CONTENT_SHA256_INVALID", "snapshots[0].content_sha256"
        )

    def test_snapshot_content_invalid_values(self):
        for bad in (b"bytes", 12, None):
            snap = make_snapshot("s1", 100, "a")
            snap["content"] = bad
            snap["content_sha256"] = sha_text("a")
            self.assert_refuses(
                make_request(snapshots=[snap]),
                "SNAPSHOT_CONTENT_INVALID",
                "snapshots[0].content",
            )

    def test_snapshot_content_control_and_nul_rejected(self):
        for bad in ("a\x00b", "a\x01b", "a\x7fb"):
            snap = make_snapshot("s1", 100, bad)
            self.assert_refuses(
                make_request(snapshots=[snap]),
                "SNAPSHOT_CONTENT_INVALID",
                "snapshots[0].content",
            )

    def test_snapshot_content_too_large(self):
        big = "a" * (mod.MAX_CONTENT_LENGTH + 1)
        snap = make_snapshot("s1", 100, big)
        self.assert_refuses(
            make_request(snapshots=[snap]),
            "SNAPSHOT_CONTENT_INVALID",
            "snapshots[0].content",
        )
        many_lines = "\n".join("x" for _ in range(mod.MAX_LINES + 1))
        snap = make_snapshot("s1", 100, many_lines)
        self.assert_refuses(
            make_request(snapshots=[snap]),
            "SNAPSHOT_CONTENT_TOO_LARGE",
            "snapshots[0].content",
        )

    def test_refusal_is_value_error(self):
        with self.assertRaises(ValueError):
            mod.filter_snapshots(make_request(schema="bad"))

    def test_refusal_message_contains_code_and_path(self):
        try:
            mod.filter_snapshots(make_request(schema="bad"))
        except mod.Refusal as exc:
            self.assertIn("ENVELOPE_SCHEMA_INVALID", str(exc))
            self.assertIn("request.schema", str(exc))


class DigestUtilityTests(unittest.TestCase):
    def test_canonical_json_sorted_compact(self):
        self.assertEqual(
            mod.canonical_json({"b": 1, "a": [2, 3]}), '{"a":[2,3],"b":1}'
        )

    def test_canonical_json_rejects_nan(self):
        with self.assertRaises(ValueError):
            mod.canonical_json({"value": float("nan")})

    def test_provenance_digest_stable(self):
        value = {"z": 1, "a": {"y": 2, "x": 3}}
        self.assertEqual(mod.provenance_digest(value), mod.provenance_digest(dict(value)))
        self.assertRegex(mod.provenance_digest(value), r"^[0-9a-f]{64}$")

    def test_report_digest_shape_refusal(self):
        with self.assertRaises(mod.Refusal) as ctx:
            mod.report_digest([])
        self.assertEqual(ctx.exception.code, "REPORT_SHAPE_INVALID")

    def test_report_digest_not_canonical_refusal(self):
        with self.assertRaises(mod.Refusal) as ctx:
            mod.report_digest({"bad": object()})
        self.assertEqual(ctx.exception.code, "REPORT_NOT_CANONICAL")

    def test_limits_declared(self):
        self.assertTrue(any("NO_NETWORK" in item for item in mod.LIMITS))
        self.assertTrue(any("FAIL_CLOSED" in item for item in mod.LIMITS))
        self.assertTrue(any("UNKNOWN_WHEN_ABSENT" in item for item in mod.LIMITS))


class NoSideEffectTests(unittest.TestCase):
    def test_module_source_has_no_network_or_io_calls(self):
        source = pathlib.Path(mod.__file__).read_text(encoding="utf-8")
        for forbidden in (
            "import socket",
            "import urllib",
            "import http",
            "import subprocess",
            "urlopen",
            "requests.",
            "os.system",
            "open(",
        ):
            self.assertNotIn(forbidden, source)
        for name in ("socket", "urllib", "http", "subprocess", "os", "time", "random"):
            self.assertNotIn(name, vars(mod))

    def test_deterministic_across_runs(self):
        req = make_request(
            policy=make_policy(min_changed_lines=1, min_change_ratio_bps=500),
            snapshots=[
                make_snapshot("s1", 100, "a\nb\nc\nd\n"),
                make_snapshot("s2", 200, "a\nb\nc\nX\n"),
                make_snapshot("s3", 300, "a\nb\nc\nX\n"),
            ],
        )
        reports = [mod.filter_snapshots(copy.deepcopy(req)) for _ in range(3)]
        rendered = {mod.render_json(r) for r in reports}
        self.assertEqual(len(rendered), 1)
        self.assertEqual(len({r["report_sha256"] for r in reports}), 1)


if __name__ == "__main__":
    unittest.main()
