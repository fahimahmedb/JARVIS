# M01 — Standard SSH private-key filename challenge

Date: 2026-12-16

**Status:** `FINDING_STANDARD_SSH_PRIVATE_KEY_NAMES_NOT_IGNORED` / `PASS_SCOPE_SYNTHETIC_GITIGNORE_CHALLENGE` / `PASS_SCOPE_MINIMAL_KEY_NAME_CORRECTION` / `PARK_MAIN_INTEGRATION`

## Reconciled source and branch boundary

- Current main at start: `e19111e5f3bd258a8cf0d0000b50e94711a7d01f`.
- PR #100 remains OPEN/DRAFT, original head `d9b5b550227e3ba997a874242c3986ebff73d04b`, last updated `2026-12-16T00:13:41Z`.
- Original PR #100 candidate `.gitignore` blob: `9e8b578e2ddc2010f88291d3af95c121e4132306`.
- PR #100 branch compared with current main: 5 ahead / 162 behind; no merge or promotion attempted.
- This follow-up uses a separate branch created from that exact PR #100 head. The original PR branch and main were not modified.

## Finding — actual candidate false negatives

The original candidate ignores `id_rsa` and `id_ed25519`, but did not ignore these standard OpenSSH private-key names:

- `id_ecdsa`
- `id_dsa`
- `id_ed25519_sk`
- `id_ecdsa_sk`

A synthetic Git repository using the exact candidate ignore rules reproduced the omission at both repository root and a nested directory: **8/8 private-key path checks failed**. The eight matching `.pub` public-key controls were correctly not ignored.

No actual key, credential, token, or secret content was read or created.

## Minimal correction

The follow-up adds only four exact basename patterns to `.gitignore`:

```gitignore
id_ecdsa
id_dsa
id_ed25519_sk
id_ecdsa_sk
```

Updated `.gitignore` blob: `4581b716cb328de4853e9114eea5d41e5fde75f6`.

## Test actually executed

- Test script: `test_gitignore_key_names.sh`, blob `743745e52f1cf741eb2b12d3643e647087f37df6`, SHA-256 `3be1d0575749c173da45e97c09f737ba428d741fa14d0b778e19fed8c8edcb98`.
- Runtime: local synthetic scratch Git repositories; `git check-ignore`; no project checkout, network, Oracle, Quant, or credentials.
- RED against the original PR #100 candidate `.gitignore`: 0/8 private-key paths ignored, 8/8 public-key controls not ignored, exit 1. Log blob `278d14c0f9ba83ee79381037b322835389c531f0`, SHA-256 `f6e6d8c687de5dedb040913ab0a9c2c5a9c1e34f16a2f9695c013b0816ec7047`.
- GREEN against the corrected `.gitignore`: 8/8 private-key paths ignored, 8/8 public-key controls not ignored, 0 failures, exit 0. Log blob `ea4b47ba0b6b624b61107f5b6782c6a13d2dfe86`, SHA-256 `a9fa273d9d54979f44c28bee3f41ac6f9a06eb829ffa3bc300de6686890ce4ee`.
- The same test script runs against the repository-root `.gitignore`, copied into a fresh temporary Git repository; the test does not alter this repository.

## Known tradeoff and limits

The existing broad `*.pem` pattern also ignores a synthetic public certificate named `public-root-ca.pem`. This was observed in both RED and GREEN. It is a known false-positive tradeoff, not a credential leak. No broad PEM allowlist was added because the extension alone does not distinguish public certificates from private-key material; deliberate force-add remains outside this guard.

This remains an accidental-addition guard for untracked files only. It does not remove already-tracked material, prevent `git add -f`, scan file contents, identify arbitrary secret filenames, or protect build contexts. The earlier tracked-file counterexample remains valid.

## Decision

Keep the correction on isolated follow-up branch `m01/local-secret-ignore-key-names-20261216`. Do not merge main or rewrite PR #100. The original PR #100 candidate is still unintegrated and substantially behind current main; its own reconciliation/review remains separate.

No rights, branch protection, workflows, credentials, tokens, services, deployment, runtime, Oracle, Quant, data, quotas, or STOP state were modified. No installation, spend, or activation.

## Final branch and main reconciliation

At the last recheck, current `main` was `4fbbea2cc2ca43ab8af93a67d1c401add810330d` (2026-12-16T02:41:52Z). The original PR #100 branch remained at `d9b5b550227e3ba997a874242c3986ebff73d04b`, OPEN/DRAFT, updated_at unchanged at `2026-12-16T00:13:41Z`. Compare current main → PR #100: 5 ahead / 165 behind. Compare current main → this follow-up: 13 ahead / 165 behind. Compare PR #100 exact parent → this follow-up: 8 ahead / 0 behind. The follow-up delta consists only of `.gitignore` (+4 patterns) and the four evidence files in this directory; it does not edit `ETAT.md`, the original PR branch, or current main. No rebase, merge, or PR creation was attempted.

A further read-only reconciliation observed main at `6aaf00a9325b31fd1af99fa7a4d70f52966d7cd4` (2026-12-16T02:43:27Z); its `.gitignore` remains the baseline blob `cd9422524dec32404545dd822deb7e9ed8ea749c`. PR #100 remains OPEN/DRAFT at its unchanged head `d9b5b550227e3ba997a874242c3986ebff73d04b`. Compare current main → PR #100: 5 ahead / 169 behind; current main → this follow-up: 14 ahead / 169 behind. No main or PR #100 update was performed.
