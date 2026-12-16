# M01 - tracked sensitive-filename inventory

Date: 2026-12-16
Status: PASS_SCOPE_CURRENT_MAIN_TRACKED_FILENAME_INVENTORY / NO_CHANGE_REQUIRED_TRACKED_PATHS / PARK_SECRET_CONTENT_SCAN_AND_PR100_REFRESH

## Exact snapshot

- Main HEAD: 295c7fdeb27115f677236290044d326201dc8fb4; re-compared to main immediately before this receipt: identical.
- Recursive Git tree: 337f253af70c05511052d63cc0c548927a3d96ae; 1,040 entries, 857 blobs, truncated=false.
- Current main .gitignore blob: cd9422524dec32404545dd822deb7e9ed8ea749c; content remains only __pycache__/, *.pyc, and var/.
- PR #100 remains OPEN/DRAFT on m01/local-secret-ignore-guard-20261215, HEAD d9b5b550227e3ba997a874242c3986ebff73d04b, base 179f04165cb0705ca08f01c9baf8d81244404877. Compared with current main 295c7fdeb27115f677236290044d326201dc8fb4: 5 ahead / 135 behind; diff contains .gitignore, ETAT.md, and its three evidence files.
- PR #100 candidate .gitignore blob: 9e8b578e2ddc2010f88291d3af95c121e4132306. Candidate remains unintegrated.

## Method and result

Read-only recursive Git tree path inventory at the exact main tree above. Only path strings and tree entry types were examined; no file content was opened.

Patterns checked:
- .env and .env.* paths;
- id_rsa, id_ed25519, authorized_keys, identity, private_key, and ssh_host_*_key names;
- credentials / credential / secret / secrets filenames;
- .pem, .key, .p12, .pfx, .ppk, .p8, .jks, .keystore, .crt, .cer, .der, .asc, and .gpg extensions;
- .dockerignore, Dockerfile, and Containerfile paths.

Observed results:
- zero tracked path matches for every sensitive-name category above;
- no tracked .dockerignore;
- no tracked Dockerfile or Containerfile;
- tree response was complete (truncated=false).

This updates the older filename inventory pinned to main 6401e2fc21c891c00f7c2be44063d488699550e6. The current snapshot is 857 blobs and does not inherit the older count.

## Reused prior evidence

PR #100's synthetic .gitignore test remains the existing 11/11 result; it was not rerun. Its receipt pins the candidate .gitignore blob and records:
- 11 untracked synthetic sensitive-looking paths ignored;
- root and nested .env.example preserved;
- an already-tracked .pem counterexample remains tracked.

The current tree scan is a separate, read-only snapshot. It does not repeat the prior synthetic test and does not imply the candidate has been integrated.

## Limits and decision

- This is a current tracked-path-name inventory only. It does not inspect file contents, Git history, local untracked files, ignored files, submodule contents, or external build contexts.
- No credential, secret, token, key, or private value was read, copied, changed, or exposed.
- No file, .gitignore, branch, PR, permission, workflow, service, runtime, Oracle, Quant, quota, or STOP state was modified by the inventory.
- The current main .gitignore still does not ignore the candidate patterns. PR #100 remains OPEN/DRAFT and 135 commits behind current main; no rebase, refresh, merge, or promotion was performed.
- Local working-tree state and any secret material inside tracked file contents remain UNKNOWN.

Decision: PASS_SCOPE_CURRENT_MAIN_TRACKED_FILENAME_INVENTORY / NO_CHANGE_REQUIRED_TRACKED_PATHS / PARK_SECRET_CONTENT_SCAN_AND_PR100_REFRESH. No current tracked filename requires quarantine from this scan; do not infer content safety or local-worktree safety.
