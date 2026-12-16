# M04 — Mixed PAGE/FIND budget ordering, relay 14:32 CET

Decision: PASS_SCOPE_MIXED_BUDGET_ORDER_2_OF_2 / RETAIN_128_CAP / RESERVE_MANDATORY_PAGES_BEFORE_OPTIONAL_SEARCH / NO_ADMISSION.

## Primary evidence
- Base ac0f098d81e931ec647296857dd318aac7a87965. Witness frozen before execution at 283a649dcc13567455541008032c8a550628e6cd, blob 5b3caedd022240564e251b1a941192bbc64b3053.
- Terminal commit 5920a13ef33d52d3ef3fd39bb7d45099731d366c, blob 1f33341eef3cc0127508fec0a481a30bec27fb5e; connector output transcribed with its process ID and exit/cleanup status.
- Actual Mac CPython 3.13.7, PID 17274, exit 0, private temporary scratch removed. Nine Git blob hashes checked during materialization, eight input pins checked in witness. Candidate e91253b71eabee8e23fe5b2c1bee77791e8ee63e supplies package sources; previous fixture definitions (not test bodies) from 9cae4c11a81ebe182992d799b1380c1e0cdd8a89. Source map and exact pins in witness.py.
- Predeclared calculation and freeze: issue #21 comment 7772545590. New mixed ordering cases only; no replay of prior page-only boundary cases or former chat active FIND_MANY composition.

## Results
Synthetic seven paths, six one-page documents and 661023-byte adversarial UTF-8 ETAT shape (41 pages), total 47. Actual GitHubDocumentReader and document_result projection with fixture GET limit, no real GitHub API calls. Two orders, same ceiling:
| Order | Pages returned | Searches returned | Byte-exact documents | GET accepted | Attempt refused |
|---|---:|---:|---:|---:|---:|
| Mandatory pages first | 47 | 6 | 7 | 128 | 1 |
| Optional searches first | 46 | 7 | 6 | 128 | 1 |

Both assert 7 tree, 7 commit, 7 blob and 107 ref GETs. In page-first order the seventh search is not returned; in search-first order the final required page is not returned. Completed document bytes are independently compared with original synthetic inputs. Coverage labels checked on returned search results; no independent semantic/search accuracy qualification. Six optional searches plus 47 pages actually require 127 GET before attempted seventh search; the failed request consumes one more fixture GET. This is projection-level evidence, not live transport, native Hermes, M03 cycle integration, or qualified runtime. Audit hook is not OS confinement. No model or credential used.

## Decision and boundary
Preserve 128 ceiling and full mandatory page coverage. Budget optional searches only after reserving mandatory coverage; if mandatory scope cannot fit, report BLOCK; no silent truncation, no increased cap. No code change or ETAT mutation. Frozen T03 r2 and reference M06 untouched. C2 STOP/NON_EXECUTED; T03 NON_EXECUTED; T04 BLOCK_REAL_M04_ADMISSION; N4/N5 BLOCK; source-reader and credential-handoff gates unchanged.
Old M04 chat cessation UNKNOWN; independent scratch and new evidence branch only. Next useful action: reconcile exact M03 current single-lease cycle with current M04 cache/CAS projection if not already owned or covered; no promotion without distinct review and admission.
