# R09 — PASS_SCOPE_LOCAL_COMPOSED_RECEIPT / candidate M06, 2026-12-15

Claim #7719822905. Consumes M06 #7719701999, #7719760357, #7719789254; does not replay the isolated normalizer campaign or prior R09 hybrid. Base main d8e3a3b80f979d3db49741bd7862a57bf6addaab, OWNER RAM priority #7719786528. No Oracle/Mac/model/project access or load, no change to product, rights, main, consumer branch, activation or threshold. Scratch local private only. Physical state of other chats UNKNOWN, no same-subject claim seen.

## Exact subject and scope
- Proposed normalizer excerpt b5121965f0e977f2df14e10efc9aabf3bf461903 (M06 archive #7719760357); baseline excerpt 1eea1ca4e949c7ab2f14288c28914f687bc2a084 (sources.py blob e824ef56bb7b4092e82c80af9cac0c957abd2caf, from def _normalize_ws to before def attach_quote; UTF-8 bytes 1531).
- Whole exact modules receipt.py = tools/m06_l10_receipt_dev.py c6dad37397d7aa2853b3b05822baff6bb5d619f8, transfer.py = tools/m06_l10_transferred_receipt_dev.py e494599e204e6dbd5f1a30ae8210a467f2412a6a, verifier.py = tools/m06_l10_native_find_dev.py b378c99e4814f1982f9f681756fd27730f98653a. Memory baseline excerpt b08373b924a8c9df3344c4aa0a94efa91c2038de (main memory.py blob 74fe8113f3512d58450d3342d33ed8cdaebd8d56; same excerpt as R09 #7719798026, not candidate).
- guard.part = suffix from @dataclass(frozen=True) followed by class SourceEvidence to EOF of tools/recovered_skill_guards.py 33bf7ffaeac5e7147f5584022d64919c3bed4c21; excerpt blob 1a5e41917a6a503ed4fc959f29d2e36ef6af327a, connector suffix 1376 chars FNV32 85a4d66c, matched locally. Seven exact local pins checked by probe before execution. Core Refusal/digest/canonical and constants reproduced from core.py; guard Refusal/require reproduced; _load is fixture dispatch to the exact pinned A/B excerpts, not a native upstream manifest loader; GitMemory annotation stub only, real page validation and search excerpt executed; synthetic grant, pages and search response from existing functions, no registry/runtime/host transport/real admission. Tests are consumer code composition, not native runtime or E2E proof.

## Executed
Python 3.13.5 Linux x86_64 PID726 exit0; 53 A/B functional comparisons with exact output, exception reason and authority call sequence, independent nominal identity/quote/context/no-authority assertions; revoked at each reached guard boundary; tampered page and result; duplicate, missing, normalized-only, short, too-long and empty quotes; Unicode, CRLF, markup. 42 alternating-order paired timings of full FIND_MANY verifier, 6/profile, no timing of fixture generation. No memory measurements in this lot. Predeclared local diagnostic ordinary <=20% relative regression OR <=0.2 ms absolute; two residual adversarial profiles >=10x. No production acceptance threshold change.

|Profile|Baseline ms median|Proposal ms median|Diagnostic|
|---|---:|---:|---|
|ordinary|1.632852|1.7097135|PASS|
|dense|2.686585|2.963508|PASS|
|dense-start|2.538271|2.648197|PASS|
|dense-middle|2.665032|2.896893|PASS|
|dense-end|2.6441055|3.0113655|PASS|
|malformed|177.414922|0.3903245|PASS (454.53x)|
|unrelated|199.859288|0.4120375|PASS (485.05x)|

All 7 diagnostics pass; ordinary overhead observed up to 13.89%, not a claim of faster ordinary processing. Residual improvements apply only to these synthetic fixtures. Timing sample small, uncontrolled host scheduling, no throughput/Oracle/mission assertion. A/B exact parity observed, not universal proof. M06 proposal is distinct from rejected hybrid; preserve rejection, do not revive it. Recommend M06/M04 consumer decision/review exact candidate; any native upstream change would require separate authorized source/manifest and admission review; no product edit or automatic promotion here.

## Reproduction
archive.b64 blob 26b0ac08ee55183671041487c6c8b19f4f9014d9, decoded gzip SHA256 9bbc550a13e07c3aff39e4c7131fc4c91f0d48111af34b41d5b35e570be6614f; base64 6256 characters plus LF. Decode gzip JSON and write only the three named members (probe.py, raw.json, run.log) into a private scratch; preserve raw/log before any new run. Populate seven inputs with the pins above (memory-excerpt.py from prior #7719798026 archive or corresponding main excerpt, proposal.part from M06 archive, guard suffix, baseline excerpt, exact whole receipt/transfer/verifier modules). Run python -u probe.py only on a material question; its initial assertions refuse pin mismatch and it writes raw.json. All historical results retained; no routine rerun.

Decision: PASS_SCOPE_LOCAL_COMPOSED_RECEIPT / CANDIDATE_CONSUMER_REVIEW_REQUIRED; no integration, activation or runtime evidence.
