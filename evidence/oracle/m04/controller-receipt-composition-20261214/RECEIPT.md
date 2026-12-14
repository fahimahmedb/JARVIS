# M04 DEV — native controller to independent M06 receipt composition
Date: 2026-12-14. Author: M04. Independent review pending. Evidence only.
Tested JARVIS main: eea6718ea536c1b117e70180bd7accf7b0a9411d; Hermes: 750c82d8c6ea29fe0d431cd71d4baef86692eb64.
Scope: synthetic local Git project only; no model, real project, credential, network fixture access, activation or authority. Mac Python 3.13.7 UID 501; private scratch; Python audit restrictions, not an OS sandbox.
Reuse: native registry, M04 controller/GhReadOnlyGet/GitHubDocumentReader and M06 exact independent receipt verifier. 25 source blobs (16 JARVIS + 9 Hermes) verified before import and after successful run.
First run wrapper PID 55210 exit 1, 5.722s: existing QUOTE_SIZE guard rejected one-word fixture. Corrected fixture only, preserved original runner and log. No production change.
Second run wrapper PID 55292 / child PID 55307 exit 0, 5.779s; terminal 2026-12-14T21:11:40.454427Z. One composition witness, eight observed outcomes:
- exact native controller -> full receipt (four pages, 52413 source bytes, compact wire 1147 bytes);
- plausible false SHA rejected by independent verifier (shape checker alone is not authenticity);
- quote not selected by query rejected;
- incomplete full pages rejected;
- real synthetic Git HEAD drift rejected;
- escaped reader after revocation rejected;
- zero extra children after revocation;
- registry cleanup and own fixture removal.
23 local synthetic gh children (10/5/5/3). claim_status UNKNOWN, authority_granted false. No actual GitHub access by fixture. T04 admission and T03 real mission remain unproven/unexecuted.
Archive: evidence.json.gz.b64, Git blob 07d8881c13aaef6acbc236d2fddd0700bc76bf5d, decoded gzip SHA256 62e4c6a95933af354c102bfaf015a635f63c53e36e64dd5d16c996674b398e7f (12502 bytes). Base64 text including newline 16673 bytes. Decode base64 then gzip then JSON; values are base64 exact member bytes. Round-trip equality verified locally.
Members (Git blob SHA):
- runner.py e350c479b12bad44709166034e9e9066bdd02d0c
- runner-red.py 99cd18b15e1564728ecc5aca87009933d86bdd7b
- repair_runner.py 0634af1091a2fdf90118ca92d8e2aa0fc06de78a
- manifest.json 33f80a91debecf84e9ddde9955aeced8ad51a430
- summary.json f8d5c124880d396506e6b93898ad54b0e6caecf3
- terminal.log 6a1e1e705363d609cf293712c0bb302f990dd899
- terminal-red.log c4a9dd3319e0bdc5a42f7670b59fe6f8f2943a55
Decision: PASS_SCOPE_M04_M06_CONTROLLER_RECEIPT_DEV_ONLY. Independent review before integration of this evidence. Do not replay without material change. Next real gate: effective independently protected controller receipt and least-authority runtime admission, including STOP. No ETAT modification.
