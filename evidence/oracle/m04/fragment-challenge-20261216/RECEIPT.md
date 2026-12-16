# M04 — fragment challenge: HOME ancestry and OWNER executable privilege bits

**Verdict:** PASS_SCOPE_M04_FRAGMENT_CHALLENGE_22_22 / PARK_PACKAGE_TESTS_PENDING_EXACT_CHECKOUT / BLOCK_CREDENTIAL_HANDOFF_WITHOUT_ELF_CLOSURE / UNKNOWN_REAL_CALLER_PATH.

## Canonical base and source pins

- Current main at receipt creation: f9a792a5ac00c070567f9a5b0931697c4ddd90b5.
- Current ETAT.md blob: dbed19dee2ed50e5a3a69e316d53dd7374cc8aa3.
- HOME ancestry candidate: branch m04/gh-config-parent-guard-dev-20261216 @ cb09c563e5e7d2044af1042d69a5ea07ff0b44b9; jarvis/github_document.py blob b0af82fd88e9c737f3ecbb53300bdbfd6a35e1be; maintained test blob 74525d64c367dea6b52050ba548ae6a1ca84f317; prior receipt blob 5585c804095f5fe3ac4d3c18c50d433b60759a84.
- OWNER setuid/setgid candidate: branch m04/owner-live-setid-guard-code-20261216 @ f98d8252998ca8709786bc41df87c05934c065d9; jarvis/owner_document.py blob 6ebff6339bb59fda3ecbb53300bdbfd4e71d305; maintained test blob c0d0aca8cf5bf8c9433748ef1d96be942524eac1; prior receipt blob 6d38dbbd2667438dd8b9e60952be2c4b5eb64dc5.
- Main currently still has jarvis/github_document.py blob 13b895e77c469aac565068a063cf4ee0d8c9cd27 (without the parent-chain helper) and jarvis/owner_document.py blob d799b845013d5b5e3c98d4a777f6da9523e5ee24 (without the setuid/setgid predicate).
- Separate reader-ownership candidate m04/owner-live-controller-owned-reader-20261216 @ d875cea2a68d0cbf615a795e6d2c7d59bca1dc23 has owner_document.py blob 3095efa5ef5fa121057dfbabe309d3132fda527e; its _trusted_live_gh() predicate also lacks the setuid/setgid rejection. The setid guard therefore remains to be carried into whichever reader-ownership candidate is ultimately retained. No rebase or merge was performed.
- Against current main, parent-chain branch is 3 ahead / 10 behind (merge base a37961169fb697f164a7636dd8fc6c55bb8ce5f6); setid branch is 3 ahead / 13 behind (merge base 3223f7651c9ee405b715702c088e43713c59cb93); reader-ownership branch is 6 ahead / 25 behind (merge base e19111e5f3bd258a8cf0d0000b50e94711a7d01f). Each remains a separate candidate; no branch was rebased, merged, or promoted.

## Test actually executed

- Runtime: CPython 3.13.5, Linux 6.18.64 x86_64, UID/EUID 1000.
- Command: python3 -I -S -B /mnt/data/m04-fragment-challenge-20261216.py.
- Exit: 0. Terminal: 22/22 PASS.
- Six HOME-chain assertions: trusted private directory beneath real root-owned sticky /tmp accepted; 0777 non-sticky ancestor refused; symlink ancestor refused; missing and relative paths refused; wrong input type refused.
- Four constructor-fragment assertions: valid private HOME/config accepted; non-sticky writable ancestor refused; config mode other than 0700 refused; nonempty config refused.
- Twelve OWNER guard-fragment assertions: root-owned 0755 accepted; setuid, setgid, both bits, group-writable and non-root-owned executable refused; symlink and non-regular executable refused; root caller, OWNER/model UID collision, wrong real UID and wrong effective UID refused.
- Witness SHA-256: e589b95b75390434399730895f858f077da556a1a2a7f462e037c5107624b2c9.
- Terminal SHA-256: 088d47ac27fdb4c0e24c20b56c57adf02fe13092c3e4af21c60a17ce3ccd5649.

## Exact scope and limitations

The witness copies the exact _trusted_private_directory_chain fragment and the exact GhReadOnlyGet.__init__ validation body from the pinned candidate source. It also copies the exact _trusted_live_gh() identity/executable predicate from the setid candidate, with fake pwd, os, and executable metadata. The constructor harness never calls __call__ or Popen.

This is a fragment-level challenge, not an import of the JARVIS package. The candidate unittest files, maintained OWNER/live/document-reader tests and full package suite were not executed. No exact JARVIS checkout, .git, or project package is mounted here; the only initial project file was /mnt/data/JARVIS-reference.md. The real caller path remains UNKNOWN. The same-UID/root threat is outside this helper's stated boundary. No real /usr/bin/gh, token, credential, network, process child, Oracle, Quant service, project, permission, STOP, deployment or activation was touched.

The result does not close the ELF loader closure (PT_INTERP, DT_NEEDED, RPATH/RUNPATH, AUDIT/DEPAUDIT, FILTER/AUXILIARY), source-reader compatibility, T03 NON_EXECUTED, T04 BLOCK_REAL_M04_ADMISSION, or C2 STOP/NON_EXECUTED. Credential handoff remains blocked.

## Next action

On an exact authorized checkout, run the two maintained candidate tests plus the existing OWNER/live/document-reader regression suites. Reconcile the independent parent-chain and setid changes with the reader-ownership branch without losing the setid predicate. Keep the full ELF closure and exact caller path as separate blockers. No credential handoff, live run, merge or promotion before those proofs.


## Candidate composition review

A static comparison of the exact source blobs shows that the two GitHub transport hardening candidates are independent edits to the same file, not additive complete candidates:

- Main github_document.py blob 13b895e77c469aac565068a063cf4ee0d8c9cd27 contains neither helper.
- Parent-chain candidate blob b0af82fd88e9c737f3ecbb53300bdbfd6a35e1be contains _trusted_private_directory_chain and its constructor call, but no PT_INTERP/ELF parser.
- ELF candidate blob 4c4e7fde47f6029841236c73cace84360a1e5df0 contains the PT_INTERP resolver and recursive interpreter checks, but no _trusted_private_directory_chain. The prior pinned challenge receipt 58a2107d802df79d7771618a4630534ce39f0ab4 records the DT_FILTER/DT_AUXILIARY bypass and synthetic environment capture; that witness was reused, not rerun here.
- Therefore, neither branch alone closes the combined transport/credential boundary. A future candidate must preserve the parent-chain check and close the complete loaded-object metadata paths, then run the maintained package tests. No rebase or merge is justified by this fragment challenge.

The owner-document candidates are similarly non-composable without a small explicit carry-over:

- Main owner_document.py blob d799b845013d5b5e3c98d4a777f6da9523e5ee24 has no setuid/setgid rejection.
- Setid candidate blob 6ebff6339bb59fda3ecbb53300bdbfd4e71d305 adds that rejection.
- Reader-ownership candidate blob 3095efa5ef5fa121057dfbabe309d3132fda527e also lacks it. If that reader candidate is retained, the setid predicate must be preserved in the same source file before any credential-handoff qualification.

This is source-level composition analysis only. It does not qualify the actual gh binary, its loader closure, the caller's runtime HOME path, or any credential. All candidate branches remain separate; no PR, rebase, merge, or promotion was performed.
