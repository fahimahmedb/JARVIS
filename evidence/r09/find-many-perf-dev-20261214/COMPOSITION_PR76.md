# R09 — second lot: PR76 producer/checker composition (DEV only)
Candidate 58cb561f3012ca95864ebfcc177e342ec4495ad2; exact PR76 513264e87ec815c5aadf8390c52c40a3ebd9eda2, bridge blob cdc7fdfeb30fac474fa5cb1971f45cb20e5c4d68, rehashed from connector. Checker excerpt length 6934, plain SHA1 70925c8a7a78c3673b680279438dd2eabd351082. No mutation to PR76 or production.
 
Actual local Python 3.13.5 Linux x86_64 PID1068 exit 0. Both original and R09 producer excerpts (pins from first receipt) composed with same exact PR76 _checked_projection, fixture reader. 11 profile serialized results byte-identical; 5 additional targeted overlap fixtures (ASCII, multibyte, boundary, separate lines, omitted lines) identical. Contradictory cross-query excerpt with locally valid shape refused in both arms. Not a complete PR76 test suite, not a native transport, not independent review.
 
72 additional counterbalanced pairs, each including verified document_result + checker + serialization:
 
| Profile | Baseline median ms | Candidate median ms |
|---|---:|---:|
|ascii_dense4|23.5230|18.8403|
|utf8_mixed4|30.7265|24.1649|
|sparse4|18.2051|14.2689|
|long_line4|7.3330|5.9757|
|long_utf84|8.2727|7.7852|
|utf8_single|10.8081|11.8864|
 
Single UTF8 regression ~9.98%, near 10% threshold. Do not treat boundary pass as robust non-regression; consumer should consider preserving original single-query path if workload demands. No new code change to already qualified candidate. No claim of whole mission gain or statistical significance.
 
Archive composition.json.gz.b64 blob 0fc9ac7df907f703c29d15deb244f9ddc6f1ad88, gzip SHA256 0855793838bd10d72c677dcb03415939cf89822a78c6b639712e81b3b3f273f8. Extract JSON mapping files as in first receipt, in the same scratch after extracting runner and pinned source excerpts. Extract exact checker from git show 513264e87ec815c5aadf8390c52c40a3ebd9eda2:jarvis/hermes_document.py from def _checked_projection to (excluding) two newlines then @contextmanager followed by def bind_document_tool. Save checker-pr76.py; script asserts pins. Run python -I -B compose.py. Archive includes primary log and all 72 raw pairs. Review and native admission remain separate. R09 has no merge authority over consumer branches. 
