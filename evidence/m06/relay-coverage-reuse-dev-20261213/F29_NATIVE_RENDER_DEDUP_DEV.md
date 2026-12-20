# F29 — native render and dedup DEV witness

- Scope: isolated synthetic fixture, no real skill mutation, no model, no product admission.
- Hermes exact source pin: 750c82d8c6ea29fe0d431cd71d4baef86692eb64.
- Native source blobs: agent/skill_preprocessing.py 12da1e9bf9d8d660c3f03298e51697de87b04c50; tools/skills_tool_dedup.py ee11cf05cd3231d07a3da5b67dbd1b64488eb88d. Full modules loaded with synthetic config, approval, provenance and host-gate adapters.
- Script: view_probe.py, Git blob 22529df35cfb3c06d328b1b5d4f75f599b5ead73.
- Executed on Mac Python 3.13.7, PID 30856: python3 -I -B view_probe.py; exit 0.
- Raw log: view_probe.log, Git blob d61ecf2d920c9697fd38efbf19977e9fd27fdd67, 518 bytes, SHA256 05368355d30afca079c943a73c6d0f57900358665778332ccaf61a5b9b714c8c (hash PID 30875).
- Scratch created PID 30793; own scratch cleanup and absence verified PID 30893 (PASS_M06_OWN_SCRATCH_CLEANUP True).

## Observations

1. Initial full content, identical repeat yields stub.
2. Same-size change and rollback each yield full content.
3. Task and linked-file keys separate.
4. Context reset affects only target task.
5. Preview invalidates cache; notice preserves full result.
6. Same raw template rendered for different sessions yields distinct full content.
7. Actual boolean false and missing inline_shell do not attempt shell.
8. String "false" is truthy; fixture host gate refused the attempted execution. No subprocess or shell executed.

## Decision

NO_CHANGE_REQUIRED for native dedup. Reuse rendered-content hashing and native reset; require strict actual boolean false for inline_shell in admissible configuration; keep host refusal and no automatic skill mutation. Raw package identity alone does not establish rendered identity. Fixture task separation does not prove real cross-project isolation; fixture gate is not proof of actual production host refusal. No full skill_view, actual config, model, intellectual gain, senior/expert qualification, real rollback promotion, or E2E proof. No F24 replay. F24 cession and M02 model admission remain separate dependencies. No extra cost, no ARM/AMD execution, no main/ETAT mutation.
