# M06 — I7.c v1.4 archive and provenance recheck

Date: 2026-12-16

**Disposition:** `PASS_SCOPE_I7C_V14_SOURCE_ARCHIVE_AND_PINS_VERIFIED` / `PASS_SCOPE_TERMINAL_AND_ORACLE_MANIFEST_RECONCILIATION` / `UNKNOWN_INDEPENDENT_HUMAN_REVIEW` / `NO_PROMOTION`.

## Correction of the initial branch-only finding

The initial source-availability BLOCK in this branch was based on the stale preregistration branch `m06/i7c-synthetic-research-20261215` at HEAD `922c7ed2836568e8201a652e5d5fe3464e2b37e1`. That branch contains only the preregistration/correction documents. It is not the current canonical main tree.

Current JARVIS main at this recheck: `e4373a1986740002761918d61172fc97a9f10b08`.
Current main ETAT blob: `6916379d4598845ad57ef650789ada15c0a07fb0`, line 104. It records the already-completed I7.c v1.4 synthetic protocol result and `NO_PROMOTION`.

Current main primary objects:
- M06 producer receipt: `evidence/m06/i7c-synthetic-research-20261215/RECEIPT.md`, blob `8995bc1e429c6b8fe09fb930db49eb6e78f07f29`.
- Final checksum manifest: `FINAL_SHA256SUMS.txt`, blob `b5a52ba9e3f0adba1cf10322bae0526013280ca2`.
- Initial-oracle timeout note: `ORACLE_V1_4_TIMEOUT_NOTE.md`, blob `71a8aab199cbed12e8587ae7d3f33b816e42a250`.
- Final run archive: `final-run-v1.4.tar.gz`, Git blob `ac9a67278d43dfe852baf601fb59e09ac03d85df`.

## Byte-level verification actually performed

The archive was fetched as base64 from current main, decoded locally, and opened as gzip/tar without executing its contents.

- Archive size: 4,787 bytes.
- Archive SHA-256 recomputed: `397d30c7c44eaed79c809915ddb2ca134b458e39ad39c12ae7c6f53e8ac030ea`, matching the producer receipt.
- Archive contains exactly five regular files: `experiment.py` (8,679 bytes), `terminal.log` (2,126), `terminal_second_run.log` (2,126), `oracle_check.py` (4,313), and `oracle.log` (611).
- `experiment.py` SHA-256: `c9b073a060f1f0e9cad793fcec0eabec7fbeed903a2f4ecc89cd288749938f8d`, matching the preregistered commitment and final manifest.
- Corrected `oracle_check.py` SHA-256: `3aaf41b39f159c55d157914f0af1ebbb3e0dddcda88daf466a49f628e349671d`, matching the pre-execution correction and final manifest. The initial oracle `8ebd20…` timed out and is not treated as a successful oracle run.
- Both terminal files have SHA-256 `478b830d6b6b93be08e98506d1b4d6c45a6f69ffc382e5e7682a85c5678066ba` and are byte-identical.
- `oracle.log` SHA-256: `1ab060c0fb485f1f06c5ea66d1198b8629b3b99c781caf72714eb53917971363`.
- The separately fetched timeout note SHA-256 is `f21e81cab475ce20d0478b2fea66996b5c55d76658dd60f6edfe02f7ca13f492`.
- All six entries in `FINAL_SHA256SUMS.txt` match the exact archive members or separately fetched timeout-note bytes: 6/6.
- Python AST parsing of both exact source files completed successfully. Static import inspection found standard-library-only imports; the experiment source declares no market data, project data, network, model, broker or trading action. This is static inspection, not a security certification.

## Producer result versus this consumer recheck

The archived producer terminals report two byte-identical experiment executions, result SHA-256 `fc2714f3e2acf822290a023242d2217692176e8a5201dccedb033d2cf8a22abb`, and all eight pre-registered checks passing. The corrected oracle terminal reports 7/7 metric matches. These are producer-reported executions whose exact source, terminal and manifest bytes were rechecked here.

M06 did **not** execute `experiment.py` or `oracle_check.py`, did not rerun the experiment, and did not independently reproduce the numerical results. The producer receipt identifies the oracle as a second implementation by the same author; independent human review remains absent.

## Decision and limits

- The earlier `BLOCK_I7C_V14_SOURCE_BYTES_NOT_PUBLISHED` is **SUPERSEDED** for current main: the exact source archive and checksum evidence are published and byte-verified.
- `PASS_SCOPE_I7C_V14_SOURCE_ARCHIVE_AND_PINS_VERIFIED` and `PASS_SCOPE_TERMINAL_AND_ORACLE_MANIFEST_RECONCILIATION` apply only to source availability, archive integrity, syntax and recorded producer terminals.
- Retain the producer's `PASS_SCOPE_M06_I7C_SYNTHETIC_RESEARCH_PROTOCOL_ONLY` and `NO_PROMOTION`. The synthetic DGP does not demonstrate product quality, causal validity outside that DGP, F29 gain, expertise transfer, N4/N5, R8, profitability or real-world robustness.
- No experiment/oracle replay, threshold change, source change, main/PR change, model/runtime, Quant/Oracle, real project, permission, cost, service, STOP/C2, activation or promotion was performed by this recheck.

**Next action:** no further I7.c v1.4 execution is needed. Preserve the existing scoped result and move only to a distinct admissible lot; do not repeat the run or claim independent human review.
