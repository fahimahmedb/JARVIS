# DEV — original count return and raw pin before send

Scope: independent transverse CONNECT, no runtime modification. Main observed 57ce607b7d945dd13282e8048ce04f82a6b47f41. Prior #7710071573 tested raw pin at post-response binder, not a pre-send guard. This fixture illustrates a caller-owned count association, not a new caller, gate, transport, registry or policy. It never uses a network or a model.

## Inputs and executed results

- M01 integrated tools/m01_context_fixture.py blob 469c24918b1863a5d38f03f9c3a79b88230ed8c9, exact tail 2184 bytes blob 0e5afc06effcd850b40e60784ff4f9c6f6d70359.
- M02 support 3287b7f519195c4093d4a30d64cb51c38b4e9b16 m02_feedback_exchange.py blob 1835740aaa19a6f4f6452e155aa8301b5d6da972, exact excerpt 1679 bytes blob 51bfee3f0e3b2e6f3ecac148984e2b646788be58.
- Existing send-return response_receipt.py blob 90c126eb1c1bc4a0b20c8adc89831101d8d04420, unchanged.

Python 3.13.5, HTTPX 0.28.1, real MockTransport. Source hashes checked locally before execution. First script challenge_count_pair.py 1f14b6a2f4513e2a0c147ae19c37f68eae31d44a, log 4e57df7b09ef163730288675a7e352a947801e2a, 7 tests 0.012s exit 0. #7710399282. Exact M01 pin helper and M02 capture_request; parser imports are traps, count result predicate is fixture-side copy of M01 shape. Count=100/950 and budget=1000/100/10 are synthetic. A valid raw long-body pin with swapped short count gives false +790 rather than -60. Pair check, independent identity and pre-send raw check prevent that swap; same bytes/different request, cross-turn, 503, boolean count and changed serialization are rejected before mock inference. Nominal 1 count + 1 mock inference.

Material contrast: same request object sent twice can produce two counts which both satisfy request identity and raw-pin checks. No uniqueness/authentication follows. Second script challenge_count_return.py 2a9ebe030d56989728a2d2c86d231283fc03116d, log cf0641f1c9ab98c043199471b3b91ca2059760fa, 3 tests 0.004s exit 0. Existing retain_send_receipt correctly refuses /chat/completions/input_tokens and retains /chat/completions in positive control, so do NOT extend its endpoint scope. Reuse its original-return principle, not the function for count. At the existing trusted caller's original count return, retain validated count scalar plus counted raw pin and identity locally before any later observer. A later 100 cannot substitute for retained 950: budget refusal, no mock inference. Nominal still 1+1. No product patch; no actual native uniqueness, provider provenance, STOP atomicity, profile or semantic correctness proved. A trusted caller may still be wrong or compromised; no independent network witness. No extra production gate or broadening of admission.

## Reproduction

Use an existing authorized checkout with these blobs already present, and existing Python/HTTPX. Copy the two scripts from this directory into an isolated scratch (not a shared runtime). From the repository, materialize the three pinned sources into that scratch; do not lazy-fetch missing objects or bypass access denials. Example with SCRATCH pointing to that directory:

```python
import os, pathlib, subprocess
d=pathlib.Path(os.environ["SCRATCH"])
def blob(h):
    return subprocess.check_output(["git","--no-lazy-fetch","cat-file","blob",h])
a=blob("469c24918b1863a5d38f03f9c3a79b88230ed8c9")
b=blob("1835740aaa19a6f4f6452e155aa8301b5d6da972")
(d/"m01_excerpt.py").write_bytes(a[a.index(b"def pin_observed_chat_count_body"):])
(d/"m02_excerpt.py").write_bytes(b[b.index(b"from dataclasses"):b.index(b"def _profile")])
(d/"response_receipt.py").write_bytes(blob("90c126eb1c1bc4a0b20c8adc89831101d8d04420"))
```

From scratch: python -B challenge_count_pair.py and python -B challenge_count_return.py. Script verifies source pins. Tests are independent from C2/R3; do not run native wrappers or modify those frozen contracts.

PASS_SCOPE_COUNT_PAIR_PRE_SEND_FIXTURE_ONLY and PASS_SCOPE_COUNT_ORIGINAL_RETURN_REUSE_FIXTURE_ONLY. No new resource, rights, real project, cost, activation, merge or ETAT. T-CU03, native B/E and admissions remain unqualified. M01/M02/M06 decide the next actual caller connection when admissible, without duplicating tests.
