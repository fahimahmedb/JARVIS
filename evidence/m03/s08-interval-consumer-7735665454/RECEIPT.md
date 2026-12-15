# M03 — S08 consumer boundary for R08 interval advice

**Verdict:** `CONNECT_EXISTING_S08_CONTRACT` / `PASS_SCOPE_M03_S08_INTERVAL_WRAPPER_TEST_DOUBLE_ONLY` / `NO_CHANGE_REQUIRED_IN_MAIN` / `PARK_ADOPTION`.

## Scope and source identity

- Main base before publication: `03549909144c30fbf7551e6e5c5078b7496fa24f`.
- M03 S08 needs and rules: `docs/oracle/m03/02_BESOINS.md` blob `7518571772fd10f4e139e791abcfb44eb21eda7e`; `docs/oracle/m03/03_SFD.md` blob `99a8fec59204f49cb4bcb69516afae1b39f4db23`.
- Existing M03 point-valued `wait_value`: Astra `strategy.py` blob `f7317e0d44448d75efd19e7cf4bfe7b6d6202592`, with `information.py` blob `1427f314f6e9a252d89c5e34ab61c243d893ce49`. It remains a one-signal, delay/slack-aware point comparison.
- R08 candidate: support commit `e8efe75cf0730942c32e70e859d8f05b5cbf65a6`; receipt blob `26f0be4f68a1e1a30ff8382fbf113ec057918b07`; archive blob `a517bd31c88bf3c72b8661c08cd6f7ad71904377`; extracted `interval_advice.py` Git blob `54debed81b5259a48f3bce2adca3bd2ec76e86c7`.
- Transverse review terminal `#7735750918` closed claim `#7735621069`: PASS_SCOPE for the interval-bound witness; wrapper remained UNKNOWN, no patch required, PARK adoption. This M03 test is a separate consumer check and does not replace that review. R08 E02/F29 `#7735593591` remains with its author. The separate continuation candidate `#7735977557` has its own M03 consumer receipt at commit `7ac25e630e500a6044dfbaed014ad026339c23be`.

## Executed consumer test

Python 3.13.5, isolated subprocess: `python3 -I -B consumer_test.py interval_advice.py`, exit 0. The exact candidate file was rehashed before import.

The candidate's `interval_advice` wrapper was executed against an **independent one-probe allocator test double**, not the exact Astra 3 `allocation.py`. A separate exhaustive point oracle enumerated 16,875 integer realizations for a two-world, three-option, one-probe fixture.

Observed:
- Nested uncertainty box tightened the conservative gain interval from `[1,9]` to `[4,6]`; no inversion.
- Adding the same utility constant to every terminal outcome preserved the gain interval `[1,9]`.
- All 16,875 exact point gains (minimum 1, maximum 9) lay inside the candidate's reported `[1,9]` interval.
- With no structural probe (zero horizon, probe already seen, or resource cap unable to fit the reserve), the result remained `UNRESOLVED`, never `ROBUST_PROBE_VALUE`. This is intentionally not promoted to `NO_GAIN_ON_BOX`.
- An exact no-gain box returned `NO_GAIN_ON_BOX`; a wide fee interval remained `UNRESOLVED`.
- `running=False` propagated `STOP`; stale `current=False` propagated `UNKNOWN`.
- The S08 projection consumed only `finding` and `gain`; it discarded `lower_advice` (a partial lower-corner tree), any action, and execution authority.

## Decision and limits

The candidate can complement S08 as a **sensitivity annotation only**: robust positive probe value, no gain on the whole box, or unresolved. It does not replace `wait_value`, decide whether a real probe is admissible, authenticate interval inputs, generate a complete policy tree, or dispatch anything. Existing S08 remains authoritative for delay/slack and the caller's current evidence.

No product patch, main/ETAT edit, merge, runtime, model, Oracle/Mac/AMD host, Quant service, real project, new permission, cost, activation, or STOP/bloqué/masqué replay. The exact Astra allocator was read but not executed; exact end-to-end M03 S08 integration remains UNKNOWN. The interval candidate's distinct review is now complete within scope; adoption remains PARK pending trusted caller inputs. The later continuation candidate is separate and its independent implementation review remains due.

## Reproduction

Fetch the exact R08 archive at the support commit/path above; decode base64 → gzip → JSON, extract only `interval_advice.py` to a private scratch directory. Run:

```sh
python3 -I -B consumer_test.py interval_advice.py
```

The test double is defined in `consumer_test.py`; no third-party dependency or network access is required. The point oracle is separate from the test double. Do not treat this test as execution of the upstream allocator or production qualification.
