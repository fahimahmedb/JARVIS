# R07 — M03 admission receipt → M04 controller → M06 independent verification (DEV)

Date: 2026-12-14. Author R07, consumers M03/M04/M06. Exact tested JARVIS main `865568f67a10a3562f85413b6ddfcb12fed7e417`; support base `29f7710d4752f3cd7a3d9fc5927bde3b921fa438` (only AGENTS one-line OWNER change in between). Reuse PR73/74 and M06 cache-latch witness #7716272275; do not replay them. New composition specifically changes the native M03 owner receipt row, not HEAD. M03 guard candidate and owner callback from archive `bb5e2f4fa11df769adc71e3ec74f13f03b47528b` on commit `a163053fb5b8bae6d18b29f1e6f7c194066c94d3` (see M03 #7710299408), no production admission.

## Actual execution
Mac Python 3.13.7 / SQLite 3.50.4; private scratch mode 0700, clean env, Git fixture with actual local Git, offline synthetic gh executable, actual SQLite native admissions SQL and M03 guard V2 / owner receipt binder, exact current M04 full controller/GitHubDocumentReader/GhReadOnlyGet/document projection, M06 full FIND_MANY independent verifier including existing native citation guard. Actual three local identity children per run; Linux boot/start fingerprint and birth callbacks are explicitly synthetic on Darwin; STOP/reconciled inputs are fixture booleans. Native registry not executed in this lot (PR73 already covers it). No model, Oracle, real project/runtime GitHub, real credential, OS isolation or authority. Python audit guard is not an OS sandbox.

RED PID 58608, process exit 1, 6.931s test, 7.596s wrapper: nominal and terminal/restore refusal worked, but harness incorrectly asserted identical physical SQLite bytes after two deliberate fixture writes. Preserved original script/log. Corrected harness only: compare logical SQL dump before/after; require physical bytes unchanged between and after explicit fixture mutations, exactly terminal→started writes. No source/criteria/product changes.

GREEN PID 58717, exit 0, 7.520s test / 8.191s wrapper, UTC 2026-12-14T22:47:17.089732Z. 1/1 method; 19 exact source pins before and after. Observations:
- nominal actual controller reads four pages, 23 local synthetic GET children; M06 exact quote bound, claim UNKNOWN, authority_granted false;
- changed real SQLite owner admission status to terminal; raw M03 guard false, M06 cached receipt re-verification refuses before output;
- restored started row; raw M03 fixture guard true, shared M04 controller latch remains false, M06 receipt re-verification and escaped reader both refuse, zero additional GET children;
- board DB unchanged byte-for-byte; owner DB logical SQL restored, exactly two intentional writes; no further changes, physical bytes changed as expected; 3 identity children reaped, own fixture removed.
One successful method (not additional credit for RED, subcases or prior evidence). PASS_SCOPE_R07_M03_M04_M06_OWNER_RECEIPT_LATCH_DEV_ONLY. NO_CHANGE_REQUIRED tested component interfaces in this scope. No merge/promotion; independent review and real admission remain distinct.

## Reproduction
`evidence.json.gz.b64` blob `8632aaf5f939f3394502e3468051977ceadd3db6`, decoded gzip SHA256 `f187f2fd43e00ac6ce58f84c3990c8d4b0b8f31392ce974c4958d19091eaa45f`, base64 text 11989 bytes. Decode base64 then gzip then JSON; values are base64 exact member bytes. Stage only listed files in a private `jarvis-r07-admission.*` root mode 0700. Use the manifest's work/ paths from tested main; exact three M03 source members from the archive referenced above; check every Git SHA1. Set private HOME/TMPDIR/XDG_CONFIG_HOME/HERMES_HOME, clean env/no GH_TOKEN/GITHUB_TOKEN/SSH_AUTH_SOCK, POSIX Git available; run `python3 -I -B -u test_r07.py` from work/. Preserve original RED independently, run final once only when material delta warrants. Archive includes:
- test_r07-initial.py: `4bb840ab1646056e5d3857b15af3b745dec8e4ef`
- test_r07.py: `e30238a07dc6e455c3da9828216b6805d07a0494`
- manifest.json: `9b77f444a778ecabd923cf2f8896f32accafcee8`
- terminal-initial.log: `7f7ecdc2af816e5541d5019b2f5d50cdee0a362c`
- terminal-final.log: `b6755081261b627a46f73ef042257755a5f3805c`

Next consumers: M03 bind independently protected native owner receipt / authority and STOP at actual point of use; M04 use the shared controller latch, M06 consume current verified receipt, not a cached success. Real T04 BLOCK, T03 NON_EXECUTED; no live admission, C2/R4/R8 unchanged. R07 may test distinct late publication boundary in isolated DEV, not rerun this result.
