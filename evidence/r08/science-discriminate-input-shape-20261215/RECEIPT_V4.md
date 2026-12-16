# R08 V4 - science.discriminate runner provenance receipt

Verdict: PASS_SCOPE_R08_V4_AUTONOMOUS_WITNESS_MATERIALIZATION / PASS_SCOPE_R08_V4_HASH_VERIFICATION / PASS_SCOPE_R08_V4_COMMITTED_REGRESSION_5_OF_5 / PASS_SCOPE_R08_V4_TAMPER_FAIL_CLOSED / PARK_SOURCE_INTEGRATION_AND_ADOPTION.

Base: main 145d75fae0bf186dba8513878f3a77cf1e903da2.
R08 branch: support/r08-science-discriminate-input-shape-20261215.
Prior R08 V3 HEAD: 4806855b8ad8aec3ca5392332dbc3a85f0f3c5c9.
Prior M02 V3 receipt: c1e8f8fcaa4deadef14e6be5e26c07f07e519b6d, blob 1ab55375ab60adc3e93662bad8ee116b78150261.
M02 consumer branch was not modified.

The V3 missing-witness defect is corrected in an evidence-only V4 runner. It decodes the committed base64/gzip witness, verifies archive and decoded bytes before import, imports from a temporary directory, verifies source/helper/patch/test pins, loads the candidate in memory, and runs the committed input-shape regression file. No repository-root witness.py is required or created.

Execution: CPython 3.13.5; python3 -I -S -B provenance_runner_v4.py; 5/5 PASS; 0 failures; 0 errors; exit 0. Terminal Git blob 9a1dcb2a09297c3e2fdcd1122c08be1ad4b62367.

Counterexample: a one-byte-corrupted archive fails at the archive Git-blob guard before witness import or test discovery; exit 1. Tamper log Git blob 40cac88c87764d9451da9745184ec9f8adc50897.

The archived TEST_SOURCE fragment hash differs from the full source-test file pin. V4 records both, verifies the full source test file and committed regression file, and does not execute the embedded fragment. Reconciliation is PARK unless the archived witness main is needed.

No Astra source/test product was changed. The candidate guard remains in-memory only. No integration, promotion, adoption or independent review is claimed. C2 and all STOPs remain unchanged. No model, runtime, Oracle, Quant, hidden corpus, holdout or real project was accessed.

Next action: M02 re-consumes the exact V4 evidence; source integration remains with the authorized source owner after distinct review.
