# M02 — TI01 canonical action-enum surface review

Date: 2026-12-16  
Role: M02 — Intelligence  
Status: `PASS_SCOPE_CANONICAL_POLICY_ENUM_SEARCH_13_FILES_NO_HITS` / `PARK_ACTION_ENUM_CONFIRMATION_CONFIRMED` / `UNKNOWN_EXHAUSTIVE_REPOSITORY_ENUM_SEARCH`

## Scope and base

- Review branch base: `main@170c29d54241c73bedbe83d45e270c57242baaec`.
- ETAT blob at base: `31cd09f79eefc4a9ebf0d2786f36d4db0dd6807b`.
- Existing TI01 action-classification challenge: branch `m02/ti01-action-classification-challenge-20261216`, HEAD `64372b4829ee7b06acfdb88d655db1eed4a2692a`, receipt blob `117da4e1a643adce7519fc29d387b94a724ad544`, script blob `2ba7a60ffcee5375eba10e83f6932c0aeab9601a`, run log blob `fe8c3618d1513001792261e857088e44e8cb179c`.
- TI01 source fixture: branch `m02/ti01-intent-stakeholder-ambiguity-contract-20261216`, HEAD `ade808626428a7e86d218943a3df2d1223341544`, `challenge.py` blob `a807880210e3b1607f20c08eac33019094edbb0e`.

## Exact canonical surfaces searched

A read-only exact-source script fetched the following 13 paths at the pinned main HEAD and searched for the literal values `READ_ONLY`, `EXTERNAL_EFFECT`, `PROHIBITED_EFFECT`, `action_class` and `effect_class`:

| Path | Blob |
|---|---|
| `MANDAT.md` | `7e70cc8ad2c11bf31135ba49f27c8f24862b2224` |
| `AGENTS.md` | `cc8adf9ab5ba620f242f64898aee50464778d1fc` |
| `decisions/ADR-0004.md` | `fe9fccf7c01291217bb27d5480a9486084bc871a` |
| `decisions/ADR-0005.md` | `2d0e38d961e9973010e022c117671bd2df1312bb` |
| `docs/oracle/m02/01_CADRAGE.md` | `ed609812c775926c91b5e3603cfe20bd78e01729` |
| `docs/oracle/m02/02_BESOINS.md` | `2fc4a35ce451dc95433289043df7932acb2cdc74` |
| `docs/oracle/m02/03_SFD.md` | `1cadef94e86a5cd04505f11bfc88dbaf8e52b72f` |
| `docs/oracle/m02/04_STRATEGIE_TESTS.md` | `c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0` |
| `roles/README.md` | `e52f1f183569cab448fa78afc4eb49ef93c5a4f9` |
| `tools/check_governance.py` | `4109f96ef19e0f3656ebfede8527d49f12b963d3` |
| `jarvis/tools.py` | `a70f72172a78d96e9d5f4e64d5d3599b2d87f2f7` |
| `tools/m02_pilot_hermes_tool.py` | `9915f0166dcf2ce071934efd09fc3cf40903a6bc` |
| `tools/m02_pilot_reference.py` | `1b3de15cbc139af4231f41b84dd816100250bad7` |

Executed result: **0/13 canonical surfaces contain the searched enum tokens or named action/effect-class fields**. The MANDAT and AGENTS do state general constraints around external APIs, authority, permissions, STOP and shared effects; they do not define this exhaustive three-value action taxonomy.

The two TI01 evidence fixtures do contain the three values. That establishes fixture usage, not policy adoption or exhaustiveness.

## Conclusion

The existing scratch guard's three values (`READ_ONLY`, `EXTERNAL_EFFECT`, `PROHIBITED_EFFECT`) are observed fixture values only. The exact governing documents and selected M02/tooling surfaces reviewed here do not define them as a canonical exhaustive enum.

This is a scoped search, not an exhaustive repository-wide code search. It does not prove that no implementation-specific value exists elsewhere. No new class is inferred or proposed.

Decision: `PARK_ACTION_ENUM_CONFIRMATION_CONFIRMED`. OWNER/the authority for the contract must define or explicitly adopt the exhaustive action/effect enum before the scratch guard can be ported. Until then, keep unknown/missing/malformed classifications at `UNKNOWN_EFFECT_CLASSIFICATION`; do not silently expand the allowlist.

## Non-actions

No change to the TI01 source fixture, scratch guard, policy, MANDAT, AGENTS, ETAT, source code, model, runtime, external effect, project, permission, service, threshold, cost or activation. No hidden or refused lot accessed. C2 remains **STOP / NON_EXECUTED**. No runtime or human qualification is claimed.
