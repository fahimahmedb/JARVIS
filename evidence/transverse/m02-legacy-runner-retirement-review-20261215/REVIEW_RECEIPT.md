# Transverse review — M02 legacy Qwen runner retirement

Date: 2026-12-15  
Verdict: `PASS_SCOPE_PR96_STUBS_AND_TESTS` / `BLOCK_MAIN_STILL_HAS_LEGACY_LAUNCHERS` / `PARK_PR96_INTEGRATION_PENDING_M02_RECONCILIATION_AND_DISTINCT_REVIEW`

## Scope and authority

A read-only, defensive challenge of the exact PR #96 candidate. This is not an M02 implementation, not a M04 task, and not a formal GitHub approval. No M04 artefact was read or changed as part of this lot.

No source code, PR branch, main, ETAT, permissions, service, runtime, model, Oracle/Mac host, Quant data, credentials, or tokens were modified or accessed. The historical launchers were not executed. No vulnerability was reproduced. Only local scratch copies of the candidate stubs and tests were executed.

## Canonical pins at review

- Current `main` HEAD: `c8ec4c3f40511b5276900bdfd99440f9bca4c1ce`; a GitHub compare of this SHA to `main` returned `identical`.
- `ETAT.md` blob: `72f6ca991334cb901cf17ce6c799e33417fe651e`.
- `MANDAT.md` blob: `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`.
- `AGENTS.md` blob: `60aacdfab4617ce65fbb07360c2ab221e604d411`.
- `ROADMAP.md` blob: `5acf037462fd33c29af5c11c6bb14769a6a65a80`.

## Candidate under review

PR #96: https://github.com/fahimahmedb/JARVIS/pull/96  
Branch: `m02/retire-quant-coupled-qwen-runner-20261215`  
Head: `56ce8c28ee1e0bcf328ce6b5ad80d4cdbc806db6`  
Base recorded by PR: `914ed5aa914c1c3f85d87f5ec6999484d49f43f7`  
State at review: OPEN / DRAFT / unmerged; no formal reviews and no PR comments. Compare current `main` to PR head: 5 commits ahead, 17 behind, status `diverged`, GitHub `mergeable=false`. No rebase, merge, or PR mutation was attempted.

Exact candidate blobs retrieved from that PR branch and re-hashed locally with `git hash-object`:

- `deploy/hermes/oracle_qwen_gate.sh`: `aa0d3ed92eddb382e207dfdbb9fd0b1762998efd`.
- `deploy/hermes/oracle_qwen_repair.sh`: `94f0b365d943e0c782adaec5a98c69d27ba98d90`.
- `tests/test_legacy_m02_quant_runners.py`: `2a2147fe06a892e433886136437df7eb31ec2d47`.
- `deploy/hermes/README.md`: `ebb2c4ffe6abbdbeb8cb263952639087b9cf0ede`.

All four locally computed Git blob IDs matched the retrieved GitHub blob IDs exactly.

## Verification actually executed

Environment: CPython 3.13.5; GNU Bash 5.2.37; isolated local scratch directory `/tmp/jarvis-transverse-m02-retirement-review`.

- `python3 -m py_compile tests/test_legacy_m02_quant_runners.py`: PASS.
- `python3 -m unittest discover -s tests -p test_legacy_m02_quant_runners.py -v`: 4/4 PASS.
- `bash -n` on both candidate stubs: PASS.
- Both candidate stubs were run locally with dummy arguments through Bash: each returned exit code 2, emitted exactly one `BLOCK_LEGACY_M02_QUANT_COUPLED_RUNNER` marker, and produced no stderr.
- The four test cases cover syntax, fail-closed behavior with an empty PATH, absence of the listed host/Quant command substrings, and README retirement/non-admission wording.

Raw terminal transcript: `terminal.log`, 2,013 bytes, SHA-256 `46331ef392a4c4089a90851ce18cc8c600b082c032e2883a2b737f97167ae8eb`.

## Material counterexample and decision

The candidate branch's two stubs pass the scoped checks. However, the current `main` still contains the original historical launcher blobs:

- `deploy/hermes/oracle_qwen_gate.sh`: `1b87f66904d81b4703e1e736e5bc94b92cba995d`.
- `deploy/hermes/oracle_qwen_repair.sh`: `89c883e4f24b48393aaa50b48f14a48b9de6b102`.
- Current-main `deploy/hermes/README.md`: `937401d830b23db4540559d1f3d51326f2f17873`, which predates the retirement note.

Thus the retirement is proven only on PR #96's candidate branch, not on the canonical main branch. The current-main versions were read statically and deliberately not executed. This is the decisive counterexample to any claim that the launchers are already retired globally.

The PR's own receipt also limits its claim to the two named paths and explicitly does not prove that no other launch path exists. This review makes no repository-wide completeness claim; the code-search response was empty and is not treated as proof of absence.

Decision:
- `NO_CHANGE_REQUIRED_IN_THE_TWO_CANDIDATE_STUBS`: no product patch justified by this scoped review.
- `BLOCK_MAIN_STILL_HAS_LEGACY_LAUNCHERS`: the protection is not yet present on main.
- `PARK_PR96_INTEGRATION`: the PR is stale/diverged and remains DRAFT with no distinct formal review. The M02 owner must reconcile it with current main and obtain the required distinct review before any integration decision. This transverse lot does not rebase, approve, merge, or activate it.

## Durable boundary

This branch is evidence-only, based on current main, and contains no ETAT update. The coordinator remains responsible for ETAT consolidation. No STOP was lifted; C2 remains outside this lot and is not authorized by this review.
