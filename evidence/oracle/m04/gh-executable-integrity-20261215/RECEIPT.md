# M04 — GH executable path integrity guard

Date: 2026-12-15. Status: DEV_ONLY_CANDIDATE / isolated branch / not merged / not admitted.

## Scope and pins

- Original branch ancestry began at main 21bea668bde75ae85fdb42f1de5b0aac32fff471.
- Current main refresh target: 90fedf852c8f2b9677f9e91a3e204f635601d000.
- Baseline source: jarvis/github_document.py blob 13b895e77c469aac565068a063cf4ee0d8c9cd27.
- Candidate source: jarvis/github_document.py blob 120d9aeaaeafde7edbf1b51ee57443c6e557bbbb.
- Maintained focused test: tests/test_m04_executable_integrity.py blob fcb5f06c34f3bf420fffb20f22f1c11e2cbe38e3.
- Current supplemental fragment harness: evidence/oracle/m04/gh-executable-integrity-20261215/fragment-harness.py blob 862fd6d0314e09c3991c6141c2783a74a9178139.
- Terminal log: evidence/oracle/m04/gh-executable-integrity-20261215/terminal.log blob b4a271e0d8339a6225ccdb23674944e705d36c4c.

## Observed counterexamples

Baseline RED on the original GhReadOnlyGet fragment:

1. An executable and its parent directory with group/world write permissions were accepted. The synthetic child received the synthetic GH_TOKEN in its environment and wrote it to a local fixture file.
2. A symlink in sticky /tmp, owned by a different UID and pointing to an otherwise protected executable, was accepted.
3. The transverse challenge on PR93 then demonstrated a nested-chain gap: a trusted outer symlink could point to a foreign-owned intermediate symlink in /tmp. The previous helper checked the outer path and final resolved parents but missed that intermediate link. The unresolved path passed to Popen could therefore be redirected after validation.

The nested-chain finding and its owner comments are recorded at:
- https://github.com/fahimahmedb/JARVIS/pull/93#issuecomment-7739076475
- https://github.com/fahimahmedb/JARVIS/pull/93#issuecomment-7739081122
The supporting baseline witness is retained on branch support/transverse-m04-gh-nested-symlink-review-20261215:
- review receipt blob e82bb9ca4e06b1b249d195e900eb018a34a97c9f
- witness blob 0024408bb89e25a7972be6aa93657e53454986f6
- terminal blob 06794a1a8f340cf04e599c0742cecc3d3887d422

The owner challenge is a same-principal project comment, not an independent reviewer approval.

These are local synthetic counterexamples, not real credential leaks: no real token, network request, GitHub read, model, or project was used.

## Minimal correction

_trusted_executable() now walks the path in order rather than relying on Path.resolve plus a partial lstat set:

1. Requires an absolute path and checks the root directory.
2. Processes every path component, including .., in filesystem order.
3. Follows each relative or absolute symlink target and checks the owner of every encountered symlink; only root/current UID are trusted.
4. Checks every traversed directory is root/current-UID owned and not group/world writable unless sticky.
5. Rejects symlink loops and chains longer than 40.
6. Requires the final target to be a regular executable owned by root/current UID, with no group/world write or setuid/setgid bits.
7. Returns the canonical path with no symlink components. GhReadOnlyGet stores that exact path in _gh and later passes it to Popen.

The constructor retains GH_EXECUTABLE_UNAVAILABLE for missing/non-executable paths; unsafe path chains return GH_EXECUTABLE_UNTRUSTED before any child is spawned.

## Executed verification

Python 3.13.5, isolated local scratch. The maintained test file was executed against a minimal scratch package containing the exact _trusted_executable helper, GhReadOnlyGet constructor, _check_running and __call__ fragments, plus strict_json and Refusal stubs. This is not a full checkout/package run.

- Root (UID 0): 18/18 PASS.
- Unprivileged UID 65534: 13 PASS, 5 explicit SKIP for tests requiring root/chown/lchown and sticky /tmp ownership manipulation.
- Covered cases: trusted executable, direct and sticky-directory safe links, canonical target pinning, foreign-owned file and directory refusal, direct and nested foreign-owned symlink refusal, symlink path with .., relative symlink target containing .., trusted nested-chain replacement after construction, group/world writable executable and parent refusal, setuid/setgid refusal, symlink loop refusal, exact 40-link acceptance, and >40-link refusal.
- The trusted nested-chain replacement test patches Popen and verifies its argv uses the original canonical executable even after the inner symlink changes. The env contains only the synthetic string SYNTHETIC-ONLY.
- Refusal tests assert Popen is not called.
- Scratch SHA256: exact fragment module 1d856d66144f8782930f7e0564ac857bdbaa16f03a54f28593a506b3eafa8419; maintained test scratch copy e04006cb192acbd616178e1f28e0879dc3f119d4e8e325d54e85ef37b8fe1999; root log dfbb0c9553f9838d6e3a09cb9608686252c0e790997b60d0b05497e103f4aaff; unprivileged log 697c20ad834dfe52f924679012d6f5c862ce8440ccddbf839756a19be433bad8; combined terminal 5d50522c42c1a6d54f822ac0cd328fdf2e087b8434a6f6e72a9ed83087ad7daf.

Scratch setup corrections are disclosed in terminal.log; only final successful executions are counted. The supplemental fragment-harness.py is updated to the same current resolver and includes its own local cases, but the maintained unittest file above is the recorded executed suite.

## Limits and decision

This hardens only the executable filesystem path trust boundary. It does not pin or attest the gh binary version/hash or vendor provenance, prove effective GitHub token scope, prove the runtime identity is read-only, isolate a real credential store, admit network transport, qualify native Hermes, or execute T03/T04. A root/current-UID owner remains trusted and can replace its own files.

Decision: PASS_SCOPE_M04_GH_EXECUTABLE_PATH_GUARD_FRAGMENT / DEV_ONLY; candidate remains isolated and unmerged. No real credential, network, project read, model, Hermes, permission change, STOP change, activation, or admission.

Branch refreshed with force-with-lease onto current main 90fedf852c8f2b9677f9e91a3e204f635601d000; candidate code commit fede89d65553d4a75b3869d63970b3b3d16b78cd has that exact parent. GitHub compare reports 5 ahead / 0 behind and exactly five changed paths (this receipt, fragment harness, terminal log, jarvis/github_document.py, and tests/test_m04_executable_integrity.py). The only main-side change since 27d60 is an ETAT-only M06 review note; no M04 code conflict. No ETAT or other M04 product path was overwritten. PR93 remains OPEN/DRAFT; the owner challenge is not an independent review. Full-checkout execution of tests/test_m04_executable_integrity.py and transport regressions remain due. T03 remains NON_EXECUTED; T04 remains BLOCK_REAL_M04_ADMISSION.
