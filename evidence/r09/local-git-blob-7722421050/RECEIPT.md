# R09 — LOCAL_MAIN_ONLY — claim #7722421050

Decision: CANDIDATE_DEV_ONLY / PARK_ADOPTION. No product mutation, no merge, no activation. M04 remains consumer/decision owner.

Base main d8e3a3b80f979d3db49741bd7862a57bf6addaab; memory.py blob 74fe8113f3512d58450d3342d33ed8cdaebd8d56. Candidate uses ls-tree -l -z, parses fourth field for size, refuses nondecimal as GIT_READ_FAILED, retains content reading and hash verification. Candidate excerpt SHA256 29d33113b9007ab8c2c9fd37a7e859f69cd35f0d121ddfca084b4d2fa3f80550.

Executed in isolated synthetic Git repositories, Linux/Python 3.13.5/Git 2.47.3, PID 380 probe and PID 522 composition. 18/18 probe parity, 6/6 composed refusal parity; 32 AB/BA paired timings. 8 documents, same projections, coverage, query, page and JSON serialization. 42 -> 34 Git calls; 18 HEAD and 8 content reads unchanged.
- Primary 261120 B: 20/20 wins, median A/B 57.674/47.621 ms; paired median gain 10.051 ms, 17.291%, passes >=10ms AND >=10%. Output 83507 B SHA256 5532fccca95da7e0fbcfa18fdbd15b645a42e634c3fe8d05931081fbef7e0932.
- Stress 4194240 B: 10/12 wins, median A/B 127.906/117.375 ms; paired median gain 7.974 ms, 6.559%, fails both thresholds. Output 84028 B SHA256 3b82fdd611e1768098482a7208d1fd6ec58c530c583037840119fbc8f4e0d124.

Evidence archive repro-min.json.gz.b64: 8380 characters FNV32 d2bdfdf2, Git blob 4444782dd31fe84263fbf2b4ead84f1ea86e8dd6, decoded gzip 6284 B SHA256 54d1050b1b8551b08087c3e2f29d20ff0fa22f84b505e6c95ab1d085c2c31616. Archive commit 6556903f824fe6fa6cfe6551bd4393df561e5678. Contains scripts and raw logs, not entire source files.

Reproduction: only in fresh private scratch, decode Base64 and gzip then extract scripts from JSON files map. Fetch source at base SHA, UTF-8 preserving newlines, and extract exact slices [start,end), excluding end marker:
- original.part: jarvis/memory.py, class GitMemory: to four spaces + def read_document( ; 3171 B, SHA256 8fd9966e6a46ce6d0bf33fa264c2b4f06aadcbd33d1df12986220edf05a5030c.
- memory.part: jarvis/memory.py, HEX40= to two newlines + @dataclass(frozen=True) + newline + class SourceTask: ; 8677 B, SHA256 46ec26e6a8d5e34798988d89b5e478eaa3d4b95b8a19fb340e881f58a44945de.
- read.part: jarvis/memory.py, four spaces + def read_document( to four spaces + def snapshot( ; 763 B, SHA256 7bc5be1c85f86d6cf8298d1f895db6e87af3c1b325f58256e93d1c08e7940b01.
- owner.part: jarvis/owner_document.py, def _validate_request( to def _read_live_token( ; 2526 B, SHA256 492a5478ea0b40033b301e20b228124021aacd6993a77784e0151d165051b032.
- digest.part: jarvis/core.py, def digest( to next double newline; 75 B, SHA256 023173f23a5e41eb6c8caa692c6ee26575eb0f7ce03e91da099f35bbd3de939e.

Run python -I -B probe.py (require PARITY 18 / 18 RED 0, not just exit status); then python -I -B bench.py. Timing is environment-specific. Source slice FNV checks are noncryptographic; SHA256 identities recorded separately. Composition uses extracted functions, not full module imports or real CLI; no packed/cold cache/ARM/production proof. No general safety or performance claim. Historical capture composition and R07 routes remain distinct claims. No Oracle/Mac/model/Quant or real project access.
