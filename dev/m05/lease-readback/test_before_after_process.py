"""Verify the collection boundary with a separate synthetic process; no daemon."""
import contextlib
import io
import json
import os
import signal
import subprocess
import sys
import unittest

from before_after_peer import close_witness, compare_dry
from peer_identity_admission_evidence import classify
from test_before_after_peer import AFTER, CAND, DELTA, ORIG, START, TOKEN, frame


CHILD = """
import os, sys, time
from pathlib import Path
assert os.environ == {"LC_ALL":"C"}
assert str(Path("/proc/self/fd/1").readlink()) == "/dev/null"
assert str(Path("/proc/self/fd/2").readlink()).startswith("pipe:[")
for piece in iter(lambda: os.read(0, 4096), b""):
    os.write(2, piece)
os.write(1, b'FAKE-STDOUT-NEVER-SHOWN')
if sys.argv[1] == "stall":
    time.sleep(120)
if sys.argv[1] == "fail":
    raise ValueError("FAKE-EXCEPTION-SECRET")
"""


def run_fixture(mode, frames):
    assert mode in {"normal", "fail", "stall"}
    # The child has a fixed, embedded program and isolated environment.
    # This is not a generic launcher; no real client or command argument.
    post = dict(original=ORIG, original_prefs={"ShieldsUp": True},
                candidate=CAND, candidate_prefs={"ShieldsUp": True},
                netmap=AFTER, serve={}, funnel={}, lock_view={"Enabled": False},
                captured_utc="2026-12-18T19:42:00+00:00", classify_identity=classify)
    child = subprocess.Popen([sys.executable, "-IB", "-c", CHILD, mode],
                             stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                             stderr=subprocess.PIPE, start_new_session=True,
                             env={"LC_ALL": "C"}, close_fds=True)
    label = "NO_CAPTURE"
    reaped, closed = False, False
    got = close_witness()
    try:
        # Fixed tiny buffer, below the Linux PIPE_BUF minimum; no unbounded write.
        synthetic = b'MapRequest: ' + json.dumps({"fixture": TOKEN}).encode() + b'\n'
        synthetic += b"".join(frame(m) for m in frames)
        assert len(synthetic) <= 4096
        child.stdin.write(synthetic)
        child.stdin.close()
        got = compare_dry(child.stderr.fileno(), timeout_s=(0.2 if mode == "stall" else 3), **post)
        try:
            rc = child.wait(timeout=0.15)
        except subprocess.TimeoutExpired:
            label = "TIMEOUT_REAPED"
        else:
            label = "EXITED_NONZERO" if rc else "EXITED_ZERO"
    finally:
        if child.poll() is None:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        child.wait(timeout=3)
        child.stdin.close()
        child.stderr.close()
        reaped, closed = child.returncode is not None, child.stdin.closed and child.stderr.closed
    if label != "EXITED_ZERO":
        got = close_witness()
        got["finding"] = "CAPTURE_WORKER_NOT_CLEANLY_COMPLETED"
    got.update(process=label, process_reaped=reaped, private_pipes_closed=closed)
    return got


class Cases(unittest.TestCase):
    def checked(self, mode, frames):
        with contextlib.redirect_stderr(io.StringIO()) as err, contextlib.redirect_stdout(io.StringIO()) as out:
            result = run_fixture(mode, frames)
        self.assertFalse(out.getvalue() or err.getvalue())
        encoded = json.dumps(result, sort_keys=True)
        for word in (TOKEN, "FAKE-STDOUT", "FAKE-EXCEPTION", "100.64", "nodekey:", "synthetic-"):
            self.assertNotIn(word, encoded)
        self.assertTrue(result["process_reaped"] and result["private_pipes_closed"])
        self.assertFalse(result["opened_route"] or result["network_configuration_changed"] or result["may_open_route"])
        return result

    def test_denial_of_retrieval_never_requires_route(self):
        a = self.checked("normal", [START])
        self.assertEqual(a["finding"], "CONTROL_DID_NOT_DELIVER_PHONE_DURING_OBSERVED_WINDOW")

    def test_private_child_receives_real_pipe_and_delivers_delta(self):
        b = self.checked("normal", [START, DELTA])
        self.assertEqual(b["finding"], "DELIVERED_BY_CONTROL_BUT_MISSING_AFTER_CLIENT")

    def test_process_error_never_returns_a_cause_even_after_valid_frames(self):
        b = self.checked("fail", [START, DELTA])
        self.assertEqual(b["finding"], "CAPTURE_WORKER_NOT_CLEANLY_COMPLETED")
        self.assertEqual(b["process"], "EXITED_NONZERO")

    def test_stalled_process_is_terminated_and_never_credits_absence(self):
        a = self.checked("stall", [START])
        self.assertEqual(a["finding"], "CAPTURE_WORKER_NOT_CLEANLY_COMPLETED")
        self.assertEqual(a["process"], "TIMEOUT_REAPED")


if __name__ == "__main__":
    unittest.main()
