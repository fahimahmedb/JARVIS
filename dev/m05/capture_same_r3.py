"""Take two synthetic R3 delivery specimens from the unchanged candidate M03."""
import json
import sys
from unittest.mock import patch

from jarvis import dashboard
from jarvis.core import digest
from jarvis.model import strict_json
from tools.m03_document_cycle_dev import run

SYNTHETIC_WIRE = "978b121f737a056f5ec31de0e59815d2c53b088db35b3d56267af9fc21ee41d3"


def capture():
    render = dashboard.render_consultation
    pairs, attempt_pins = [], []
    for _ in range(2):
        observed = []

        def observe(selected, **options):
            rendered = render(selected, **options)
            raw = selected["projection"].encode("utf-8")
            observed.append(dict(document=strict_json(raw), document_sha256=digest(raw)))
            return rendered

        with patch.object(dashboard, "render_consultation", side_effect=observe):
            report, _, _ = run(compare=True, capture=True)
        proof = report["service"]
        assert report["events"].count("LEASED") == 1
        assert report["local_check"]["reason"] == "D04_DEV_LOCAL_CHECK_ONLY"
        assert proof["live_mission_finish"] == "NOT_EXECUTED" and proof["observations"] == 8
        assert proof["wire_sha256"] == SYNTHETIC_WIRE and proof["selected_path"] == "docs/a.txt"
        assert report["readback"]["attempt_id"] == proof["attempt_id"]
        observed_pair, = observed
        assert observed_pair["document_sha256"] == proof["wire_sha256"]
        pairs.append(observed_pair)
        attempt_pins.append({k: proof[k] for k in ("attempt_id", "review_sha256")})
    assert pairs[0] == pairs[1]
    assert all(attempt_pins[0][k] != attempt_pins[1][k] for k in attempt_pins[0])
    return {"case": "SYNTHETIC_R3_TWO_CYCLES_ONLY", "document": pairs[0], "attempts": attempt_pins}


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Run this DEV fixture without optimisation")
    sys.stdout.buffer.write(json.dumps(capture(), ensure_ascii=False, separators=(",", ":")).encode())
