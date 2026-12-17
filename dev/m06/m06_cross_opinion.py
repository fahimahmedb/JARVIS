"""M06 independent assurance of the detached M04 opinion, fixture data only.

Run at the root of the exact 28-blob closure referenced in the M02 receipt.
The real M03 signed Store and M04 reader/checkpoint remain unmodified. No network.
"""
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
from unittest.mock import patch

from dev.m04 import signed_advice_restart_fixture as fixture
from dev.m04.bound_advice_checkpoint import recover_view
from jarvis.core import Store, Refusal, canonical
from jarvis.model import strict_json


def must(condition):
    if not condition:
        raise AssertionError("independent qualification assertion failed")


def pins(root):
    return strict_json((root / "controller-pins").read_bytes())


def state(root):
    return strict_json((root / "state").read_bytes())


def read(root):
    return fixture.current_read(root, state(root), root / "native.db", root / "fixtures", no_io=True)


def work(root, variant):
    root.mkdir(mode=0o700)
    original_make = fixture.make
    # Change only the input generator. The worker runs in another interpreter
    # with unmodified source. Both fixture inputs have equal literal counts.
    with patch.object(fixture, "make", lambda where, **_: original_make(where, mode=variant)):
        _, _, st = fixture.initial(root)
    worker = fixture.fork("after", root)
    must(worker.returncode == -signal.SIGKILL)
    checkout = Path(st["checkout"]).resolve(strict=True)
    must(checkout != root and checkout.is_relative_to(root))
    shutil.rmtree(checkout)


def measure(root):
    with Store(root / "native.db", root / "fixtures") as store:
        leased = store.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0]
        record = store.db.execute("SELECT evidence FROM receipts").fetchall()
        if len(record) != 1:
            raise AssertionError("expected one receipt")
        return {"leases": leased, "receipts": len(record), "status": store.status(), "receipt": record[0][0]}


def boundary(target, origin, mode):
    target = target.resolve()
    origin = origin.resolve()
    expected = pins(target)
    current = read(target)
    count = lambda: read(target) == current
    input_paths = {
        "bytes_and_pin_match_target": target,
        "other_opinion_same_counts": origin,
        "other_opinion_and_other_sidecar": origin,
    }
    input_path = input_paths[mode]
    if mode == "other_opinion_and_other_sidecar":
        # KEEP target authority and authenticated readback; switching only a
        # detached archive does not select another task or recipient context.
        expected = pins(origin)
    raw = (input_path / "sealed-checkpoint").read_bytes()
    try:
        v = recover_view(raw, **expected, read_current_result=lambda: read(target), may_release=count)
    except Refusal:
        return {"visible": False, "decision": None}
    return {"visible": True, "decision": v["decision"]}


def new_process(target, origin, mode):
    p = subprocess.run([sys.executable, "-B", __file__, mode, str(target), str(origin)],
                       stdin=subprocess.DEVNULL, capture_output=True, check=True, timeout=16)
    return json.loads(p.stdout)


def main():
    if len(sys.argv) == 4:
        print(canonical(boundary(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[1])))
        return
    must(len(sys.argv) == 1)
    os.umask(0o077)
    expected = {
        "copy": "USAGE_REEL_NON_ETABLI",
        "contradiction": "ABSTENTION_SUR_PREUVES_CONTRADICTOIRES",
    }
    with tempfile.TemporaryDirectory(prefix="m06-scope-check-") as tmp:
        base = Path(tmp).resolve()
        left, right = base / "copy", base / "contradiction"
        for root in (left, right):
            work(root, root.name)
        rr = [read(root) for root in (left,right)]
        pp = [pins(root) for root in (left,right)]
        must(rr[0]["result"] == rr[1]["result"])
        must(pp[0]["trusted_lease"]["task_id"] != pp[1]["trusted_lease"]["task_id"])
        must(pp[0]["trusted_receipt_sha256"] != pp[1]["trusted_receipt_sha256"])
        must(pp[0]["trusted_observation_sha256"] != pp[1]["trusted_observation_sha256"])
        stable = {root: measure(root) for root in (left, right)}
        checks = {}
        for target, origin in ((left, right), (right, left)):
            good = new_process(target, origin, "bytes_and_pin_match_target")
            must(good == {"visible": True, "decision": expected[target.name]})
            checks[target.name] = {"positive": good, "refusals": {}}
            for mode in ("other_opinion_same_counts", "other_opinion_and_other_sidecar"):
                rejected = new_process(target, origin, mode)
                must(rejected == {"visible": False, "decision": None})
                checks[target.name]["refusals"][mode] = rejected
            must(new_process(target, origin, "bytes_and_pin_match_target") == good)
        for root, initial in stable.items():
            must(initial == measure(root))
            must(initial["leases"] == initial["receipts"] == 1)
        print(canonical({"scope":"ISOLATED_DEV_AUTHENTICATED_READBACK_TO_COMPANION",
                         "equal_literal_fields": rr[0]["result"], "checks": checks,
                         "leases_per_store": 1, "receipts_per_store": 1,
                         "second_effect": False, "source_removed_for_both": True,
                         "model_calls": 0, "transport_exercised": False}))


if __name__ == "__main__":
    main()
