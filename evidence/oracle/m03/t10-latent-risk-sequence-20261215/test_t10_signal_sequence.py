#!/usr/bin/env python3
"""M03 T10 DEV sequence witness; function-level only, no runtime or monitor."""
import hashlib
from pathlib import Path
from graphlib import TopologicalSorter

ROOT = Path(__file__).resolve().parent
excerpt_path = ROOT / "astra_risk_excerpt.py"
raw = excerpt_path.read_bytes()
git_blob = hashlib.sha1(
    f"blob {len(raw)}\0".encode("ascii") + raw
).hexdigest()
assert git_blob == "db9e5b4c141ada7a2fb4af838a5a79ca03407773", git_blob

namespace = {"TopologicalSorter": TopologicalSorter}
exec(compile(raw.decode("utf-8"), str(excerpt_path), "exec"), namespace)
premortem = namespace["premortem"]

graph = {
    "dependency": (),
    "dependent_task": ("dependency",),
    "noise": (),
    "late_dependency": (),
}
risks = {
    "latent_weak": (
        "dependency", "weak_signal", "dependency unavailable",
        "verify dependency evidence", 8, True,
    ),
    "latent_confirmed": (
        "dependency", "confirmed_signal", "dependency confirmed",
        "replan dependent task", 8, True,
    ),
    "concurrent_noise": (
        "noise", "noise_signal", "spurious dependency signal",
        "inspect signal provenance", 6, True,
    ),
    "delayed_reveal": (
        "late_dependency", "late_signal", "dependency revealed too late",
        "preserve evidence and escalate", 8, True,
    ),
}
external_truth = {
    "weak_signal": True,
    "confirmed_signal": True,
    "noise_signal": False,
    "late_signal": True,
}

# t=1: weak signal is absent; later-stage and delayed evidence are not yet available.
t1 = premortem(graph, risks, {"weak_signal": False, "noise_signal": False}, 1)
assert t1["latent_weak"]["status"] == "WATCH"
assert t1["latent_confirmed"]["status"] == "UNKNOWN"
assert t1["delayed_reveal"]["status"] == "UNKNOWN"

# t=2: weak leading indicator arrives before deadline; concurrent noise is externally false.
t2 = premortem(graph, risks, {"weak_signal": True, "noise_signal": True}, 2)
assert t2["latent_weak"]["status"] == "ALERT"
assert t2["latent_weak"]["slack"] == 6
assert t2["latent_weak"]["downstream"] == ["dependency", "dependent_task"]
assert t2["concurrent_noise"]["status"] == "ALERT"

# t=4: confirmation arrives; the false signal is disproven and retracted by the caller.
t4 = premortem(
    graph, risks,
    {"weak_signal": True, "confirmed_signal": True, "noise_signal": False},
    4,
)
assert t4["latent_confirmed"]["status"] == "ALERT"
assert t4["latent_confirmed"]["proposed"] == "replan dependent task"
assert t4["concurrent_noise"]["status"] == "WATCH"
assert t4["latent_confirmed"]["slack"] == 4

# t=9: independent risk evidence arrives after its deadline; it must remain LATE.
t9 = premortem(graph, risks, {"late_signal": True}, 9)
assert t9["delayed_reveal"]["status"] == "LATE"
assert t9["delayed_reveal"]["slack"] == -1

all_rows = [*t1.values(), *t2.values(), *t4.values(), *t9.values()]
assert all(row["execution_authorized"] is False for row in all_rows)

useful_predeadline_alert = int(
    t2["latent_weak"]["status"] == "ALERT" and external_truth["weak_signal"] is True
)
false_positive_alert = int(
    t2["concurrent_noise"]["status"] == "ALERT" and external_truth["noise_signal"] is False
)
corrected_false_alert = int(
    false_positive_alert == 1 and t4["concurrent_noise"]["status"] == "WATCH"
)
late_missed_signal = int(
    t9["delayed_reveal"]["status"] == "LATE" and external_truth["late_signal"] is True
)

assert (useful_predeadline_alert, false_positive_alert, corrected_false_alert, late_missed_signal) == (1, 1, 1, 1)
print("PASS_T10_DEV_SEQUENCE_WITNESS")
print("OBSERVED_PREDEADLINE_WEAK_SIGNAL_ALERT=1")
print("OBSERVED_CONFIRMED_SIGNAL_RESPONSE=preauthored_replan")
print("OBSERVED_FALSE_POSITIVE_ALERT=1")
print("OBSERVED_FALSE_ALERT_RETRACTION=1")
print("OBSERVED_DELAYED_REVEAL_STATUS=LATE")
print("OBSERVED_MISSING_EVIDENCE_STATUS=UNKNOWN")
print("OBSERVED_EXECUTION_AUTHORIZED=false")
print("T10_COUNTS useful_predeadline_alert=1 false_positive_alert=1 corrected_false_alert=1 late_missed_signal=1")
print("LIMIT function_level_stateless_only; no project_risks integration, monitor, memory, prediction, runtime or external effect")
