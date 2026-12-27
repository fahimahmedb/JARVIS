"""Pure admission decision kernel extracted from learning_probe.admitted()."""
import math
import numbers

_REQUIRED_KEYS = frozenset({"stop_present", "policy", "busy_turns", "busy_trials"})
_POLICY_KEYS = frozenset({"enabled", "until", "epoch"})


def _validate_policy(policy):
    if not isinstance(policy, dict):
        return "POLICY_INVALID"
    if not _POLICY_KEYS.issubset(policy):
        return "POLICY_INCOMPLETE"
    if not isinstance(policy["enabled"], bool):
        return "POLICY_ENABLED_TYPE"
    until = policy["until"]
    if not isinstance(until, numbers.Real) or isinstance(until, bool):
        return "POLICY_UNTIL_TYPE"
    if not math.isfinite(until):
        return "POLICY_UNTIL_NOT_FINITE"
    epoch = policy["epoch"]
    if isinstance(epoch, bool) or not isinstance(epoch, numbers.Integral):
        return "EPOCH_TYPE"
    if epoch <= 0:
        return "EPOCH_INVALID"
    return None


def probe_admission(snapshot, now):
    """Return (epoch, reason). epoch is int>0 on admission else None.

    Pure function mirroring learning_probe.admitted() without SQLite.
    """
    if not isinstance(snapshot, dict):
        return (None, "SNAPSHOT_TYPE")
    if not _REQUIRED_KEYS.issubset(snapshot):
        return (None, "SNAPSHOT_INCOMPLETE")
    if not isinstance(now, numbers.Real) or isinstance(now, bool):
        return (None, "NOW_TYPE")
    if not math.isfinite(now):
        return (None, "NOW_NOT_FINITE")

    stop_present = snapshot["stop_present"]
    if not isinstance(stop_present, bool):
        return (None, "STOP_TYPE")

    busy_turns = snapshot["busy_turns"]
    if not isinstance(busy_turns, numbers.Integral) or isinstance(busy_turns, bool):
        return (None, "BUSY_TURNS_TYPE")
    if busy_turns < 0:
        return (None, "BUSY_TURNS_NEGATIVE")

    busy_trials = snapshot["busy_trials"]
    if not isinstance(busy_trials, numbers.Integral) or isinstance(busy_trials, bool):
        return (None, "BUSY_TRIALS_TYPE")
    if busy_trials < 0:
        return (None, "BUSY_TRIALS_NEGATIVE")

    err = _validate_policy(snapshot["policy"])
    if err:
        return (None, err)

    if stop_present:
        return (None, "STOP_PRESENT")

    policy = snapshot["policy"]
    if not policy["enabled"]:
        return (None, "POLICY_DISABLED")
    if policy["until"] <= now:
        return (None, "POLICY_EXPIRED")

    if busy_turns > 0:
        return (None, "BUSY_TURNS")
    if busy_trials > 0:
        return (None, "BUSY_TRIALS")

    return (policy["epoch"], "ADMITTED")
