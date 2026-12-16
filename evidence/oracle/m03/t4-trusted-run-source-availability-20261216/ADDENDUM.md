# Addendum — GitHub Checks counterexample (read-only)

## Why this addendum exists

The initial receipt found no GitHub Actions runs, no workflow directory, and no combined commit statuses. A targeted counterexample check then queried the GitHub Checks API because a Check Suite can exist independently of Actions and legacy commit statuses.

## Exact observations

At the same pinned commits:

| Subject | Commit SHA | Check Suite ID | App slug | Suite status | Check runs |
|---|---|---:|---|---|---:|
| main | `f3f8aaa1a18ccf3ba9223aee825e87132dafcdc5` | `134378291388` | `claude` | `queued` | `0` |
| PR99 | `a1b8c0c180a0661059223985c967eef91091ef9b` | `134261825081` | `claude` | `queued` | `0` |
| PR106 | `146085b8dd14e7615c3d11513d5d74e46ef8b8a1` | `134347362395` | `claude` | `queued` | `0` |

The GitHub API `commits/{sha}/check-runs` response returned `total_count=0` and an empty `check_runs` list for all three commits. The corresponding `check-suites` response returned one suite per commit, each `queued`, with no conclusion.

A direct read of individual Check Suite objects was not available through the connected GitHub read surface (HTTP 400: endpoint not allowed). No attempt was made to trigger, rerun, cancel, or otherwise interact with these suites.

## Updated decision

- A GitHub Checks app surface exists (`app.slug=claude`), so the initial statement is narrowed: there are Check Suite objects, not zero GitHub check objects.
- No completed check-run, execution log, conclusion, or test evidence was observed for the three exact commits.
- The queued suites are not evidence that T4 red/green/oracle runs were executed, nor that the app is an authenticated protected run/identity source suitable for retry authorization.
- Detailed branch-protection rules remain UNKNOWN (the dedicated endpoint returned 403); branch metadata at the pinned main snapshot reported `protected=false`.
- Keep `PARK_T4_CONTROLLER_PATCH` and `UNKNOWN_OTHER_TRUSTED_RUN_SOURCE`. Do not authorize retry or promotion from a queued suite.

## Non-effects

Read-only API queries only. No suite was started or modified. No source, tests, ETAT, PR, branch protection, permissions, credential, service, runtime, Oracle, Quant, project, STOP/C2, cost, installation, deployment, or activation changed.
