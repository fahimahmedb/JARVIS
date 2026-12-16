# M01 — Hermes isolated-source bootstrap witness reconciliation

**Verdict:** `PASS_SCOPE_HISTORICAL_ACCOUNT_SOURCE_PREPARATION` / `BLOCK_FULL_ISOLATED_BOOTSTRAP_WITNESS_MISSING` / `PARK_ORACLE_LIVE_RECHECK_OFFLINE`.

## Historical source pins and relay verification

- Original reconciliation base: `d74c6419e160170af6c64847ea28f0296b097237`.
- `HERMES_BOOTSTRAP_PRECONDITIONS_20261212.md` blob `26affa6eeb3c9a11aee08494dba85422b5fb3b08`.
- `HERMES_BOOTSTRAP_STAGE_20261212.md` blob `8c97d36b14e0c5e271e397efdee92087abecb0f8`.
- `HERMES_BOOTSTRAP_ACCOUNT_20261212.md` blob `9dbb04ed51bc40f51180f640a57098563cfe5eac`.
- `COORD_HERMES_VERIFY_L09A_CHAIN_20261212.md` blob `83bc21aafb6c97a03e960848c97f95a60faae427`.
- Separate M02 native witness `COORD_M02_HERMES_NATIVE_WITNESS_20261213.md` blob `d8b1b448f5d4e0571b772cb7bc8b2bf1b6f7dcbb`.
- Historical reconciliation base `ETAT.md` blob `d343243c157865a736eb650a199838c7601a3bec`.
- 15/12 read-only Quant recheck: [`RECEIPT.md`](../quant-readonly-recheck-20261215/RECEIPT.md), blob `4143d52bcd49a2c62197704640e4977b8687af23`, re-read at main `ac0f098d81e931ec647296857dd318aac7a87965`.
- Correction source: [Transverse finding on PR #117](https://github.com/fahimahmedb/JARVIS/pull/117#issuecomment-7758782139), original receipt blob `4517d5936ba660cd64bed5921716aa884e41a8b4`.
- Acquisition script at the historical reconciliation base `deploy/hermes/oracle_acquire.sh` blob `3b0f9537678c5a90bc8adf933841c01e9dedd61c` (read only; not executed).

## What is actually proven

1. **Source copy:** 12/12 stage receipt records a local source copy of Hermes at commit `750c82d8c6ea29fe0d431cd71d4baef86692eb64`, clean tree, no remote/alternates, `STAGE_EXIT=0`. It explicitly says this was not yet a dedicated account, runtime, installation or activation.
2. **Dedicated account/source:** the later OWNER-confirmed verification receipt records `VERIFY_EXIT=0`, `PASS_SCOPE_DEDICATED_SOURCE_VERIFIED` and `PASS_POST_BOOTSTRAP_CHECK`; locked account `jarvis-qual`, UID/GID 994/987, unique group, source and `.git` mode 0700, exact HEAD and lock blobs, clean tree, no remote/alternates, full ownership. This closes the earlier account-creation confirmation blocker within that historical scope.
3. **Quant at historical snapshots:** the 12/12 stage and post-bootstrap checks report `quant-local-model.service` and `quant-research-worker-v2.timer` active with the same PID/timestamp snapshots. They report no Quant modification in those checks; this is not proof of continuous state after the snapshots. The 13/12 OWNER-directed ARM cutover is documented separately in the canonical mandate. The later 15/12 read-only receipt (device clock 14:46:38Z, not reconciled to conversation time) observes `quant-local-model.service` and `quant-research-worker-v2.timer` **inactive/dead/disabled**, and `quant-research-worker-v2.service` **failed/failed/static**. These are historical observations, not live proof or proof of uninterrupted state. The 15/12 receipt explicitly did not rehash unit files.
4. **Full bootstrap remains unproven:** the later verification receipt explicitly states that `PASS_HERMES_ISOLATED_SOURCE_BOOTSTRAP` and the offline `--help` witness were not executed in that command. It retains `BLOCK_BOOTSTRAP_NOT_DEMONSTRATED` for the complete historical witness and `BLOCK_TOOLCHAIN_PINNED_NOT_DEMONSTRATED` for Python 3.14.9+20261021 / uv 0.13.5. The expected pinned toolchain was absent from the dedicated account's PATH; no download or installation was authorized.
5. **Separate M02 evidence is not substituted:** the 12/13 M02 receipt reports `PASS_HERMES_NATIVE_CLI_HELP`, `PASS_SCOPE_M02_HERMES_NATIVE_CONFIG_PATH_OFFLINE` and `M02_HERMES_NATIVE_EXIT 0` under a separate transient runtime. It is not the missing 12/12 isolated-source-bootstrap marker, does not prove the pinned Python/uv toolchain, and is not replayed or re-attributed to M01.

The original reconciliation's GitHub code search for the exact marker `PASS_HERMES_ISOLATED_SOURCE_BOOTSTRAP` returned no results. This is a bounded search result, not proof that no unindexed private log exists.

## Quant and current-state boundary

The original reconciliation recorded `quant-p0-targer` OFFLINE (04:22 CET). The 16/12 relay separately read the device listing: Oracle still OFFLINE, last seen reported as 15h ago; Mac not substituted. Current live Quant units, processes, account, stage directory and drop-ins remain UNKNOWN. No remote command, SSH, sudo, systemctl, host mutation, service, timer, token, or permission operation was attempted. The device listing does not establish host quiescence.

## Correction scope and verification

Evidence-only successor to PR #117 for this receipt; no old ETAT delta carried forward. The finding is a missing historical observation, not a change to the bootstrap verdict. The earlier source pins and conclusions are inherited from the original receipt, not re-tested by this relay. This relay read the original receipt, the pinned 15/12 receipt and canonical mandate via GitHub, and checked the device listing; no historical commands or software tests were replayed. Software tests: NON_APPLICABLE (document-only correction). No independent review of this corrected document claimed. No merge, activation, admission or STOP change.

## Decision and next action

- Do not replay the source clone, account creation, ownership changes, or any previous command.
- Keep the historical account/source preparation PASS scoped to its exact 12/12 witness; do not promote it to full isolated bootstrap.
- PARK the live recheck while Oracle is OFFLINE. When the target is actually online and the relevant OWNER admission is current, first perform only a read-only reconciliation of the existing dedicated account/source and current Quant service states; do not create or move anything.
- Only after that reconciliation, obtain a distinct admission for the missing offline CLI/toolchain qualification. No download, installation, service activation, Quant change, or production run is implied.
