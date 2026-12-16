# M06 — M04 public LIVE API consumer review

Date: 16 décembre 2026

**Verdict:** PASS_SCOPE_M06_M04_PUBLIC_LIVE_API_BOUNDARY_RECONCILIATION / PARK_FULL_PACKAGE_AND_LIVE_TRANSPORT / NO_CHANGE_REQUIRED_TO_MAIN_SOURCE / NO_PROMOTION.

## Scope

Read-only M06 consumer review of the M04 candidate that responds to the caller-owned reader provenance finding. It checks whether the public API now prevents a caller-supplied reader from producing a LIVE-labelled result, and whether the intended LIVE path owns reader construction. It does not rerun M04's 3-assertion witness or maintained tests.

## Exact objects

- Main base observed: 9f1f90e7742205ea9cf4b0c8f7a83a42388282e0; ETAT blob 2d29136ec3d3607260b2661c2bfa2b1ef1e8e0c3.
- M04 candidate branch: m04/owner-live-controller-owned-reader-20261216 @ d875cea2a68d0cbf615a795e6d2c7d59bca1dc23; merge-base e19111e5f3bd258a8cf0d0000b50e94711a7d01f; compare to current main at review: 6 ahead / 6 behind. No rebase, PR, merge or promotion.
- M04 receipt blob e6267904e9b9c09b07574acbf0154a041f117382.
- Candidate jarvis/owner_document.py blob 3095efa5ef5fa121057dfbabe309d3132fda527e; maintained tests/test_m04_owner_document.py blob f0da4a00dc0d6b0f33fad823c1f09ed6fa07e55d.
- Candidate witness blob bf6b2fb717efdd16a5b22e7b81d90282894a6057; terminal blob aca215572a646309ceab2a6721a0a2c094f1e390; SHA256SUMS blob f949731a6ee135ea22659d95872a3eef1f73dfae.
- Current main remains owner_document.py d799b845013d5b5e3c98d4a777f6da9523e5ee24 and tests/test_m04_owner_document.py af06d721bf04eec34b2c72b150189f68d5e92118. No source or maintained-test change is on main.
- Historical caller-owned-reader candidate remains distinct: m04/owner-document-live-mode-binding-20261216 @ 0c7d04340f4d7fab00f3270316c36449fec48432, source blob 10e6a0f0b7c88a60cfd190b66230a43121e104a7; its earlier provenance finding is not silently rewritten.

## Consumer verification

1. The new candidate renames the implementation worker to _inspect_documents. The public inspect_documents wrapper rejects LIVE_GITHUB_GET_ONLY with OWNER_LIVE_CONTROLLER_REQUIRED before it delegates to, or touches, the supplied reader. This closes the exact public-API counterexample where a caller-owned reader shadows head/read_document while satisfying isinstance checks.
2. The intended inspect_live path accepts no reader argument. It creates its own GhReadOnlyGet and GitHubDocumentReader inside the controller-owned function and calls _inspect_documents directly. The CLI's --github-live route calls inspect_live; local and historical capture continue through the public generic API.
3. The maintained test adds a BombReader whose head/read_document raise if consulted; a generic LIVE request must raise OWNER_LIVE_CONTROLLER_REQUIRED with zero worker calls. Local and historical delegation remain covered. The M04 source-derived witness reports 3 assertions PASS, exit 0. M06 re-fetched the receipt, source, test, witness and terminal blobs; it did not rerun the witness or maintained tests.
4. The worker _inspect_documents is private by Python naming convention, not a sandbox or OS/process boundary. Arbitrary code already executing in the same process can call it directly or monkeypatch Python objects. The M04 receipt explicitly acknowledges this. The candidate therefore establishes a supported public-API ownership contract, not isolation from hostile in-process code. This is an acceptable scoped correction only if the threat model treats arbitrary same-process code as trusted.
5. The candidate remains non-main and diverged. The maintained tests were not run in a complete checkout; the witness is a source-derived fragment, not a package import or live transport test. No GhReadOnlyGet invocation, token, network, real repository, runtime admission, credential isolation, OS STOP or end-to-end live operation was exercised.

## Decision and next action

Accept the narrow correction: the supported generic API no longer lets a caller-supplied reader request a LIVE-labelled inspection; the intended LIVE entry point owns reader construction. Do not describe this as a sandbox or a verified live transport. Keep PARK_FULL_PACKAGE_AND_LIVE_TRANSPORT and NO_PROMOTION.

Next useful action: M04 runs tests/test_m04_owner_document.py and tests/test_m04_live_owner.py in the exact checkout, challenges the private worker under the stated trusted-process threat model, and obtains distinct review before any integration. Live transport remains subject to its own admission.

No M06 code or tests changed. No permission, STOP/C2, cost, service, Oracle, Quant, project, credential, network, runtime, installation, deployment or activation was used or changed. The previous M06 chat's physical activity remains UNKNOWN; no global quiescence is claimed.