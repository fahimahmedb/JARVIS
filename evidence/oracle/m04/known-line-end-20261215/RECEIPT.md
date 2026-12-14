# PASS_SCOPE_M04_KNOWN_LINE_END_FULL_MODULE_DEV_ONLY

15 December 2026. Claim #7717523758. Reuse M05 necessary invariant #7717508127; exact receipt c55e51099411be8e2077b1d4f21e518c726cedc1 at e66741b0203182800a9b890899b49cee7907e9e0. M05 UI tests not repeated. Actual memory.py 74fe8113f3512d58450d3342d33ed8cdaebd8d56 uses end=min(len(line),start+240), excerpt_truncated=start>0 or end<len(line). Known line end if complete OR excerpt length<240 Unicode scalars, even hidden prefix; 240-length truncated excerpt remains ambiguous.

Exact PR76 parent 87fe5d4566bdf07ed4bd387ded52adfdb068c467, bridge 5958ec4135b19d68c68ba01503be9791ff34f1c8. Four new mutation families: hidden-prefix short tail extended/shortened, disjoint hit beyond known tail, next LF offset shifted. Two query orders each. PID61521 Mac scratch Python3.13.7 wrapper exit0; 13 pins rehashed, RED 5 methods 8 expected refusal-not-raised failures exit1. Minimal checker fix enforces scalar AND byte upper bounds in both pair directions, extends adjacent-LF upper bound to known short tails; existing full-line and overlap invariants retained. GREEN 65/65 including 5 new methods and 30 nominal combinations, 60 previous methods rerun not new. Exact producer, no facade for memory/checker. Retain ambiguity on truncated length240 and hidden bytes.

Composition: same three exact PR75 anchor insertions as #7717502256; replay on predecessor yields exact already-tested blob 3334582d0d2dba11cf3e2397c2c4c0e3677f2b2d, inverse on new candidate equals candidate; 7 additions/0 deletions. PR75 unchanged c718cb5c8d539d5b05ff2cc4045f3dc6e0611412, anchor test 55da32e2f48924e899f906e80ad12bb11159938a. Combined blob 6b7aacbc73c9ce8c50f724934834501f0500b0f4 GREEN 68/68 exit0, POST_PINS_OK, CLEANUP True. Composition patch saved; not applied to branch. Previous automatic Git conflict preserved in predecessor receipt; no claim of merge. Independent review of exact new head and eventual combined commit required.

- 810abf61d3c7de57180b5f3996b5b08207df1ff0 jarvis/hermes_document.py
- c832a6d415426dfdd9b1b8a2df14a30d8a4afbc8 tests/test_m04_known_line_end.py
- d8b668e76c369a28ba04cb29b4dc11647ab901d1 evidence/oracle/m04/known-line-end-20261215/terminal.log
- b9efb4bfad8bf69a54183aee1902dcebdbb241d9 evidence/oracle/m04/known-line-end-20261215/composition.patch

No new permissions, real project/runtime, Oracle, model, UI/native test, benchmark, activation, merge, cost or ETAT mutation. T04 BLOCK_REAL_M04_ADMISSION; T03 NON_EXECUTED; unseen source authenticity UNKNOWN. No third-party test recounted.
