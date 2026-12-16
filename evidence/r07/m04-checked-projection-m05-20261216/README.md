# R07 — M04 projection guard → M05 consumer source-slice test

Evidence-only test bundle. It does not change JARVIS product code, PR94, main, ETAT, permissions, STOPs, services, or real projects.

## Exact source inputs

- M04 main 'jarvis/hermes_document.py' blob 'e77afaed5b0722eb708af82a577d1851cda19d8b'.
- M04 main 'jarvis/memory.py' blob '74fe8113f3512d58450d3342d33ed8cdaebd8d56'.
- M04 main 'jarvis/core.py' blob 'c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601'.
- M04 main 'jarvis/model.py' blob '7bb5dae15b35432b3efdf552f57cdeb5cb0722b4'.
- M05 PR94 parser 'm05-consultation-summary.ts' blob '3731b4306767f8c4592f65c8c0a6f54d77aedb56'.
- M05 PR94 core 'm05-consultation-core.ts' blob '3199bb1029367c2a2d446aaf3c827e304f358c06'.

The Python runner imports the exact M04 source modules. Its reader returns a PinnedDocument created by the exact 'pinned_document_from_bytes' function from synthetic bytes; no GitHub reader, network, real repository, Hermes registry or credentials are used.

## Executed chain

'pinned_document_from_bytes' → 'document_result' → '_checked_projection' → M05 'summarizeProjection' / 'canDiscloseProjection' → M05 'parseConsultation'.

The prior R07 branch 'support/r07-m04-m05-m06-ts-composition-20261216' already exercised M04 'document_result' → M05 parser/core → M06 transfer. Its exact 'compose_m04.py' blob 'f08edfb62077d342cf434aa0c86e5abdf7a97aa0' does not call '_checked_projection'; this bundle specifically adds that M04 projection-guard layer and fail-closed counterexamples.

## Run

Run './run_all.sh'.

Expected: Python source-slice producer PASS and Node 7/7 PASS.

## Limits

This does not exercise 'bind_document_tool' registration/cleanup against the real Hermes native registry, a live GitHub reader, a real project, a normal app boot, M06 transfer, React/Vitest, DOM, renderer, browser/WebKit/Safari/iPhone, auth, model execution, Oracle, Quant, endurance, activation or production. The source-slice PASS is not a native binder or end-to-end production qualification.
