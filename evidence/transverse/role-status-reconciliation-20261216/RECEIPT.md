# Receipt — transverse role status reconciliation

## Scope
Documentation-only correction of the existing Ingénieur transverse role file. No change to MANDAT, AGENTS authority, technical grants, role boundaries, STOPs, services, runtime, Oracle or Quant-Trade.

## Primary evidence
- Base: `main` at `d2f0235f8e636a1106008ac59e32316682d63e48`.
- The role extension PR #103 is `merged=true`, merged at 2026-12-16T01:05:32Z; merge commit `f000b1dd5bccb1ab5919dbc2ebab2b782e4d66bf`.
- PR head / implementation commit: `dd7e46ccfc726c063155238eb12d6d73e2a9b46c`.
- Main role-file blob before this correction: `16205405cbd553306c8f9d8cfd45be8f16ae63f6`.
- Role-file update commit: `220afb850107b01a9074f4f6108a50938bcfe3fd`; new blob: `c8ada4ba7327b0a5ec2499217519e3c13a461776`.

## Finding and minimal correction
The role file still described its documentation branch as “candidat à l'intégration”, contradicting the merged PR #103 and the extension recorded in main AGENTS.md and roles/README.md. The status now says only that the documentation was integrated into main, while explicitly retaining that chat activation and any technical permission extension are not proven.

## Boundaries
One existing role file only; no code, product behavior, owner mandate, other role, ETAT, access, permission, STOP, cost, service or runtime changed. This is a support-branch candidate, not a merge or promotion.

## Verification actually executed
- Exact branch readback: role file blob `c8ada4ba7327b0a5ec2499217519e3c13a461776`; receipt read from the same support branch.
- Cross-file static readback: 5/5 checks PASS — integrated-status wording present; stale “candidat à l'intégration” absent; chat activation/technical permission explicitly remain unproven; AGENTS extension retained; roles registry extension retained.
- Git compare from base `d2f0235f8e636a1106008ac59e32316682d63e48` to pre-receipt branch head `1a63f8d36fb7a1d38a59fec37f5ee6fd01ec86aa`: 2 ahead / 0 behind, exactly two paths — this receipt (added) and `roles/ingenieur-transverse.md` (one-line change). No other file changed.
- Current `main` at readback remained `d2f0235f8e636a1106008ac59e32316682d63e48`; no merge, PR, or main write.
