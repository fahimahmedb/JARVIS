# M03–M04 strict adapter composition — synthetic witness
2026-12-16. M03 candidate 7b3daa62c4cb0821f79973b0c91134db2cd165c0; M04 strict controller candidate 04d7a8be4997b21ea7089a701b9daa876bc66405; existing main ac0f098d81e931ec647296857dd318aac7a87965. No M04 code copied into the product tree or changed. No activation/admission.

## Executed
Private Mac scratch; Python 3.13.7; python3 -S -B witness.py. Existing SupervisorTests fixture, real local Git and SQLite, actual M03 cycle/Store, exact M04 strict adapter/guarded controller and document_result projection. Mocked GhReadOnlyGet constructor, GitHubDocumentReader factory (returns fixture GitMemory) and native binder context. No remote project, GitHub transport call, Hermes native registry, model, credentials or runtime access. One claim through same finish fence; no second claim.
- Nominal: two complete pages through actual guarded projection, one binder/transport-constructor entry, one claim/finish, PAGES_VERIFIED and DONE_VERIFIED, one receipt; escaped callback refused on context exit.
- Challenge: mismatched generation rejected by strict adapter before transport constructor or binder, zero receipts.
- Synthetic STOP during read: guard false, reader refuses, stale finish refused, zero receipts.
3/3 tests PASS, 2.508 seconds, exit 0. No previous test suite replay in this witness.

## Exact source pins (Git blob SHA, verified in scratch)
core.py 6ee851cedb498dce873345b23a62550961ce6610
supervisor.py a2d1f7049a74037612a70315e46b7fba0257bb63
memory.py 74fe8113f3512d58450d3342d33ed8cdaebd8d56
model.py 7bb5dae15b35432b3efdf552f57cdeb5cb0722b4
model_transport.py 5f983cca66650e0220566db8828c92eacc3e0a54
m04_controller.py 066ddd668232ce908fad63fd4a716c544bed9034
hermes_document.py e77afaed5b0722eb708af82a577d1851cda19d8b
github_document.py 13b895e77c469aac565068a063cf4ee0d8c9cd27
test_supervisor.py 32065d1261db066994b594afd66f85fdc8238181
composition-witness.py 7d4dbc73dbd63aa80213a43abc271483b818fbe1
composition.log f93c1af21a958fba953165031c1406c6ecf30d44 (SHA256 0f757fd0afd7357f2d5cd61813592f7c41f41d7206adb4aa6520e456ef2ea0d0)

## Disposition
PASS_DEV_SYNTHETIC_STRICT_ADAPTER_CONSUMPTION only. Fake transport/reader factory and binder mean no native/runtime or real project proof, no independent reader/authenticated transport claim, no actual authority; explicit objective_version and runtime thread/OS enforcement UNKNOWN. Existing STOP/PARK/BLOCK unchanged. PR99 unmerged. Native integration awaits distinct review and admitted runtime. No further synthetic duplicate tests needed for the observed contract.
