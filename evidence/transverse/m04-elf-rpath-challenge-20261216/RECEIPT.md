# Receipt — M04 ELF dynamic dependency / RPATH challenge

Date: 2026-12-16  
Role: Transverse / defensive challenge only  
Verdict: PASS_SCOPE_M04_RPATH_DEPENDENCY_CAPTURE_REPRODUCED  
Disposition: BLOCK_CREDENTIAL_HANDOFF_WITHOUT_DEPENDENCY_CLOSURE / PARK_M04_INTEGRATION

## Canonical pins

- Publication base: main 4119bcd6fbb24c4dc4875b6df54a8be217ac3934 (docs(M05): clarify main-only ETAT receipt change).
- ETAT at publication base: blob 86e4ce770725323861fb7d5226b9b1cd56f8712e.
- Current main jarvis/github_document.py: blob 13b895e77c469aac565068a063cf4ee0d8c9cd27.
- M04 candidate branch: m04/gh-elf-interpreter-guard-20261216, HEAD 689c27f893aaf23ccb89f950914f4cc6edf76825.
- Candidate source blob 4c4e7fde47f6029841236c73cace84360a1e5df0; candidate test blob 9728490c4214f85fab2d6510e12675b7d601c1fa; candidate receipt blob 0460dd7e425d8230fb09b75f894f3c3b841e91a9.
- PR93 remains OPEN/DRAFT, HEAD 6f42db654c533fe81f876b175b77271d8364305e. Candidate branch compare at publication: 9 ahead / 35 behind main, merge-base 715342880a4d19e0a11e8ceb84bdecfac326f963.
- ETAT already records dynamic dependencies/RPATH as unqualified (M04 ELF section, line 33 at publication). This challenge makes that declared limit concrete; it does not claim that M04 previously asserted the dependency closure was safe.

## Reproduction

The harness contains a function-level transcription of _pread_exact, _elf_interpreter and _trusted_executable from the pinned candidate source blob. It does not import the full JARVIS package or GhReadOnlyGet.

Environment: Linux x86_64, CPython 3.13.5, UID 0, /usr/bin/cc, readelf, sticky /tmp.

Fixture:
- Executable: UID 0, mode 0700, in a private temporary directory.
- ELF dynamic metadata: DT_RPATH=/tmp, DT_NEEDED=libjarvis_probe_*.so.
- Shared library: UID 65534, mode 0644, stored directly in sticky /tmp.
- Child environment: explicit allowlist including only a synthetic GH_TOKEN; LD_PRELOAD and LD_LIBRARY_PATH absent.
- The library constructor writes the synthetic sentinel to a file in the private fixture directory.

Executed result (terminal log is preserved verbatim):
- GUARD_ACCEPTED_RPATH_EXECUTABLE=True
- FOREIGN_LIBRARY_CAPTURED_GH_TOKEN_SENTINEL=True
- Captured value: SYNTHETIC-ONLY-M04-RPATH
- Control executable without the dependency: guard accepted, no capture.
- Exit 0.

The first exploratory compile used the linker's default --as-needed behavior and omitted the unused library from DT_NEEDED; that attempt did not exercise the dependency path. The corrected harness uses --no-as-needed and asserts the exact RPATH and NEEDED metadata before running the child.

## Interpretation and limits

The candidate guard validates the executable and its PT_INTERP chain, but does not parse or validate DT_NEEDED, DT_RPATH or DT_RUNPATH, nor the ownership/modes of the resolved shared-library files. A root/current-UID-owned executable can therefore pass the path guard while the dynamic loader loads a foreign-owned library from a sticky, world-writable directory; that library inherits the allowlisted GH_TOKEN.

This is a synthetic proof of the guard's generic boundary, not proof that the production gh binary currently has RPATH=/tmp. No real gh, real credential, network, project, Oracle, Quant service or production runtime was used. No actual GhReadOnlyGet package import/full-suite run was performed. Only DT_RPATH was exercised; DT_RUNPATH, DT_AUDIT, DT_DEPAUDIT, complete dependency closure, vendor provenance, ARM64 and binfmt_misc remain unqualified.

## Decision and next action

- Keep PR93 OPEN/DRAFT and do not treat the PT_INTERP guard alone as a complete credential-handoff security guarantee.
- Before any real credential-bearing use, M04 must either pin a trusted binary and demonstrate its dependency closure/provenance, or add an admitted control for dynamic loader dependencies and search paths.
- M04 retains ownership of source, implementation, integration and qualification. This receipt changes no M04 source, PR, main, ETAT, permission, service, runtime or STOP.
- This is a scoped BLOCK on credential handoff, not a global STOP and not a permission grant.

## Artifact hashes

- reproducer.py: Git blob 533ed269edf11f376c75c27168dc1be228f57b3c, SHA-256 b0fe307e72c1aa7d789cc90a6b69855284d921d98a7c6c73c565ba316c553988.
- terminal.log: Git blob 85dc6ed55394666ecd446d878babd5e48b28402c, SHA-256 0f9bd4a8843f847fe4cd6602da0566780326b70d6fe5b45115c721d13e87b062.
