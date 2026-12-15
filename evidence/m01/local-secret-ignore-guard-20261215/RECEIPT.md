# M01 — defensive local-secret ignore guard

Date: 2026-12-15
Status: PASS_SCOPE_LOCAL_SECRET_IGNORE_GUARD / PARK_SECRET_CONTENT_SCAN / PARK_MAIN_INTEGRATION_PENDING_REVIEW

## Scope and isolation

Independent M01 repository-hygiene change. No overlap with M01 PRs #83 (mission timing), #84 (short projection), #85 (cgroup write counters), #89 (GGUF metadata type guard), or the separate Hermes phase-topology workstream.

Base: `main` at `179f04165cb0705ca08f01c9baf8d81244404877`.
The immediately preceding `main` commit `179f04165cb0705ca08f01c9baf8d81244404877` changes only `ETAT.md) relative to `6401e2fc21c891c00f7c2be44063d488699550e6`; the repository path inventory therefore remains the previously read 1,010-entry, non-truncated tree.
Baseline `.gitignore` blob: `cd9422524dec32404545dd822deb7e9ed8ea749c`, containing only `__pycache__/`, `*.pyc`, and `var/`.

## Read-only inventory

- Recursive Git tree at `6401e2fc21c891c00f7c2be44063d488699550e6`: 1,010 entries, `truncated=false`.
- Zero tracked path-name matches for the reviewed patterns: `.env` / `.env.*`, `id_rsa`, `id_ed25519`, `authorized_keys`, `credentials*`, `secrets*`, and `*.pem`, `*.key`, `*.p12`, `*.pfx`.
- `.dockerignore` is absent (GitHub contents API returned 404).
- This was a path-name inventory only. No file contents were searched for credentials, and no secret, token, key, or credential was read or handled.

## Minimal defensive change

Branch: `m01/local-secret-ignore-guard-20261215`
Base SHA: `179f04165cb0705ca08f01c9baf8d81244404877`
Change commit: `a9ca5c3717710e9b7605ba17ad06219ee0205871`
Updated `.gitignore` blob: `9e8b578e2ddc2010f88291d3af95c121e4132306`

Added ignore rules for local `.env` and `.env.*` files (with `.env.example` explicitly allowed), `*.key`, `*.pem`, `*.p12`, `*.pfx`, `id_rsa`, and `id_ed25519`. Existing ignore rules were preserved.

## Test actually executed

Synthetic-only scratch Git repository; no project checkout, credentials, network, Oracle, or Quant access.

- Test script blob: `871d90ce0bba8b668e76da247f18af7ec778eb5e`; SHA-256: `cedf1f4a191f9115a11adf51e2b3b716a3c68bbddba812eb4c9967c8c69ea16f`.
- Output blob: `2d64ecae6de6a38316b1cd8f6d786fa4b343ebd9`; SHA-256: `cc76c7726e74fbc6cb857bd38b7aae684d19350299478780022a433a6bf90fb1`.
- 11 synthetic untracked credential-like paths were ignored.
- Root and nested `.env.example` remained addable.
- Counterexample: `already-tracked.pem`, committed before the ignore rules, remained tracked.
- The script was rerun after publication; exit 0 and output byte-for-byte matched the published log.

## Limits and decision

This is an accidental-addition guard for untracked local files, not a secret scanner or security boundary. It does not remove already-tracked material, prevent `git add -f`, catch arbitrary filenames or protect Docker build contexts. The tracked-file counterexample is explicitly preserved; no stronger claim is made.

No rights, branch protection, workflows, secrets, tokens, services, deployment, runtime, Oracle, Quant-Trade, data, quotas, or STOP state were modified. No installation, spend, or activation.

Decision: keep the candidate on its isolated branch; do not merge to `main` in this lot. Main integration remains pending review/owner direction.
