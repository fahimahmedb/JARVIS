# M04 relay 15:10 — adjacent-cut exact candidate maintained regression

**PASS_SCOPE_M04_PROJECTION_MAINTAINED_REGRESSION_83_OF_83 / NO_CHANGE_REQUIRED_TO_TESTED_CANDIDATE / NO_PROMOTION.**

- Candidate: `m04/adjacent-cut-guard-dev-relay1457-20261216` @ `0368c7cc2661c09f43cd033e37a2e78dff332b5b`; product `jarvis/hermes_document.py` blob `0fb21b03a364f84774ef4c25f3697fefb11547b9`.
- Canon main observed before and after preparation: `ac0f098d81e931ec647296857dd318aac7a87965`; preceding M04 receipt `79b538b8dfec859f10a106a1b3291afafbbb5be3` / blob `9a19c856df7521706319b25d502c25c157bbf680`. That receipt closes historical artifact availability only; current M03 candidate selection and maintained regression remain independent gates.
- Existing RED evidence: `aed3384ee896d4951ffcb3ec18daa6b79d62a3e1` / `red.log` blob `8d6be3cbd69220480077b6e2a41cf897673b7dc9`: four contradictory adjacent-cut cases accepted on historical candidate. Not replayed. Candidate and evidence branches re-read immediately before the new experiment, unchanged; no equivalent GREEN terminal observed. Physical cessation of predecessor UNKNOWN. No shared scratch or modification of predecessor branches.
- Actual execution: Desktop Commander MacBook Air, CPython 3.13.7 Darwin x86_64 PID 21435, `python3 -I -S -B -c <inline runner with exact fetched UTF-8 payload>`. Eighteen file contents fetched by candidate SHA using GitHub API, verified against Git object SHA-1 (blob header + UTF-8 bytes) before and after writing, in unique TemporaryDirectory prefix `jarvis-m04-relay1510-`. Only scratch on sys.path, audit guard rejecting socket events and process creation; no credentials or real project. unittest loader explicitly names the thirteen maintained test modules listed below, no imported TestCase discovery duplication. 83 discovered, 83 unique test names in archived terminal, 83 executed, 0 failures/errors/skips, 1.183 seconds, process exit 0, scratch removed True. The wrapper reports 1.59 seconds process runtime.
- Exact recovered terminal from process output read: [terminal.log](terminal.log), blob `4b2d890625b9f6b2566a80fc4ca73236a01cf0b3`, commit `40395e6b737077e34f152c83c0359011fd2f4fe7`. Inline runner itself was not persisted or independently hashed; no claim of executable runner-byte custody. Reproducible recipe: materialize the pinned files in isolated scratch, verify the Git object hash of each, insert scratch into sys.path under CPython -I -S -B, set cwd to scratch, reject socket and process-launch audit events, load named test modules via unittest.defaultTestLoader.loadTestsFromNames, run TextTestRunner(verbosity=2,stream=sys.stdout), check counts, clean scratch, return result exit code.
- Challenge: adjacent-cut tests cover a necessary common sequence of canonical UTF-8 page lengths, both too-long and too-short neighboring cuts at k=1,2,4, query orders and FIND, empty and maximum source size nominal. Related maintained tests cover visible bytes, cross-query coordinates, literal inclusion, line boundaries and page geometry. This is projection geometry, **not authentication of unseen bytes**, full package regression, model, live native registry, M03 cycle, origin/version, actual GH transport, Oracle or real-project admission. No independent review claimed. No product change, no merge/rebase, main/ETAT, Oracle/Quant, STOP, rights, credentials, cost, deployment or activation modified.
- Decision: keep scoped candidate regression, no additional projection geometry test unless a material contradiction or changed source. Next: distinct review / selection of exact projection candidate, reconcile with selected M03 producer and current binder/reader, one permitted isolated joint experiment only when applicable gates exist. C2 STOP/NON_EXECUTED, T03 NON_EXECUTED, T04 BLOCK_REAL_M04_ADMISSION, N4/N5 BLOCK unchanged.

## Exact tested blobs
```
0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51 jarvis/__init__.py
c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601 jarvis/core.py
74fe8113f3512d58450d3342d33ed8cdaebd8d56 jarvis/memory.py
7bb5dae15b35432b3efdf552f57cdeb5cb0722b4 jarvis/model.py
0fb21b03a364f84774ef4c25f3697fefb11547b9 jarvis/hermes_document.py
5f75890f243350b0fbe62ebae56e42cb391ac89a tests/test_m04_adjacent_cut_consistency.py
1e1ce67272f5f4c80d08621a7796142bcee2204e tests/test_m04_common_page_cuts.py
2a3bef8ce6c2da93049decfc06003bc7dded8276 tests/test_m04_find_intervals.py
d0ba2948bd1877676ec1603458a1e8e29b8aff84 tests/test_m04_cross_query.py
264ee8f0e79398ed0f7fce9f55dd3eb11ed1c6c2 tests/test_m04_disjoint_coordinates.py
c832a6d415426dfdd9b1b8a2df14a30d8a4afbc8 tests/test_m04_known_line_end.py
1001f84d9642bc53e16e964bd2cd9fdccf7eb1d7 tests/test_m04_visible_witness.py
e283c96932224bc748d244c4c5974441a48b8bce tests/test_m04_partial_visible_witness.py
d6301d65d0310e54c67234e71681c38c097324c6 tests/test_m04_projection_intervals.py
55da32e2f48924e899f906e80ad12bb11159938a tests/test_m04_search_anchor.py
f9b020c6c0914debc9632f30a8ba8668ac88c7b6 tests/test_m04_literal_inclusion.py
3b9bf62bd8b67342c2de6b24ba72cfbe31dc6d13 tests/test_m04_find_semantics.py
1fbe1cf16a6ca64d41015095a631f39a77945e5f tests/test_m04_canonical_projection.py
```
