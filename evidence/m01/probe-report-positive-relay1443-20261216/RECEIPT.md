# M01 — synthetic producer/reader positive contract (relay 14:43 CET, 2026-12-16)

Decision: `PASS_SCOPE_M01_SYNTHETIC_PROBE_REPORT_CONTRACT_3_OF_3` / `NO_CHANGE_REQUIRED_IN_TESTED_SCOPE` / `PARK_NATIVE_MISSION_CONSUMPTION_AND_INTEGRATION`.

## Exact subject and pre-execution criteria

- Base main: `ac0f098d81e931ec647296857dd318aac7a87965`; ETAT blob `b90ba54543e43a473ffb9950f8fc3514ed8bbd03`.
- Subject PR123, OPEN/DRAFT at `6734ef9ec63df09d0cc42acb7802fc6a1aefe58f`. No original branch or PR modification.
- Producer `tools/m01_cgroup_probe.py`: Git blob `3e83d2040b0957cea8dd1c8a9e6410a5281accde`.
- Reader `tools/m01_resource_report.py`: Git blob `c11ad46e069f4a86eb1503bdb037d0ad9f0396b2`.
- [Prospective witness](witness.py) blob `a57874d6ace1c576b1b87619563e1a526e5e375d`, published BEFORE execution at `6d70160eb05f0f304dfe20f6f888c5e507cd882f`. Three acceptance groups in its docstring.
- Reuse the previous combined 82/82 and final topology 8/8 as separate historical proofs; do not rerun or add their counts to this witness.

## Execution

MacBook-Air.lan CPython 3.13.7; private mode-0700 scratch. Staging processes 20106, 20222, 20291 and 20360 completed. Source text obtained from exact GitHub subject; Git blob SHA-1 recalculated on bytes. Reader staged in three bounded pieces and rehashed. Witness re-read from pre-execution commit and rehashed before writing. Runner PID 20715: `python3 -I -B witness.py` via the same interpreter, cwd private scratch, minimal child environment PATH=/usr/bin:/bin, HOME/TMPDIR=scratch, LC_ALL=C; child timeout 20s. Source and witness 3/3 rehashed. Actual producer `observe_model_unit`, including `model_unit_properties`, `resolve` and `values`, and actual reader `summarize` and `markdown` executed; Path.read_text, Path.stat, subprocess.check_output and clocks substituted. Five generated snapshot objects passed through JSONL serialization, not handcrafted reader input. Ten intercepted show calls with exact expected argv. No real systemctl or host cgroup query.

| Acceptance group | Observed | Result |
|---|---|---|
| A: two complete samples | Read 30 B, write 60 B, CPU 25 usec, peak 220/cap 1024, swap max 5 B | PASS |
| B: three samples, middle optional write unavailable and all swap unavailable | Full read 50 B/latest 30 B; full/latest write null; swap maximum null, 0 current samples | PASS |
| C: separate invocation IDs/identity and default output | Two distinct invocations; default omits writes, opt-in Markdown shows writes and UNKNOWN, qualified=false | PASS |

Counterexample to overclaiming: matching endpoint write counters do not restore continuity across the missing middle observation. Read continuity is retained independently, and an unavailable swap gauge is not zero. No test of hostile input, exploit, runtime transaction, or actual missing Oracle fields.

[Retained terminal](TERMINAL.log) blob `39b98301ee01a1f53f358e6d406186fba1e49e1f`, published at `474b73032d9065376b3959890d8151dd3792562f` and read back byte-for-byte; 11 stdout lines from retained connector output. Child exit 0, scratch removed True, wrapper exit 0, connector process terminal exit 0 (reported runtime 0.64s; not a performance benchmark). No replay. These are three acceptance groups on five synthetic observations, not three native runs or a new combined unittest count.

## Limits and next action

No source changes, no integration, no promotion, no formal independent review. No OS-level sandbox claim; host operations within the witness were mocked. No model, Oracle, Quant, systemd manager, SSH, credentials, permissions, STOP, other projects, deployment or cost changed. Oracle listed OFFLINE (last signal 16h ago); current live host and Quant state UNKNOWN. Other M01 relay evidence observed up to 13:43:04Z; physical cessation UNKNOWN, no exclusive shared effects claimed. Main/ETAT untouched by this branch. Retain the positive contract with PR123 for a distinct scoped review; actual native mission consumption remains PARK until applicable admission and availability. No change required in tested scope.
