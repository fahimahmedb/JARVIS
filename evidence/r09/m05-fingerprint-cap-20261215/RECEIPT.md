# R09 — M05 fingerprint cap — 2026-12-15

Decision: PASS_SCOPE_LOCAL_FINGERPRINT_PARITY / PARK_BOTH_VARIANTS / NO_CHANGE_REQUIRED.
Claim: #21 comment 7720593994. Base main d8e3a3b80f979d3db49741bd7862a57bf6addaab. Source M05 core blob b98e569f635597d8f5cf5a63660de4f85ee58592. Exact fingerprintDocument fragment 1249 ASCII bytes, FNV32 93765807, Git blob e56e9884a3b6ac8cfab270692c24676382318f51, SHA256 92197fb8fc9476e115234f347b3474361ed02ba8a65b7f6ba061ffacf3a9c294. No consumer file changed. Other R09 claim 7720531641 on M06 c229 left untouched; no assumption of physical cessation.

## Tests executed
Node 22.16.0 Linux local isolated scratch, TypeScript strip-types, WebCrypto SHA256 versus independent digest. Both variants tested against exact original function, with only module wrapper/export added. 19 profiles each (12 valid, 7 rejected), 38 parity assertions per run, six exception/abort checks per run, 228 paired AB/BA timings per run (456 pairs total, 912 timed calls). V1 additionally 19 fallback checks; V2 63 independent width/offset/surrogate checks. PID486 and PID522 exit 0. Exploratory material ordinary latency regression threshold fixed before experiment: >20% AND >0.5ms, not product qualification.

V1 bounded encodeInto for serialized length >349525, fallback original when unavailable. No valid profile exceeded exploratory latency threshold. Worst rejected Unicode output backing allocation 3145706 ->1048576 bytes; two-byte rejected 2097141 ->1048576. Counterexample valid ASCII 349526 ->1048576 bytes (+699050), ASCII 600KiB 614400 ->1048576. Reject adoption because it increases valid backing-buffer allocation.

V2 exact UTF-8 width precheck on large UTF16 strings. Valid output allocation unchanged; six rejected cases avoid output buffer entirely. Four valid profiles exceed threshold: ASCII349526 1.77500 ->3.00625ms; ASCII600KiB 3.34475 ->4.81203ms; ASCII cap 5.09130 ->7.46066ms; three-byte cap 3.71776 ->4.58829ms. Reject adoption due to ordinary latency. Preserve baseline. No peak RSS, Safari, native runtime, end-to-end benefit or actual large-document workload established. No independent review claimed. Reopen only on material workload evidence; no new gate. No Oracle/Mac/Quant/model/shared workload used, no activation, no main or ETAT mutation.

## Reproduction archive
Concatenate archive.00.b64, archive.01.b64, archive.02a.b64, archive.02b.b64, archive.03a.b64, archive.03b.b64 in order. Strip trailing LF, strict base64 decode: 15837 gzip bytes SHA256 85576168b3c234262214159c31004c3c4509667bf81505b2eedaa48327dc0703. Decompress JSON UTF8 (92132 bytes); write only the 12 named string members to a fresh scratch. Check Git blob SHA1 (git hash-object). Run node --experimental-strip-types probe.mjs and node --experimental-strip-types probe-v2.mjs in a copy so historical raw files remain intact. Timings are local and variable.

| Member | Git blob |
|---|---|
| baseline.fragment | e56e9884a3b6ac8cfab270692c24676382318f51 |
| candidate.fragment | 7ee9e64925c22bba7aeb2093ec41c937340cee84 |
| candidate-v2.fragment | dd79f70657f8be3885c4187eb1861e1615011c81 |
| baseline.mts | e22e011ecea18fa91804d1c3739464c481a6eb0f |
| candidate.mts | 360d1117e93f444552361c702c9a08912ea04524 |
| candidate-v2.mts | 81800c2ead3ecb2d1485013c0f727a4562c00ecd |
| probe.mjs | 099219d7483c0dbcd1ea3f5d8ddf6a5e3b3d86c0 |
| probe-v2.mjs | ebf795994823422c07b27c2b1334c6d472cad26c |
| raw.json | e5f301e0248b50c274446f5f507990feca7a1571 |
| raw-v2.json | 2f5154c68a8343678804e3acc63e8812c69444da |
| run.log | 5133fe2c5afa772d7f01e0d45cc1fb7247f3ca04 |
| run-v2.log | a75f8b37455f3332aff235b31a8b9d6f9f1b0bb8 |
