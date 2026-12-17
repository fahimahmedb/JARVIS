"""M01 handoff check: offline only. Reads no files, sockets, env vars or credentials.

The values supplied to this checker are observations, not permissions. It never
starts an OCI instance, changes a connector, opens a session or runs C1.
Run the built-in controls: python3 -IB verify_readiness.py
"""

from dataclasses import dataclass, replace
from unittest import TestCase, main


def access_next(*, connector, oci, existing_owner_session=False,
                current_exact_read=False, effective_refusal=False):
    """What evidence to request next, not an instruction to connect or retry."""
    if effective_refusal:
        return "STOP_REFUSED_ROUTE"
    if oci in {"STOPPED", "TERMINATED"}:
        if current_exact_read or existing_owner_session or connector == "ONLINE":
            return "RECONCILE_CONFLICTING_OBSERVATIONS"
        if oci == "STOPPED":
            return "OWNER_DECISION_ON_START_SEPARATE_FROM_C1"
        return "BLOCK_NO_EXISTING_INSTANCE"
    if current_exact_read:
        return "NO_OWNER_ACTION_FOR_CURRENT_READ"
    if connector == "ONLINE":
        return "CHECK_ONLY_EXISTING_AUTHORIZED_READ_ROUTE"
    if existing_owner_session:
        return "OWNER_REPORT_EXISTING_GUEST_SESSION"
    if oci == "RUNNING":
        return "NEED_PREEXISTING_AUTHORIZED_GUEST_ROUTE"
    if oci in {"STARTING", "STOPPING", "PROVISIONING"}:
        return "WAIT_FOR_STABLE_OCI_STATUS"
    return "OWNER_REPORT_OCI_STATE_OR_EXISTING_GUEST_SESSION"


# From the pinned no-model candidate, not C2 thresholds.
MIN_MEM_KIB = 7 * 1024**2
RESERVE_BYTES = 18_000_000 * 1024 + 2 * 1024**3
EXPANDED_BYTES = 250 * 1024**2
LOG_BYTES = 2 * 128 * 1024**2


@dataclass(frozen=True)
class LotEvidence:
    same_lot_current: bool = False
    exact_guest_verified: bool = False
    caller_existing_authority_verified: bool = False
    owner_admitted_exact_subject: bool = False
    distinct_review_verified: bool = False
    no_incompatible_load_verified: bool = False
    four_exact_paths_verified: bool = False
    model_free_candidate_verified: bool = False
    applicable_stop_or_refusal: bool = False
    mem_available_kib: int | None = None
    same_exact_fs: bool | None = None
    dedicated_home_free_bytes: int | None = None
    evidence_fs_free_bytes: int | None = None


def lot_missing(ev):
    """Return precise missing evidence. Empty never grants authority or runs anything."""
    if ev.applicable_stop_or_refusal:
        return ("STOP_EFFECTIVE",)

    requirements = {
        "FRESH_SAME_LOT_MEASUREMENT": ev.same_lot_current,
        "EXACT_ORACLE_HOST_IDENTITY": ev.exact_guest_verified,
        "EXISTING_CALLER_AUTHORITY": ev.caller_existing_authority_verified,
        "OWNER_EXPLICIT_LOT_ADMISSION": ev.owner_admitted_exact_subject,
        "DISTINCT_REVIEW": ev.distinct_review_verified,
        "NO_INCOMPATIBLE_LOAD": ev.no_incompatible_load_verified,
        "EXACT_FOUR_READONLY_INPUTS": ev.four_exact_paths_verified,
        "PINNED_NO_MODEL_CANDIDATE": ev.model_free_candidate_verified,
    }
    missing = [name for name, result in requirements.items() if result is not True]

    def at_least(value, minimum):
        return type(value) is int and value >= minimum

    if not at_least(ev.mem_available_kib, MIN_MEM_KIB):
        missing.append("HOST_MEM_AVAILABLE")
    if ev.same_exact_fs is True:
        if not at_least(ev.dedicated_home_free_bytes, RESERVE_BYTES + EXPANDED_BYTES + LOG_BYTES):
            missing.append("EXACT_SHARED_FS_FREE")
    elif ev.same_exact_fs is False:
        if not at_least(ev.dedicated_home_free_bytes, RESERVE_BYTES + EXPANDED_BYTES):
            missing.append("EXACT_DEDICATED_FS_FREE")
        if not at_least(ev.evidence_fs_free_bytes, RESERVE_BYTES + LOG_BYTES):
            missing.append("EXACT_EVIDENCE_FS_FREE")
    else:
        missing.append("EXACT_FS_IDENTITY")
    return tuple(missing)


class ReadinessControls(TestCase):
    def setUp(self):
        self.bounded = LotEvidence(
            same_lot_current=True, exact_guest_verified=True,
            caller_existing_authority_verified=True, owner_admitted_exact_subject=True,
            distinct_review_verified=True, no_incompatible_load_verified=True,
            four_exact_paths_verified=True, model_free_candidate_verified=True,
            mem_available_kib=7_340_032, same_exact_fs=True,
            dedicated_home_free_bytes=21_110_063_104,
        )

    def test_connector_is_not_vm(self):
        self.assertEqual(access_next(connector="OFFLINE", oci="UNKNOWN"),
                         "OWNER_REPORT_OCI_STATE_OR_EXISTING_GUEST_SESSION")

    def test_running_is_not_guest_access(self):
        self.assertEqual(access_next(connector="OFFLINE", oci="RUNNING"),
                         "NEED_PREEXISTING_AUTHORIZED_GUEST_ROUTE")

    def test_online_is_not_an_authorization(self):
        self.assertEqual(access_next(connector="ONLINE", oci="UNKNOWN"),
                         "CHECK_ONLY_EXISTING_AUTHORIZED_READ_ROUTE")

    def test_usable_read_does_not_need_owner(self):
        self.assertEqual(access_next(connector="ONLINE", oci="UNKNOWN", current_exact_read=True),
                         "NO_OWNER_ACTION_FOR_CURRENT_READ")

    def test_current_guest_and_stopped_record_conflict(self):
        self.assertEqual(access_next(connector="OFFLINE", oci="STOPPED", current_exact_read=True),
                         "RECONCILE_CONFLICTING_OBSERVATIONS")

    def test_stopped_console_and_online_connector_conflict(self):
        self.assertEqual(access_next(connector="ONLINE", oci="STOPPED"),
                         "RECONCILE_CONFLICTING_OBSERVATIONS")

    def test_known_transition_is_not_a_power_action(self):
        self.assertEqual(access_next(connector="OFFLINE", oci="STARTING"),
                         "WAIT_FOR_STABLE_OCI_STATUS")

    def test_owner_session_report_does_not_grant_diagnostic(self):
        self.assertEqual(access_next(connector="OFFLINE", oci="RUNNING", existing_owner_session=True),
                         "OWNER_REPORT_EXISTING_GUEST_SESSION")

    def test_refusal_precedes_other_inputs(self):
        self.assertEqual(access_next(connector="ONLINE", oci="RUNNING",
                                    current_exact_read=True, effective_refusal=True),
                         "STOP_REFUSED_ROUTE")
        self.assertEqual(lot_missing(replace(self.bounded, applicable_stop_or_refusal=True)),
                         ("STOP_EFFECTIVE",))

    def test_stopped_is_separate_owner_decision(self):
        self.assertEqual(access_next(connector="OFFLINE", oci="STOPPED"),
                         "OWNER_DECISION_ON_START_SEPARATE_FROM_C1")

    def test_terminated_is_not_actionable(self):
        self.assertEqual(access_next(connector="OFFLINE", oci="TERMINATED"),
                         "BLOCK_NO_EXISTING_INSTANCE")

    def test_historical_readings_are_not_preflight(self):
        # Observed 16 Dec 16:01Z: / and /var/tmp capacity, not dedicated home or st_dev.
        # This is deliberately not copied into the dedicated-home capacity input.
        info = LotEvidence(mem_available_kib=11_223_048)
        self.assertIn("FRESH_SAME_LOT_MEASUREMENT", lot_missing(info))
        self.assertIn("EXACT_FS_IDENTITY", lot_missing(info))
        self.assertIn("OWNER_EXPLICIT_LOT_ADMISSION", lot_missing(info))

    def test_exact_thresholds_and_minus_one(self):
        self.assertEqual(lot_missing(self.bounded), ())
        trial = replace(self.bounded, mem_available_kib=7_340_031,
                        dedicated_home_free_bytes=21_110_063_103)
        self.assertEqual(lot_missing(trial), ("HOST_MEM_AVAILABLE", "EXACT_SHARED_FS_FREE"))

    def test_two_filesystems_require_independent_floors(self):
        trial = replace(self.bounded, same_exact_fs=False, dedicated_home_free_bytes=20_841_627_648,
                        evidence_fs_free_bytes=20_847_919_104)
        self.assertEqual(lot_missing(trial), ())
        self.assertEqual(lot_missing(replace(trial, dedicated_home_free_bytes=20_841_627_647)),
                         ("EXACT_DEDICATED_FS_FREE",))
        self.assertEqual(lot_missing(replace(trial, evidence_fs_free_bytes=20_847_919_103)),
                         ("EXACT_EVIDENCE_FS_FREE",))

    def test_missing_mount_concurrency_and_admission_are_distinct(self):
        trial = replace(self.bounded, four_exact_paths_verified=False,
                        no_incompatible_load_verified=False, owner_admitted_exact_subject=False)
        self.assertEqual(lot_missing(trial), ("OWNER_EXPLICIT_LOT_ADMISSION", "NO_INCOMPATIBLE_LOAD",
                                             "EXACT_FOUR_READONLY_INPUTS"))


if __name__ == "__main__":
    main(verbosity=2)
