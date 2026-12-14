# R07 — PASS_SCOPE_R07_PR76_NATIVE_PUBLICATION_CONTRAST_DEV_ONLY

## Input and new boundary
R07 relay after terminal #7716705144. No prior method rerun. Main at intake 5e723114073d46a4735ad7523f5f43154d8b7de7, at prepublication 9a2d96a4353186d96521db0a35dd71fbed760723 (four disjoint M03 strategic S10 evidence paths). Support parent a0415446df0e8bb57d7a5807a5a08692744f834f. Reuse first/third R07 harnesses, pinned actual Hermes native registry 750c82d8c6ea29fe0d431cd71d4baef86692eb64, M03 V2 guard and owner receipt, M04 controller 044a820bccb84ff87db9744c21e6953feddf1538, M06 independent verifier 52d2332263ca4b0aac3a0cb09a127d54f164f6f2. Only arm delta: bridge 09840d87ebce6ae7e8c70d9ace38b5295a768e92 -> PR76 candidate cdc7fdfeb30fac474fa5cb1971f45cb20e5c4d68 at 513264e87ec815c5aadf8390c52c40a3ebd9eda2, draft/nonmerged at fresh GET. Not PR75+76 combined.

## Actual execution
Mac Python 3.13.7 / SQLite 3.50.4; test PID60442 (wrapper60427), exit0, 7.060s; candidate PID60553 (wrapper60537), exit0, 7.213s. One distinct method in two contrast arms, not two independent methods. Each arm 28/28 source pins pre/post. Actual native registry -> real synthetic M03 SQLite guard -> real M04 controller/local synthetic Git/gh -> exact M06 verifier. Test-only interposition after actual controller result changes one overlapping query excerpt from "DECISION: not BLOCK_LATE" to "DECISION: now BLOCK_LATE" without changing its byte length, LF line, range or query; other query unchanged. This is intentionally injected output corruption, not an observed upstream production corruption.
- Both arms nominal: four pages, 23 local GET children, verified quote, claim UNKNOWN, authority false.
- Baseline publishes contradictory result; exact frozen M06 verifier rejects FIND_RESULT_MISMATCH. Exit0 diagnostic confirms defect, not product PASS.
- Candidate refuses before native publication with DOCUMENT_READ_REFUSED; independent M06 rejects intercepted test-only value. 27 GETs at this point in each arm. The guard stays current; this is projection refusal, not revocation.
- Clean third native request and exact receipt equal nominal in both arms (31 GETs each total, 62 synthetic GET executions, not a latency or network metric). Native registration removed, three identity children reaped per arm, own fixtures removed. Original fixture requires terminal/started owner writes after controller close; they are cleanup only, no new revocation claim.

## Reproduction
Archive evidence.json.gz.b64 Git blob d26176693ef009aafd6a0da835245daa6c794178, gzip SHA256 e7f31b4fa0251e9b665ce2947388216d193cb0f8b27df265b7aaa35b4b3d3fa9, 7720 bytes base64 text. Decode gzip JSON then base64 each member. Git member pins:
- test_r07_cross_query.py 56aaa04cf136981758cab9ea6fba0fc0a1b2843a
- terminal-baseline.log 6a58d60ca37fc2c2cc3389c07954ac6df9428af5
- terminal-candidate.log 0dcbf5033ea0d7cef73d5949dbf39a8811ad5454
- manifest-baseline.json 9b77f444a778ecabd923cf2f8896f32accafcee8
- manifest-candidate.json 34c4baa00df55693f4396abe7b6aa3862c7d0261

Stage prior exact R07 first/third harnesses and 28 pins under a fresh mode-0700 jarvis-r07-admission.* directory, private HOME/TMPDIR/XDG_CONFIG_HOME/HERMES_HOME, clean env without credentials. Copy baseline manifest to manifest.json and run python3 -I -B -u test_r07_cross_query.py from work; then replace only bridge by candidate exact blob and manifest by candidate manifest, run same command. Verify pre/post pins and logs. No production code change.

## Scope / consumers
M04 can consume this native-boundary proof for the tested overlap mutation. M06 latest #7717232760 identifies six distinct remaining disjoint-coordinate counterexamples on exact PR76 and proposes a repair; this lot does not cover or close them, and no global PR76 approval is asserted. M04 owns that repair, R07 does not change owner branch. M06 verifier stays frozen and current. Local synthetic Git/gh/SQLite, actual native registry leaves, synthetic Linux identity callbacks on Darwin, fixture STOP/reconciled; no actual worker admission, OS sandbox, model, Oracle, project, iPhone, activation, merge or ETAT. T04 BLOCK/T03 NON_EXECUTED. Independent review of R07 evidence remains distinct. Next: consume owner's exact corrected candidate if available and exercise a distinct admitted route; no replay of same overlap test without material delta.
