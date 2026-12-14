# M01 — InvocationID resource-report traceability (DEV only)

REUSE #7707904902 and #7707937852: exact previous candidate, no new calculation or model run. Base main 5b1db4442e9f2486b44f0ab748092fe17f40b017; source c198c22103adfdb67903a7bd4abc71cf41fb75c4 and test c83baffab87b00eae4728eaa320461a4cd89365f identical to main 574b538bab5f6bdb86f7290b31a6a31b22d9223d. Both original files locally rehashed in full. First compressed transfer failed before execution; plain transfer then exact Git hashes confirmed. No test on corrupt input.

Candidate source 49530a5f296c3b25cb9b94842099a84da0a9d56c (exact patch from prior receipt); candidate test 346771b5fc762b55b6463ea8c05b63902b0f4386. Only new column in three Markdown tables, no change to JSON or calculations; new permanent test for two invocations of the same unit, two samples each, ordered IDs and header/row alignment. qualified=false retained. RED actual against original source with new test, GREEN actual full 25/25 (24 regressions necessary on modified source, 1 new method). Python 3.13.5 in isolated Chat scratch, not Oracle. Prior full archive equivalence #7707904902 reused, not repeated. PR31 and context-count-wire-pin branch observed distinct paths; no main/ETAT mutation, merge, runtime, new rights, cost or activation. Independent review of delta due.

RED command: `python -B -m unittest discover -s tests -p test_m01_resource_report.py -k test_markdown_preserves_invocation_identity_in_every_table -v` (source baseline).
GREEN command: `python -B -m unittest discover -s tests -p test_m01_resource_report.py -v` (source candidate).

RED log blob e8c2786658de47943228ce375fdb9ad6bd391843:

```text
test_markdown_preserves_invocation_identity_in_every_table (test_m01_resource_report.ReportTests.test_markdown_preserves_invocation_identity_in_every_table) ... FAIL

======================================================================
FAIL: test_markdown_preserves_invocation_identity_in_every_table (test_m01_resource_report.ReportTests.test_markdown_preserves_invocation_identity_in_every_table)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/tmp/m01-md-20261214-1840/tests/test_m01_resource_report.py", line 46, in test_markdown_preserves_invocation_identity_in_every_table
    self.assertEqual(header[1].strip(), 'InvocationID')
    ~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
AssertionError: 'Échantillons' != 'InvocationID'
- Échantillons
+ InvocationID


----------------------------------------------------------------------
Ran 1 test in 0.001s

FAILED (failures=1)
EXIT=1
```

GREEN log blob 37ff8952356ec85fce6e98b417aca195f1fc8ab8:

```text
test_common_device_reset_with_changed_device_set_rejected (test_m01_resource_report.ReportTests.test_common_device_reset_with_changed_device_set_rejected) ... ok
test_cumulative_events_not_summed (test_m01_resource_report.ReportTests.test_cumulative_events_not_summed) ... ok
test_device_change_and_return_does_not_restore_window_total (test_m01_resource_report.ReportTests.test_device_change_and_return_does_not_restore_window_total) ... ok
test_discontinuities_fail (test_m01_resource_report.ReportTests.test_discontinuities_fail) ... ok
test_duplicate_io_device_without_first_read_counter_rejected (test_m01_resource_report.ReportTests.test_duplicate_io_device_without_first_read_counter_rejected) ... ok
test_interval_deltas_not_totals (test_m01_resource_report.ReportTests.test_interval_deltas_not_totals) ... ok
test_invalid_archive_fails (test_m01_resource_report.ReportTests.test_invalid_archive_fails) ... ok
test_known_scalar_counter_decrease_after_missing_sample_rejected (test_m01_resource_report.ReportTests.test_known_scalar_counter_decrease_after_missing_sample_rejected) ... ok
test_legacy_and_current_same_invocation (test_m01_resource_report.ReportTests.test_legacy_and_current_same_invocation) ... ok
test_malformed_swap_counter_rejected (test_m01_resource_report.ReportTests.test_malformed_swap_counter_rejected) ... ok
test_markdown_preserves_invocation_identity_in_every_table (test_m01_resource_report.ReportTests.test_markdown_preserves_invocation_identity_in_every_table) ... ok
test_missing_counter_and_changed_device_unknown (test_m01_resource_report.ReportTests.test_missing_counter_and_changed_device_unknown) ... ok
test_missing_middle_io_does_not_hide_uncertainty_or_cpu (test_m01_resource_report.ReportTests.test_missing_middle_io_does_not_hide_uncertainty_or_cpu) ... ok
test_missing_scalar_sample_with_monotone_endpoints_keeps_delta (test_m01_resource_report.ReportTests.test_missing_scalar_sample_with_monotone_endpoints_keeps_delta) ... ok
test_missing_swap_samples_remain_explicit (test_m01_resource_report.ReportTests.test_missing_swap_samples_remain_explicit) ... ok
test_no_events_not_qualification (test_m01_resource_report.ReportTests.test_no_events_not_qualification) ... ok
test_oom_precedence (test_m01_resource_report.ReportTests.test_oom_precedence) ... ok
test_over_limit_peak_preserved_without_events (test_m01_resource_report.ReportTests.test_over_limit_peak_preserved_without_events) ... ok
test_over_limit_peak_preserves_oom_precedence (test_m01_resource_report.ReportTests.test_over_limit_peak_preserves_oom_precedence) ... ok
test_partial_io_device_read_counter_is_unknown (test_m01_resource_report.ReportTests.test_partial_io_device_read_counter_is_unknown) ... ok
test_partial_io_observed_reset_still_rejected (test_m01_resource_report.ReportTests.test_partial_io_observed_reset_still_rejected) ... ok
test_reset_or_decreasing_io_rejected (test_m01_resource_report.ReportTests.test_reset_or_decreasing_io_rejected) ... ok
test_returning_device_after_gap_does_not_invent_continuity (test_m01_resource_report.ReportTests.test_returning_device_after_gap_does_not_invent_continuity) ... ok
test_separate_invocations (test_m01_resource_report.ReportTests.test_separate_invocations) ... ok
test_swap_sample_in_middle_not_hidden_by_zero_endpoints (test_m01_resource_report.ReportTests.test_swap_sample_in_middle_not_hidden_by_zero_endpoints) ... ok

----------------------------------------------------------------------
Ran 25 tests in 0.005s

OK
EXIT=0
```
