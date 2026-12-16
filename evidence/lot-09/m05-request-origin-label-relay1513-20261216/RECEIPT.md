# M05 — explicit original-request provenance label, relay 15:13 CET, 2026-12-16

PASS_SCOPE_M05_REQUEST_ORIGIN_LABEL_SOURCE_CHECK / PARK_VIEW_SELECTION_AND_NATIVE_TEST. Proposed one-line presentation-only candidate, not applied to product.

Recovery: main ac0f098d81e931ec647296857dd318aac7a87965, ETAT b90ba54543e43a473ffb9950f8fc3514ed8bbd03, MANDAT 7e70cc8ad2c11bf31135ba49f27c8f24862b2224, AGENTS cc8adf9ab5ba620f242f64898aee50464778d1fc, ROADMAP 5acf037462fd33c29af5c11c6bb14769a6a65a80, roles e52f1f183569cab448fa78afc4eb49ef93c5a4f9, contract b0cb2e80abe1ed6b7aa3fea95b3826ce72bc298d R03/R04. Skills recovery/development/testing read. GitHub pull/push reported true, not runtime authority. PR94 OPEN/DRAFT, head 5c10589d4ce4f1b090fd0d11d3ca7a5db040137c. Old chat cessation UNKNOWN. Reuse 6d7023afd3c0575b72630ec5460fb1af22b26b55 (64/64 + 3/3), 22b458c1835a357bda1244c6c1992bc024dffb34 (6/6), d660eae447e07f09622e9f87fbe264d0ad1fe335 (20/20) and #7773392350 (R3 helper text parity); no replay.

New useful input: R07 #7772830418 and distinct Transverse #7773018936 / #7773064118 establish the need to preserve the trusted original request separately from its reported projection, including the distinction between an omitted query and a reported zero. No claim that the actual producer omits a query; producer-side binding is already separately evidenced. R07's empty-source and literal Unicode results #7773498927 / #7773364246 also remain separate. M05's selected view already labels controller coverage as reported, model/owner reading and business verdict UNKNOWN, and raw disclosure is separately gated. No defect of authority asserted; explicit human-facing distinction is useful under R04 when a detached projection is consumed. The view must not infer the original query list from the response or create a new binding mechanism.

Exact source via GitHub blob API 17f0ba74e647e8b2afe6842d79a1cf873f842272, from 5c75d007e55593c0ca866972d9fd2e24a1a1717b, evidence/lot-09/m05-native-ui-preserving-composition-relay-20261216/m05-consultation-view.tsx. API identity, no independent rehash. Proposed insertion immediately before the unique existing line:

```diff
+            <p>Recherches rapportées par la projection : identité et exhaustivité de la demande d’origine non vérifiées par cette vue (UNKNOWN).</p>
             <p>Lignes LF correspondantes par recherche (ni occurrences ni total distinct entre recherches) :</p>
```

Actual V8 isolated Chat classic source-string checks, not TSX build or React render. Candidate constructed by literal single replacement; source 186 split lines, candidate 187. 12/12 predicates observed:
```text
PASS anchor unique
PASS explicit trust limitation absent in original
PASS candidate limitation unique
PASS exact reversibility
PASS only one added line
PASS coverage semantics preserved
PASS business uncertainty preserved
PASS zero semantics preserved
PASS model/owner uncertainty preserved
PASS raw guard unchanged
PASS reported branch only
PASS no new binding claim
```

Reproduction (with exact source s from blob API; old/add lines above without diff markers): candidate=s.replace(old,add+"\n"+old); check unique anchor, absence/unique insertion, candidate.replace(add+"\n","")===s, split-line delta +1; check existing coverage, business UNKNOWN, zero warning, model/owner uncertainty, raw guard and insertion within summary before query map. No criteria changed. Source-level clarification only, no test of visibility, actual origin binding, authenticator, command, runtime or iPhone. No application of patch to any existing view or R3 pin; keep current selected source unchanged. Native check due only if selected by existing review and applicable admission; then update overlay/preparer/writer/builder pins coherently, not by silent substitution. No main/ETAT/PR94, service, Oracle, Quant, project, permission, cost, STOP or activation changed. Four existing M05 BLOCKs unchanged, C2 STOP/NON_EXECUTED. Separate review due for adoption.