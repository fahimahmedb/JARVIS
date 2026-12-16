# M01 — repair-run parent trust guard (DEV-only)

Date: 2026-12-16  
Status: PASS_SCOPE_M01_PARENT_TRUST_GUARD / PARK_ORACLE_REPAIR_EXECUTION / UNKNOWN_ORACLE_PARENT_METADATA

## Subject and lineage

- Repository: fahimahmedb/JARVIS
- Existing M01 repair candidate PR #105 remains OPEN/DRAFT; its branch is m01/oracle-repair-log-isolation-20261216, HEAD 314c0503f2227571432f6c7f342ab8c9efc0fd82 at the start of this lot. PR #105 was not modified.
- This isolated candidate branch: m01/oracle-repair-parent-trust-20261216, created from that exact PR #105 HEAD.
- Existing candidate source blob: deploy/oracle_m01_repair.sh 298ec2175a0d3b7aa926d9f57f80079af1cca40c.
- Existing candidate test blob: tests/test_m01_repair_log_paths.sh 1227924e48df5b07302cb355a877b7bda5c1deba.
- New source commit: 5a6025613f82990dd8bc8eff583907440a2a8ca6; source blob cfdbb0ccec6bb735aeefd1609da2814c05a949ed.
- Final test update commit: 723d9cc6cc4919f87f47c7d27ea1a1a48acafc52; intermediate test edits are preserved in branch history. Final test blob: c59add1b6bc4a37320b1566fc678880be9116269.
- The new source and test remain isolated from main, PR #105, runtime and deployment.

## Finding and minimal correction

The prior helper rejected a symlink/non-directory var and created a private unique run directory, but did not establish trust in the parent directory. A writable parent without sticky protection allows a foreign UID to rename the var entry. A second challenge also showed that a foreign-owned parent in mode 0755 is not safe merely because it is currently non-writable: its owner can change its mode after the check.

The candidate helper now:
1. Restricts the helper argument to the exact child name var.
2. Requires the parent (.) to be owned by root or the current effective UID.
3. If group/other write bits are present on the parent, requires the sticky bit.
4. Requires an existing var to be a real directory owned by the current effective UID, with no group/other write bits.
5. Creates a missing var with mode 0700 and a unique mktemp -d run directory.

The group mode bits reflect the POSIX access-ACL mask. The tests also exercise a named-user access ACL and a foreign-user default ACL inherited into mode-0700 directories.

## Test actually executed

- Published test file: tests/test_m01_repair_log_paths.sh, blob c59add1b6bc4a37320b1566fc678880be9116269, SHA-256 3738469dbc67c44492c1ca80fa61b290e1efadd9a22f5830e08fdbe5ea640636.
- Local helper-only source fixture SHA-256: 1f0ae949965fae1709a9a2d916c2b714ca41317d1c7819e3f0e15d934a6e885d.
- Terminal log SHA-256: 7be34356162ab64e2ed8f7b4b69386b53324f188b35a8b9ea3831f3ef613dd7c.
- Environment reported by the test container: Linux x86_64, Bash 5.2.37, Python 3.13.5, initial identity UID 0. The optional cross-UID cases used setpriv with synthetic UIDs 1000 and 1001.
- Command: bash /tmp/test_m01_repair_log_paths.sh /tmp/oracle_m01_repair.sh.
- Result: exit 0; 15/15 named cases PASS. The executed local test file's Git blob was recalculated and matched the published test blob exactly. A negative control against the previous mode-only helper accepted the same synthetic foreign-owned parent (UID 1001, mode 0755) with an existing caller-owned var (UID 1000, mode 0700), returning a new run directory; no rename was attempted.
- The source argument was a helper-only fixture containing the exact candidate helper. Therefore the syntax check covered that fixture/helper, not the complete repair script.

Cases covered: safe private/unique run directories; directory symlink, dangling symlink, non-directory and pre-existing log symlink refusals; parent modes 0770/0777 refused; root-owned sticky parent accepted; foreign-owned sticky parent refused; foreign-owned 0755 parent with a pre-existing caller-owned var refused; foreign UID unable to rename a var entry under root-owned sticky parent; foreign-owned var refused; default ACL unable to grant access to mode-0700 var/run directories; group-writable var refused; named-user access ACL with effective write refused.

## Limits and effects

- This qualifies only the helper on local synthetic fixtures. It does not qualify the complete repair script or an Oracle host.
- The actual Oracle working-directory parent owner/mode/ACL is UNKNOWN; no host inspection was attempted.
- Same-UID concurrent replacement/TOCTOU is UNKNOWN; no guarantee against a compromised process running as the same UID is claimed.
- The full repair script was not executed. It contains conditional systemctl operations; no systemctl, service, timer, model, Oracle, Quant, remote host, process, permission, token, secret, quota, STOP, deployment or activation was touched.
- No rebase, merge, promotion or PR update occurred. ETAT was updated separately on main by commit 488a80de47675f3c0417a439c7649a3936df4e3b to record this challenge.

Decision: retain this candidate in isolated DEV. PARK_ORACLE_REPAIR_EXECUTION until the real parent metadata and applicable OWNER admission are established. Preserve all STOPs and the Quant state.