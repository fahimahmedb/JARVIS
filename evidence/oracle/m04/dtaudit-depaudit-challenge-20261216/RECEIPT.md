# M04 — DT_AUDIT / DT_DEPAUDIT credential-handoff challenge

Date: 2026-12-16  
Role: M04 — bounded defensive challenge, evidence-only  
Verdict: PASS_SCOPE_M04_DTAUDIT_DEPAUDIT_SYNTHETIC_CHALLENGE  
Disposition: FINDING_ELF_AUDIT_TAGS_NOT_CLOSED / BLOCK_CREDENTIAL_HANDOFF_WITHOUT_LOADER_METADATA_CLOSURE / PARK_M04_INTEGRATION

## Exact subject and canonical pins

- Current main: ff0c245efc52ba186ef590180c3d8ddd8d38bea1; tree f91d105c05f8fddf8f5637918b0885cbfbaa51cb.
- Current ETAT.md blob: 568b31ee2e0a3c9aac78de2378b07b3bd6ddc49d.
- PR93 remains OPEN / DRAFT / unmerged, HEAD 6f42db654c533fe81f876b175b77271d8364305e; compare to current main: 12 ahead / 134 behind, merge-base 90fedf852c8f2b9677f9e91a3e204f635601d000.
- PR93 candidate source jarvis/github_document.py blob d264b858568b4c0dbaf33493d14448618c43ab6b; maintained test blob 7ff2570c07cb5ba64891ffac9360be40d9b47f8d.
- Main owner path owner_document.py blob d799b845013d5b5e3c98d4a777f6da9523e5ee24; main github_document.py blob 13b895e77c469aac565068a063cf4ee0d8c9cd27.
- Prior RPATH challenge, not replayed: support/transverse-m04-elf-rpath-challenge-20261216 @ 27edb865ed2d785a61cac4c7b9240ee7a5667a43; receipt blob 7c9e745110f7197fdd54dccd571c69d628bd3ba8.

## Source review (static, exact blobs)

The PR93 candidate helper _trusted_executable, lines 42–96, walks path components, validates ownership and modes, rejects shebang scripts, and returns a canonical native executable path. It does not parse the ELF dynamic section or inspect DT_AUDIT / DT_DEPAUDIT. The maintained PR93 test file has no regression for either dynamic tag.

The current main owner path is separate from PR93: owner_document.py lines 134–150 checks the fixed /usr/bin/gh path, root ownership and group/world write bits; inspect_live then constructs GhReadOnlyGet and passes its token. Main github_document.py contains the token-bearing Popen environment. The exact production /usr/bin/gh bytes and ELF metadata were not inspected. This review therefore does not claim that Oracle's current binary contains either tag.

## Executed synthetic reproduction

Environment: Linux x86_64, UID 0, Debian cc 14.2.0, GNU ld 2.44, GNU readelf 2.44.

Fixture:
- Native ELF executables: root-owned, mode 0700, in a private scratch directory.
- Audit module: foreign UID 65534, mode 0644, placed in sticky /tmp.
- Module entrypoint la_version reads GH_TOKEN and writes only that value to a scratch marker.
- Child environment is created with env -i and contains PATH, HOME, GH_CONFIG_DIR and a synthetic GH_TOKEN. LD_PRELOAD, LD_AUDIT and LD_LIBRARY_PATH are absent.
- readelf -d confirms the exact DT_AUDIT or DT_DEPAUDIT tag and the absolute audit-module path.

Results:
- DT_AUDIT: PASS_DT_AUDIT_CAPTURE — foreign-owned audit module captured SYNTHETIC-ONLY-M04-DT-AUDIT.
- DT_DEPAUDIT: PASS_DT_DEPAUDIT_CAPTURE — foreign-owned audit module captured SYNTHETIC-ONLY-M04-DT-DEPAUDIT.
- Negative control with neither tag: PASS_CONTROL_NO_CAPTURE.
- Overall terminal: PASS_SCOPE_M04_DTAUDIT_DEPAUDIT_SYNTHETIC_CHALLENGE.

The exact candidate _trusted_executable function and GhReadOnlyGet package were not executed by this harness. The connection is a static source review plus a separately executed dynamic-loader fixture: the fixture is a root-owned native ELF satisfying the candidate's documented path/mode/shebang predicates, while the loader honors its embedded audit tags. No claim is made that the production gh binary has those tags.

## Scope, limits and decision

This proves that on the tested Linux x86_64 toolchain, an ELF can load a foreign-owned audit module through DT_AUDIT or DT_DEPAUDIT and expose the process environment to it, even when LD_PRELOAD, LD_AUDIT and LD_LIBRARY_PATH are absent. It extends the earlier RPATH challenge; that challenge was not rerun.

It does not prove that the real /usr/bin/gh on Oracle contains these tags, that an actual credential was exposed, or that the production runtime is exploitable. No real GH_TOKEN, gh CLI, network request, GitHub request, project, Oracle, Quant service, Hermes runtime or production binary was used.

Decision:
- Keep the credential-bearing handoff BLOCKED until the exact production binary is pinned and its loader metadata/dependency closure is qualified, including at minimum PT_INTERP, DT_NEEDED, DT_RPATH, DT_RUNPATH, DT_AUDIT and DT_DEPAUDIT; alternatively, use an admitted control that closes these loader paths.
- Keep PR93 OPEN/DRAFT. No product patch, rebase, merge, integration or admission is proposed by this receipt.
- Preserve BLOCK_M04_SOURCE_READER_COMPATIBILITY, T03 NON_EXECUTED and T04 BLOCK_REAL_M04_ADMISSION. No STOP is lifted; this is a scoped credential-handoff BLOCK, not a new global STOP.

No main, ETAT, PR, product source, permission, service, runtime, cost, project or activation was changed. No independent reviewer approval is claimed.

## Artifact identities

- reproducer.sh Git blob: 0532d913e3af838451ee0fb9263f556829a9a83c; SHA-256 87404ba83f08d71209f02900aea77758cd22f497dc82be59454d11eb7e32efbb.
- terminal.log Git blob: 690de3378124c3c3e8b0e76e54fefbf47b6e3678; SHA-256 31ea7ec01ac8904f8a89f6e97328edbd54607fa7320bf32a51a4209f72b397c2.
- SHA256SUMS Git blob: ba843aa530c06de7a2a29d5e6b3cd7e181a3ef4a.
