# M04 — OWNER live executable setuid/setgid guard

**Verdict:** `PASS_SCOPE_OWNER_LIVE_SETID_GUARD_FRAGMENT` / `FINDING_OWNER_LIVE_GH_SETID_BITS_NOT_REJECTED` / `BLOCK_CREDENTIAL_HANDOFF` / `PARK_OWNER_LIVE_GH_PATCH_PENDING_FULL_CHECKOUT_AND_REVIEW`.

## Exact source and scope

- Base `main`: `e39d028587001fe3d127dddc77b7f9c504c0f224`.
- `jarvis/owner_document.py` blob: `d799b845013d5b5e3c98d4a777f6da9523e5ee24`, function `_trusted_live_gh()`, exact source lines 134–150.
- Candidate comparator: PR93 `jarvis/github_document.py` blob `d264b858568b4c0dbaf33493d14448618c43ab6b`; its `_trusted_executable()` rejects `S_ISUID|S_ISGID`, but main OWNER path does not call that candidate helper.
- The current OWNER predicate checks root ownership and group/other write bits only. It does not reject setuid or setgid mode bits.

## Executed witness

- Python 3.13.5, local isolated process, real UID 0; exact function body copied from the pinned source blob and executed with stubbed account IDs, a synthetic path object, and synthetic stat metadata.
- Eight assertions, exit 0:
  - Current guard accepts normal `0755`, setuid `04755`, and setgid `02755`; rejects group-writable `0775`.
  - Proposed predicate accepts `0755`; rejects `04755`, `02755`, and `0775`.
- Arithmetic: `04755 & 0022 = 0`, `04755 & 04000 = 04000`; `02755 & 0022 = 0`, `02755 & 02000 = 02000`.
- `witness.py` SHA-256 `c9455ac7634a4ee4a6b796adbec920115e0563d5efba350f6b0bce7a8eb14a4c`; `terminal.log` SHA-256 `36482d4ab3dd4e67e5f324a96e805884e9fff323fdea249345187d7c6235c0e9`; patch SHA-256 `3bdd968f8a82e44ac38e0fd79b695802182ffc09cf7042405f20718f54df95c9`.
- Metadata correction: the captured witness output says source lines 134–147; the fetched source range and function body actually span lines 134–150. The embedded code includes the complete function through `return gh`; this is a line-label typo only and does not change the executed assertions.

## Minimal proposed correction

Reject `info.st_mode & (stat.S_ISUID | stat.S_ISGID)` in `_trusted_live_gh()`, in addition to the existing owner and group/other-write checks. The patch is stored for review only; it has **not** been applied to product code.

## Limits and decision

Linux `execve(2)` applies setuid/setgid bits to effective IDs unless conditions such as `no_new_privs`, a `nosuid` mount, or ptrace suppress the transformation: https://man7.org/linux/man-pages/man2/execve.2.html. Actual `/usr/bin/gh` mode, mount flags, `no_new_privs`, file bytes and runtime remain UNKNOWN. No actual privilege transition, credential exposure, executable, Popen, host, mount, network, Oracle or Quant was tested or touched.

Evidence-only branch. No source, product, PR, permission, STOP, service, runtime, deployment or activation modified. Next step after an exact authorized checkout: apply the minimal patch on a dedicated DEV branch, add package-level regression tests, run the maintained M04 suite, and obtain a distinct review. Credential handoff remains BLOCKED until the complete loader closure and executable privilege bits are qualified.
