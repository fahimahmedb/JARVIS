# R09 — composed ASCII search qualification (claim #7721950118)

Base main d8e3a3b80f979d3db49741bd7862a57bf6addaab. Candidate C f19c4680c0b1776e2fe9e029005c4e0580ed76e1; baseline document_matches dbf8c73f5715810e8278e29eee8eb1a5997334db. Independent from owner lifetime, request budget and JSON wire lots. No actual gh, network, project, Oracle or production mutation. Synthetic fresh strict JSON transport, cache off. Original reader, coverage and owner logic in both arms. Only search differs.

## Executed
Initial PID 896 exit 1: independent oracle calculated end byte from line start instead of excerpt start for a long line. Both arms agreed. Diagnostic PIDs 936/954; corrected only harness (right=left+len(line[s:e].encode())). Successful PID 983 Python 3.13.5 x86_64 exit 0. Seven source pins verified pre/post; 6 nominal + 14 adverse pairs, 7 profile oracle checks, 42 timing pairs alternating AB/BA, 14 allocation pairs; raw retained incrementally. Timing and allocation measured separately. No live transport timings or RSS measurements.

| Profile | Baseline median ms | Candidate median ms | Baseline peak bytes | Candidate peak bytes | callbacks |
|---|---:|---:|---:|---:|---:|
| ascii_cap_rare | 20.5845595 | 10.964685 | 4273231.5 | 4273156.5 | 7 |
| ascii_two_rare | 39.3144665 | 22.5615925 | 5343617.5 | 5343367 | 12 |
| ascii_lf_miss | 57.2788525 | 2.8383845 | 2860256.5 | 1098050 | 7 |
| ascii_dense | 16.954532 | 16.437766 | 4272626 | 4272657.5 | 7 |
| unicode_dense | 49.2797875 | 50.862354 | 12082688.5 | 12082686 | 7 |
| ascii_long | 11.291833 | 10.259091 | 4272907.5 | 4272743.5 | 7 |
| small_seven | 5.7395985 | 3.4851095 | 220035.5 | 220182.5 | 37 |

Predeclared filter PASS: four target profiles >=10% and >=0.5 ms gain; no >20% and >0.5ms time regression; no >10% allocation regression. Rare gains 46.7%,42.6%; small seven 39.3%; LF miss 95.0% with 61.6% lower traced peak. Most isolated allocation gains disappear in composition. One raw ascii_long outlier retained (candidate 26.282994ms); medians are not tail guarantee. Unicode dense median +3.2%. No universal performance claim.

## Evidence and reproduction
composition.b64 Git blob 16ea0791cf9dc7aae99e80f27188c7f3b9a7588b, 8193 bytes incl LF, SHA256 of encoded file 5c62653da0fd57e5f6de8b454a3c989ad0570c2d44e8503a6bbbec161c889033; decoded gzip SHA256 ad9d31fa55cc389927e2cfd326cf252764d7061ba97851cb11d2fefa431152db. Archive is base64(gzip(JSON mapping filename -> UTF-8 content)); six members:
- compose.py 2000bb61710fc50587163f445279ea9bb815d0ae
- compose_initial.py 85426b484cd77837669150734fff4837bb75c8db
- composition_failure.log c85ed47b421e17f167b7462ff5e6994950ad4fb6
- composition_diagnostic.log 56ca41dc859e031c5d61eecfca4c14c3464b2bf2
- composition.log d54c331e4e634f547d70f1e4ae781bd375bbbc13
- composition_raw.json a5f6a1ec117af2b1084118a15e7b90f76a346bee

Seven fragments pinned inside script: constructor.part 2037eb76287a2facbff33431ff1c6a1df26fa2cb; coverage.part e00415aff92c382fc10fbda09860c8c8a8cf1d52; query.part dbf8c73f5715810e8278e29eee8eb1a5997334db; C.part f19c4680c0b1776e2fe9e029005c4e0580ed76e1; owner.part ddc7c0cbd869f146af8d15a45d1d445f374119c2; strict.part 0c09c3f90f9008a5aa72aafa65107ed5697bdd59; reader.part cef8f0bbe71de552809160f9b8c041fdb4e6868c. Extract exact contiguous definitions from base memory.py 74fe8113f3512d58450d3342d33ed8d56, owner source d799b845013d5b5e3c98d4a777f6da9523e5ee24, reader source 13b895e77c469aac565068a063cf4ee0d8c9cd27 and strict source 7bb5dae15b35432b3efdf552f57cdeb5cb0722b4. C is archived in prior lot. Verify pins before execution. Run compose.py only in isolated scratch.

Transfer: initial remote archive blob 73c3a062bcf711d984f7e00c66fec624295c2d0f was wrong; corrected on same support branch, exact remote blob verified. No product file touched. First lot incomplete raw evidence remains explicitly incomplete; this lot does not retroactively close it.

Decision: PASS composed synthetic qualification, not integration/admission. Hand off C + receipts to M04/M06 for reviewer distinct from R09. No merge or activation. Actual workload, production tail/RSS and real transport performance UNKNOWN. Avoid duplicate owner lifetime/budget/wire lots.
