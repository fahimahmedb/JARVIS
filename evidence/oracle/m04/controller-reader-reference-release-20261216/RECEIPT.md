# M04 DEV — release of the reader reference after controller exit

Date: 16 December 2026.

**Verdict:** PASS_SCOPE_M04_CONTROLLER_READER_REFERENCE_RELEASE / NO_CHANGE_REQUIRED_TO_CONTROLLER_SOURCE / PARK_FULL_PACKAGE_AND_INTEGRATION.

## Exact subject and ownership

- Evidence-only branch: m04/controller-reader-reference-release-20261216.
- Base: M04 candidate branch m04/controller-m03-project-binding-20261216, HEAD 5ae667f920f9b87b2d24045b61520e4eb854ec7d.
- Exact controller source: jarvis/m04_controller.py, blob 77450c3f3bdbb204b610fe25c7c974a6814b2a56, source commit 818c6cec17eed67036c3ae216749eecbb2691e5f.
- Exact dependency chain on that candidate: jarvis/github_document.py, blob 13b895e77c469aac565068a063cf4ee0d8c9cd27. GitHubDocumentReader.__init__ stores the injected transport in self._get (line 47); GhReadOnlyGet.__init__ stores the supplied token in self._env["GH_TOKEN"] (lines 227–228).
- Current main observed during this lot: ba0e05b868fd31e590a2e0458db3c1aee9e4152f; ETAT blob 20385d0b832338fce137b2584a6a6d9293d71c30. No main or ETAT mutation in this lot.

## Question and exact source behavior

The result_reader callback closes over the controller-local reader. That reader retains the transport, and the transport retains the synthetic token in its environment. The exact controller finally block sets revoked, then assigns both reader = None and transport = None. This lot checks that the closure cell is cleared after context exit, the reader/transport objects become garbage-collectable, and an escaped callback still fails closed.

## Executed witness

- Runtime: CPython 3.13.5, Linux x86_64, isolated local scratch.
- The witness embeds the exact controller source and recomputes its Git blob SHA-1 before compiling the exact guarded_document_controller AST node.
- Dependencies are stubs: no JARVIS package import, native Hermes registry, real transport, Popen, network or repository read. The stub transport holds only SYNTHETIC_ONLY_M04_TOKEN.
- Final terminal: 5/5 controller checks PASS, plus one mutation control PASS:
  1. reader and synthetic token present while context is open;
  2. escaped callback's reader closure cell is None after exit;
  3. reader and transport become garbage-collectable;
  4. escaped callback refuses with DOCUMENT_REVOKED;
  5. reader cell remains None;
  6. mutation control: removing only reader = None retains the reader and synthetic-token transport even though the callback is revoked.
- The first harness draft failed its exact-blob self-check because the generated script encoded the Git blob NUL delimiter incorrectly. A later mutation-control draft had a double-brace dict literal. Both harness-only defects were corrected; neither changed the candidate source. Only the final successful terminal is claimed.

## Durable artifacts

- witness.py: Git blob 760b1ff8c426583481b2a8b73fb85b3f1710fb14; SHA-256 0a5fdfd3cde504bb25b8dcddcb916fe7797a0822097fd3ac045f4cf9550bc5d2.
- terminal.log: Git blob 098d9c49e557d63faeca6532bd4bd842ae41324c; SHA-256 abab3fe2a29a484e04a484ff8b94a5f367c8b083260f65a82eaa1563c40404c3.

## Limits and decision

- NO_CHANGE_REQUIRED: the candidate already contains the two reference-release assignments; no product patch is justified by this witness.
- Object-reference release and garbage-collectability are not secure memory erasure. No zeroization, concurrent in-flight callback lifetime, full package suite, native Hermes registration/deregistration, or real credential isolation is proved.
- No real token, network, real project, Oracle, Quant, service, permission, STOP, cost, activation or admission was used or changed.
- Old M04 chat physical activity remains UNKNOWN; this evidence-only branch does not claim quiescence. Candidate branch and PR93 remain untouched.
- BLOCK_M04_SOURCE_READER_COMPATIBILITY remains open; T03 remains NON_EXECUTED; T04 remains BLOCK_REAL_M04_ADMISSION. The project-binding candidate remains unintegrated, and the M03 trusted-status provenance/freshness/STOP dependency is not solved here.

**Next admissible step:** use the exact full checkout in an authorized DEV environment to execute the maintained M04 regression suite and obtain the distinct review required before integration; keep the Hermes bridge and any real-project admission parked until their independent prerequisites are met.
