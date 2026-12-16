#!/usr/bin/env python3
"""Synthetic Q10 witness: reconcile ambiguous mutation timeouts before retry.

Protocol fixture only. It does not call JARVIS, GitHub, Oracle, Hermes,
a real provider, or any network endpoint.
"""
from __future__ import annotations

import platform


class SimulatedRemote:
    def __init__(self) -> None:
        self.state: dict[str, str] = {}
        self.effects: list[str] = []
        self.submit_calls = 0
        self.status_unavailable = False

    def submit(self, operation_key: str, outcome: str) -> str:
        self.submit_calls += 1
        # Idempotency is modeled only for exact reuse of the same key.
        if operation_key in self.state:
            return self.state[operation_key]
        if outcome == "commit_then_timeout":
            self.state[operation_key] = "COMMITTED"
            self.effects.append(operation_key)
            raise TimeoutError("response lost after remote commit")
        if outcome == "pending_then_timeout":
            self.state[operation_key] = "PENDING"
            raise TimeoutError("response lost while operation remains pending")
        if outcome == "reject_without_effect_then_timeout":
            self.state[operation_key] = "REJECTED_NO_EFFECT"
            raise TimeoutError("response lost after definitive no-effect rejection")
        raise ValueError(outcome)

    def read_status(self, operation_key: str) -> str:
        if self.status_unavailable:
            raise OSError("status endpoint unavailable")
        return self.state.get(operation_key, "NOT_FOUND")

    def complete_pending(self, operation_key: str) -> None:
        assert self.state.get(operation_key) == "PENDING"
        self.state[operation_key] = "COMMITTED"
        self.effects.append(operation_key)


def submit_with_lost_response(remote: SimulatedRemote, key: str, outcome: str) -> None:
    try:
        remote.submit(key, outcome)
    except TimeoutError:
        pass


def decision_after_timeout(status: str, *, terminality_proven: bool) -> str:
    if status == "COMMITTED":
        return "NO_RETRY_COMMITTED"
    if status == "PENDING":
        return "WAIT_AND_RECONCILE"
    if status in {"NOT_FOUND", "REJECTED_NO_EFFECT"} and terminality_proven:
        return "REASSESS_ONLY_AFTER_CAUSE_AND_PROVIDER_CONTRACT_CHECK"
    return "HOLD_UNKNOWN_NO_RETRY"


def check(name: str, condition: bool) -> None:
    if not condition:
        raise AssertionError(name)
    print(f"PASS {name}")


def main() -> int:
    # 1. Remote commit succeeded but the response timed out.
    remote = SimulatedRemote()
    submit_with_lost_response(remote, "op-committed", "commit_then_timeout")
    decision = decision_after_timeout(
        remote.read_status("op-committed"), terminality_proven=True
    )
    check("commit_timeout_reconciles_to_committed", decision == "NO_RETRY_COMMITTED")
    check("commit_timeout_has_exactly_one_effect", len(remote.effects) == 1)
    check("commit_timeout_has_no_automatic_resubmit", remote.submit_calls == 1)

    # 2. A pending operation is not retried; it is reconciled again.
    remote = SimulatedRemote()
    submit_with_lost_response(remote, "op-pending", "pending_then_timeout")
    decision = decision_after_timeout(
        remote.read_status("op-pending"), terminality_proven=False
    )
    check("pending_timeout_waits_without_retry", decision == "WAIT_AND_RECONCILE")
    check("pending_timeout_has_zero_effects_before_completion", len(remote.effects) == 0)
    check("pending_timeout_has_no_automatic_resubmit", remote.submit_calls == 1)
    remote.complete_pending("op-pending")
    decision = decision_after_timeout(
        remote.read_status("op-pending"), terminality_proven=True
    )
    check("later_reconciliation_observes_commit", decision == "NO_RETRY_COMMITTED")
    check("pending_path_completes_once", len(remote.effects) == 1)

    # 3. A failed status read is UNKNOWN, not permission to retry.
    remote = SimulatedRemote()
    submit_with_lost_response(remote, "op-status-fails", "commit_then_timeout")
    remote.status_unavailable = True
    try:
        status = remote.read_status("op-status-fails")
    except OSError:
        status = "UNKNOWN"
    decision = decision_after_timeout(status, terminality_proven=False)
    check("status_read_failure_holds_unknown", decision == "HOLD_UNKNOWN_NO_RETRY")
    check("unknown_status_does_not_add_effect", len(remote.effects) == 1)
    check("unknown_status_has_no_automatic_resubmit", remote.submit_calls == 1)

    # 4. NOT_FOUND without provider finality may be eventual-consistency lag.
    decision = decision_after_timeout("NOT_FOUND", terminality_proven=False)
    check("nonfinal_not_found_is_not_retry_authority", decision == "HOLD_UNKNOWN_NO_RETRY")

    # 5. A proven no-effect rejection permits reassessment, never blind retry.
    remote = SimulatedRemote()
    submit_with_lost_response(
        remote, "op-rejected", "reject_without_effect_then_timeout"
    )
    decision = decision_after_timeout(
        remote.read_status("op-rejected"), terminality_proven=True
    )
    check(
        "terminal_no_effect_requires_reassessment_not_blind_retry",
        decision == "REASSESS_ONLY_AFTER_CAUSE_AND_PROVIDER_CONTRACT_CHECK",
    )
    check("terminal_rejection_has_no_remote_effect", len(remote.effects) == 0)

    # 6. Counterexample: retrying with a fresh key after ambiguous timeout
    # creates a second effect. This is intentionally the unsafe path.
    remote = SimulatedRemote()
    submit_with_lost_response(remote, "op-original", "commit_then_timeout")
    submit_with_lost_response(remote, "op-fresh-retry-key", "commit_then_timeout")
    check("fresh_key_retry_counterexample_duplicates_effect", len(remote.effects) == 2)

    # 7. Same-key deduplication works only under this fixture's explicit
    # provider contract; do not generalize it to an unqualified real provider.
    remote = SimulatedRemote()
    submit_with_lost_response(remote, "op-idempotent", "commit_then_timeout")
    repeated = remote.submit("op-idempotent", "commit_then_timeout")
    check("same_key_deduplicates_under_fixture_contract", repeated == "COMMITTED")
    check("same_key_fixture_effect_count_is_one", len(remote.effects) == 1)

    print("RESULT=PASS_SCOPE_Q10_SYNTHETIC_TIMEOUT_RECONCILIATION_17_ASSERTIONS")
    print(f"RUNTIME=CPython {platform.python_version()} {platform.system()} {platform.machine()}")
    print("SCOPE=synthetic fixture only; no JARVIS source, provider, network, host, or shared state")
    return 0


if __name__ == "__main__":
    main()
