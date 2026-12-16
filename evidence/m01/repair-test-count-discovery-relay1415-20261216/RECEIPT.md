# M01 — exact repair candidate, isolated test discovery (2026-12-16)

Decision: PASS_SCOPE_REPAIR_PARTIAL_DISCOVERY_99_UNIQUE / FINDING_REPAIR_87_TEST_GUARD_STALE_ON_CURRENT_CANDIDATE_SCOPE / PARK_FULL_REPAIR_AND_GUARD_CHANGE.

Base: repair candidate 0d489177807d0cc3b506c90a0b571313465620bb. deploy/oracle_m01_repair.sh blob 65f17d19403439826d592f718d1c622aad336bb7: line 133 discovers tests with unittest; line 135 demands exact historical count 87. Prior transverse handoff #7772021933 raised conditional coupling to further tests. This receipt tests a subset of the existing candidate itself, excluding the new measurement bundle and M05 additions.

## Executed and observed
MacBook-Air.lan, CPython 3.13.7, fresh private scratch. PID 11219 prepared eight files; PID 11332 completed preparation and discovery. Both exited 0. Thirteen exact Git blobs verified by recalculating Git SHA-1 over retrieved contents before writing. Six tool imports resolved inside scratch. Standard unittest discovery was invoked, no test suite executed. Asserted no loader errors, exact per-module counts, 99 unique IDs; Python audit hook denied subprocess launch, os.system, spawn, exec, fork and socket events during discovery. No denied events attempted. Cleanup confirmed. Raw terminal retained in TERMINAL.log.

| Test module | Discovered |
|---|---:|
| test_m01_accounting_cli | 5 |
| test_m01_cgroup_probe | 13 |
| test_m01_context_accounting | 8 |
| test_m01_context_fixture | 27 |
| test_m01_gguf_vocab_metadata | 5 |
| test_m01_mission_timing | 13 |
| test_m01_resource_report | 28 |
| Total | 99 |

## Exact pins
```
tools/m01_cgroup_probe.py 3e83d2040b0957cea8dd1c8a9e6410a5281accde
tools/m01_context_accounting.py f2b8667124f32f1c7d41c69c6ca197f0e7837395
tools/m01_context_fixture.py 94da930fb3309f0c519a1ac98956c6e187deac37
tools/m01_gguf_vocab_metadata.py 836942112f54a7a1f3d7e3eab69504ffea4fc32d
tools/m01_mission_timing.py b2d920772a13d627fbc18c667582d5c6fd155bbd
tools/m01_resource_report.py 1bb616f6c6a6cd55fd7ea6dad94b5f5a0d3869e2
tests/test_m01_accounting_cli.py ca451ef66627219e5c4ae95f97a8e7156ef824c0
tests/test_m01_cgroup_probe.py 933e3ba5adbdad943a3811e7d98c76845cb76650
tests/test_m01_context_accounting.py 5b44783bb9f0979b87c897b41c87fa69b493d7c1
tests/test_m01_context_fixture.py 2b48d12fc743f714297eee339afad5144ddf8022
tests/test_m01_gguf_vocab_metadata.py e24e534acdad9a7eaaaa5a72739edc818175ac58
tests/test_m01_mission_timing.py c45628591064e47b35f2d343eb0da0c959a11f94
tests/test_m01_resource_report.py a25f1e9ad67d2a2d1c266e88cc1298041c7f9538
```

## Interpretation and boundaries
99 > 87: the selected existing candidate subset already exceeds the historical guard under observed discovery. This is not a full release discovery or run, not 99 passing tests, not a proof of the Oracle runtime, and not a proposed replacement count. Complete discovery could differ due to other modules, import failures or hooks. Counterexample to a future-only explanation: the observed excess exists without the measurement bundle or M05. No exploit reproduction, test execution, repair script, systemd command, Oracle action, service activation, access change, STOP lift, or main/ETAT update. No change to historical count or guard. Prior chat termination unverified.

Next: pin the intended release and its expected test identities before execution; compare full discovery and run only within admitted scope, preserve all existing tests and require real results. Review a release-specific guard correction separately before any admitted repair. Never set 99 as the new threshold based on this partial observation. Oracle qualification and repair remain PARK.
