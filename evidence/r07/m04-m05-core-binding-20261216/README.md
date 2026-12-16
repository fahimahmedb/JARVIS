# R07 M04 controller → M05 core composition witness

This is a local synthetic DEV witness. The test harness itself uses only the Python and Node standard libraries. It does not install dependencies or access a network.

## Exact source inputs

Before running, copy these exact pinned source files into this directory:

1. M04 candidate: `jarvis/m04_controller.py` from commit `5ae667f920f9b87b2d24045b61520e4eb854ec7d` on branch `m04/controller-m03-project-binding-20261216`, save as `m04_controller.py`.
2. M05 core: `evidence/lot-09/m05-native-terminal-boundary-20261213/consultation-native-test-reconciliation-dev/m05-consultation-core.ts` from commit `a3ad687f4aa13044a0423ad173d0680d9429dc24`, save as `m05-consultation-core.ts`.
3. Keep `fixture.json` from this evidence directory; it is exact blob `979100eaf07db4b9183ea510e83e01c0e26cbf1e`.

The local source snapshots used for the recorded run were checked with `git hash-object` against those exact blob IDs.

## Run

```sh
python3 -S -B witness.py
node --experimental-strip-types --test m05-compose.test.mjs
```

The Python witness loads the exact M04 controller source and supplies explicit in-memory stubs for `GhReadOnlyGet`, `GitHubDocumentReader`, `document_result`, `Refusal`, and `DocumentGrant`. The M03 status scope is synthetic. The Node tests import the exact M05 core source.

## Scope and limitation

The witness proves only the candidate controller's project-binding guard and the M05 core status-envelope schema gate. It does not execute actual M03 `read_status`, trusted request provenance, the real M04 transport/reader/document producer, Hermes, the M05 HTTP route, M06, React/DOM, WebKit/Safari/iPhone, a real project, Oracle or Quant. The deliberately unguarded p2/p1 counterexample shows M05 is not itself the project-authority gate. No STOP, permission, admission, activation, merge or production status changes.
