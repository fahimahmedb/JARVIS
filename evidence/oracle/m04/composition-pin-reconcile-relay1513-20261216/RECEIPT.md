# M04 relay 15:13 — candidate composition pin reconciliation

**PASS_SCOPE_M04_PROJECTION_RECEIPT_AND_INTERFACE_PIN_RECONCILIATION / BLOCK_SELECTED_JOINT_SUBJECT / NO_PROMOTION.**

Main observed twice at ac0f098d81e931ec647296857dd318aac7a87965; ETAT blob b90ba54543e43a473ffb9950f8fc3514ed8bbd03. Repo metadata reports pull/push true; role does not acquire any new authority. Predecessor M04 head f252af04635c1e022a845c0225133aa4b9601906 re-read unchanged; physical cessation UNKNOWN. No shared scratch, predecessor mutation, integration or test replay.

Primary terminal at that exact M04 receipt commit, path evidence/oracle/m04/adjacent-cut-regression-relay1510-20261216/terminal.log, blob 4b2d890625b9f6b2566a80fc4ca73236a01cf0b3: counted 83 unique named unittest entries, 82 inline ok plus one multiline nominal test ending in standalone ok, 18 PIN lines, Ran 83, RESULT 83 failures 0 errors 0 skipped 0 pass True, scratch removed True, exit 0. Existing run consumed, not rerun. Runner bytes remain unarchived per source receipt.

Exact GitHub path observations (API blob identity, not independent byte rehash):

| Path | M04 previous consumer 3a2205e202151fa8be93067fd9064166921897ce | M04 adjacent-cut candidate 0368c7cc2661c09f43cd033e37a2e78dff332b5b | M03 receipt commit 63067ce441a57a47ebe37e4af0d8860530b1e661 |
|---|---|---|---|
| jarvis/core.py | c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601 | same | same |
| jarvis/memory.py | 74fe8113f3512d58450d3342d33ed8cdaebd8d56 | same | same |
| jarvis/hermes_document.py | c23e7d688a330862a7617a2e52765e6b1a83c19a | 0fb21b03a364f84774ef4c25f3697fefb11547b9 | e77afaed5b0722eb708af82a577d1851cda19d8b |
| jarvis/m04_controller.py | e889241d713dd20ecf318f9bae331b2a0afd3cd5 | same | 044a820bccb84ff87db9744c21e6953feddf1538 |
| jarvis/supervisor.py | d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea | same | same |

Compare previous consumer to adjacent-cut candidate: ahead 3, behind 0, only jarvis/hermes_document.py and tests/test_m04_adjacent_cut_consistency.py modified. Actual V8 string comparisons of the two fetched modules: _request equal, document_result equal, bind_document_tool equal, _checked_projection different. Controller identical by blob. No interface patch indicated by this limited static comparison; no native compatibility assertion.

M03 63067ce441a57a47ebe37e4af0d8860530b1e661 compare to observed main: ahead 21, behind 0, 19 changed paths all under evidence/m03. This is intentionally evidence-only, not a defect in M03. Tested scratch Core b9b480dbcf5847aefcf73803223a67473f65b57d and Supervisor 4be0ec9cee0976e6d5ea779a7c73b6a48155864f are NOT the ordinary product paths at that receipt commit. Both individually fetched successfully by blob (28511 and 12236 characters). Previous receipt 79b538b8dfec859f10a106a1b3291afafbbb5be3 already closed historical test artifact availability; this is the separate composition identity check after adjacent-cut regression. Earlier M03 67/67 receipt 1e7ff9c1e011017f279e152512991903266028d4 has other source pins and cannot close this gap. M03 new empty-cycle witness HEAD 476f96449c1ab69ff2c8d897c192eab27ba88ba4 and R07 zero-result witness HEAD 1d9bfb95586c86e526dff19a786c75d0fda5dc26 observed as frozen plans only; do not duplicate or claim their results.

Challenge: a checkout of the M03 evidence branch would use the different product Core/Supervisor blobs, despite the receipt naming the actual scratch subject. A checkout of the M04 candidate alone would also use those different blobs. A real joint test must pin every selected component by actual blob, including current M03 source and test set, M04 binder/controller/reader and shared dependencies. Do not select or reconstitute M03 on its owner's behalf, do not bypass gates or start joint experiment while selection/maintained regression/distinct review remain due. Preserve cap128 and mandatory coverage before optional searches; no new projection geometry test indicated.

No test executed in this reconciliation; terminal reread and static predicates only. No code change, main/ETAT, Oracle/Quant, credentials, project, permissions, service, cost, activation or promotion changed. C2 STOP/NON_EXECUTED; T03 NON_EXECUTED; T04 BLOCK_REAL_M04_ADMISSION; N4/N5 BLOCK; M04 source-reader and credential-handoff gates unchanged. Next precise action: consume selected M03 exact maintained regression and distinct M04 selection/review; then recheck exact joint pins and run one isolated synthetic joint witness only if admitted. No claim of predecessor quiescence.
