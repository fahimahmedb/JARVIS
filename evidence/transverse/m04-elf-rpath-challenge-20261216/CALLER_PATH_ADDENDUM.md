# Caller-path addendum — M04 RPATH dependency challenge

Current canonical observation: main f3f1c4965eabdac48a66733b788e15cf46f271a7.

## Actual repository call path found

A bounded scan of all 17 Python modules under jarvis/ found these references:
- jarvis/owner_document.py, blob d799b845013d5b5e3c98d4a777f6da9523e5ee24.
- jarvis/github_document.py, blob 13b895e77c469aac565068a063cf4ee0d8c9cd27.
- jarvis/m04_controller.py, blob 044a820bccb84ff87db9744c21e6953feddf1538.

The OWNER manual pilot pins LIVE_GH to /usr/bin/gh. Its _trusted_live_gh() checks the executable exists, is not a symlink, is executable, is root-owned, and is not group/world writable. It does not inspect the binary's DT_NEEDED, DT_RPATH, DT_RUNPATH, DT_AUDIT or DT_DEPAUDIT metadata.

inspect_live() then calls GhReadOnlyGet(REPOSITORY, gh, home, token, ...). In github_document.py, GhReadOnlyGet builds an explicit child environment containing GH_TOKEN and starts the child with subprocess.Popen(..., env=self._env). The RPATH counterexample therefore exercises the same relevant environment boundary.

## Qualification limits

- owner_document.py describes this as a manual OWNER pilot, not a model, permanent service or runtime identity admission. It requires the OWNER account and an interactive hidden token.
- The executable path is fixed to /usr/bin/gh; it is not selected by the model or an arbitrary request.
- The actual /usr/bin/gh bytes, owner/mode, version, provenance, DT_NEEDED, RPATH/RUNPATH and dynamic dependency closure on Oracle were not inspected. Oracle access is not admitted in this lot.
- The candidate branch m04/gh-elf-interpreter-guard-20261216 is not integrated; PR93 remains OPEN/DRAFT. Its PT_INTERP validation does not close the demonstrated dynamic dependency path.
- The synthetic test does not prove that the real /usr/bin/gh has RPATH=/tmp. Actual-instance exposure remains UNKNOWN, not a production incident.

## Decision

Keep real credential-bearing use BLOCKED until the actual pinned /usr/bin/gh binary and its dependency closure are qualified, or an admitted control validates the dynamic loader search/dependency chain. No attempt was made to run the OWNER pilot, read the Oracle binary, enter a token, access a real project or contact GitHub from the synthetic child.
