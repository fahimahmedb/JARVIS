"""M04 author regression for a pinned, retrospective document assessment."""
from copy import deepcopy
import unittest

from dev.m04.decision_read_scope import decide, decide_retrospective
from dev.m04.decision_read_scope_lock import raw
from dev.m04.retrospective_read_lock import AT, INDEX, CASES, event, inputs
from jarvis.core import Refusal, canonical, digest


def compare(name, source, expected, admitted_reads):
    request, pieces = inputs(source)
    calls = []

    def load(ref):
        calls.append(ref)
        if ref not in admitted_reads:
            raise AssertionError(f"unnecessary read in {name}")
        return pieces[ref]

    encoded = raw(request)
    result = decide_retrospective(encoded, digest(encoded), load, lambda: True)
    assert result["action"] == expected and calls == admitted_reads and len(calls) <= 1
    assert result["citation"] == (calls[0] if calls else None)
    assert result["service_now"] == "NON_VERIFIE" and result["known_at_original_time"] == "NON_ETABLI"
    assert result["scope"] == "RETROSPECTIVE_EVIDENCE_ONLY"
    assert result["permit_act_now"] is result["permit_deploy"] is False
    assert result["cutoff"] == AT and result["index_observed_at"] == INDEX

    old = raw({k: v for k, v in request.items() if k != "index_observed_at"})
    replay = []
    try:
        prior = decide(old, digest(old), lambda x: replay.append(x) or pieces[x], lambda: True, mode="scoped")
    except Refusal:
        assert any(row["observed_at"] > AT for row in source) and not replay
        prior = {"status": "NOT_AN_AS_OF_INDEX", "reads": 0}
    else:
        assert not any(row["observed_at"] > AT for row in source)
        assert replay == calls and result["action"] == prior["action"]
        prior = {"status": "SAME_DECISION", "reads": len(replay)}
    return {"retrospective": result, "admitted_reads": len(calls), "strict_snapshot_only": prior}


class Retro(unittest.TestCase):
    def setUp(self):
        self.request, self.pieces = inputs(CASES["later_failure_not_evidence_at_cutoff"][0])
        self.reads = []

    def load(self, ref):
        self.reads.append(ref)
        return self.pieces[ref]

    def choose(self, request=None, *, right=lambda: True, pin=None):
        encoded = raw(self.request if request is None else request)
        return decide_retrospective(encoded, pin or digest(encoded), self.load, right)

    def test_six_frozen_cases(self):
        for name, args in CASES.items():
            with self.subTest(case=name):
                compare(name, *args)

    def test_event_cannot_be_after_the_attested_index_snapshot(self):
        r, _ = inputs((event("E01", "2026-12-17T18:00:01Z", "PASS"),))
        with self.assertRaises(Refusal):
            self.choose(r)
        self.assertEqual(self.reads, [])

    def test_index_preceding_requested_cutoff_and_unpinned_header(self):
        untrusted = {**self.request, "index_observed_at": "2026-12-17T13:59:59Z"}
        with self.assertRaises(Refusal):
            self.choose(untrusted)
        actual_pin = digest(raw(self.request))
        with self.assertRaises(Refusal):
            self.choose({**self.request, "index_observed_at": "2026-12-17T19:00:00Z"}, pin=actual_pin)
        self.assertEqual(self.reads, [])

    def test_invalid_later_metadata_not_hidden(self):
        invalid = deepcopy(self.request)
        invalid["offers"][1]["sha256"] = "not-a-fingerprint"
        with self.assertRaises(Refusal):
            self.choose(invalid)
        self.assertEqual(self.reads, [])

    def test_wrong_document_bytes_at_eligible_slot_not_replaced(self):
        self.pieces["E01"] = self.pieces["E02"]
        with self.assertRaises(Refusal):
            self.choose()
        self.assertEqual(self.reads, ["E01"])

    def test_right_ends_at_actual_read(self):
        right = iter((True, True, False))
        with self.assertRaises(Refusal):
            self.choose(right=lambda: next(right))
        self.assertEqual(self.reads, ["E01"])

    def test_distinct_snapshot_format_does_not_silently_change_strict_mode(self):
        encoded = raw(self.request)
        with self.assertRaises(Refusal):
            decide(encoded, digest(encoded), self.load, lambda: True, mode="scoped")
        self.assertEqual(self.reads, [])


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run the author regression with assertions enabled")
    print(canonical(dict(scope="FIXTURE_SYNTHETIQUE_DEV", cases={n: compare(n,*c) for n,c in CASES.items()},
                         same_one_read_budget=True, no_later_document_read=True,
                         observed_now_not_known_then=True, no_deployment_or_present_status=True,
                         no_model=True, independently_evaluated=False)))
