# M06 — R07 source-pinned native Hermes registry and CAS composition consumer review

Date: 2026-12-16

**Disposition:** NO_CHANGE_REQUIRED_DUPLICATE_OF_EXISTING_M06_R07_PREDECESSOR_REVIEW / PARK_SUPPLEMENTAL_CONSUMER_NOTE / KEEP_BLOCK_NEW_SUPERVISOR_API_COMPOSITION_NOT_TESTED.

## Scope and anti-overlap

Read-only M06 consumption of the new R07 source-pinned DEV composition. This receipt does not rerun the R07 witness, the M03 18-case Supervisor witness, the M04 4-case scope witness, or the M06 CAS tests. It does not claim an independent scientific replication or formal promotion review.

The prior M06 Supervisor API consumer receipt is m06/m03-supervisor-claim-api-consumer-review-20261216, HEAD c621175d305cfe37e350c6c77128eec163405675, receipt blob bb93eb4ad5f7f162e527f68907b90fc974768a12. That receipt confirms a source-level Supervisor.claim_document_scope candidate but no M04 call site. The R07 composition reviewed here explicitly uses direct synthetic Store.claim, not Supervisor.claim_document_scope; it does not close that wiring gap.

## Correction de déduplication

Un reçu M06 antérieur avait déjà consommé le même R07 branch et les mêmes artefacts avant la création de cette branche : m06/r07-predecessor-composition-consumer-review-20261216, HEAD 2203f9d5d6969093b3847f10b7f01464f252dcc8, commit du 2026-12-16T03:20:11Z, reçu blob dd8e01ae034a810923d57a39a3ae2d21c44ced34. Il couvre le même résultat same-thread, le même échec fail-closed cross-thread, le fait que R07 utilise direct Store.claim et non Supervisor.claim_document_scope, ainsi que les mêmes limites runtime/package.

La branche présente est donc un doublon de consommation, pas un nouveau lot ni une seconde validation. Le reçu M06 antérieur est l'autorité canonique. Aucun BLOCK n'est levé et aucune qualification supplémentaire ne doit être comptée à partir de cette branche. Cette copie est conservée uniquement avec ce marqueur de déduplication ; ne pas la fusionner ni la traiter comme preuve distincte.

## Canon and exact evidence

JARVIS main at review: bff1548da6ca7d36b0fc1b0aaa97364b38924ea7. ETAT blob: e7cfc8a96f6107d26c5309d03c86716ce165f60f. MANDAT blob: 7e70cc8ad2c11bf31135ba49f27c8f24862b2224. AGENTS blob: cc8adf9ab5ba620f242f64898aee50464778d1fc.

R07 evidence branch: support/r07-controller-owned-hermes-cas-composition-20261216, HEAD e3960b1d374c26f8d68b394faab822ef5c235341, created 2026-12-16T03:12:34Z. Base main f9a792a5ac00c070567f9a5b0931697c4ddd90b5. Compare to reviewed main: 1 commit ahead / 10 behind; merge-base f9a792a5ac00c070567f9a5b0931697c4ddd90b5. All five changed paths are evidence/r07 artifacts; no product source changed.

- R07 receipt blob: 2f51e0792476ecd60134b4ab8b36413708525dbe.
- run.json blob: 209e300629bc787d4eab623b249bcbfb843616fe.
- source-pins.json blob: 360aeb27843dc71715d6c1356a7aa5188415fd62.
- terminal.log blob: 598c02615d9438048e056f4de5721f325f6209db.
- witness.py blob: abb48ca5b8d739c678358db8462fec6a1a607f37.

The witness pins 14 source files by Git blob, SHA-256, and byte length. Key exact subjects:
- M03 typed Store/LeaseScope candidate: m03/lease-backed-scope-producer-dev-20261216 @ 73450f14da91adb7702b5e2f5f8009498d220235; jarvis/core.py blob 8d94f837c7c40f39e9478fda6715012883c5c6fe.
- M04 controller-owned scope candidate: m04/controller-owned-registry-scope-20261216 @ 21f71a58bce9416c61afd181b92023476bfe75c3; jarvis/m04_controller.py blob be9c32b853a01f267f4903a2d2ca3217d53083fa.
- M06 CAS binder candidate: m06/f29-owned-entry-cas-fix-20261216 @ 2101663bb80de57fbfdabaffd86a992ddd7ced3f; jarvis/hermes_document.py blob c23e7d688a330862a7617a2e52765e6b1a83c19a.
- Hermes upstream tools/registry.py blob cdb33762d9fdf370ddba65d7f7445e7403ab9d7f and tools/arg_validation.py blob d1084f91c1c7c5f24e129d0b8a407d164aa27288, pinned to NousResearch/hermes-agent commit 750c82d8c6ea29fe0d431cd71d4baef86692eb64.

## Execution consumed

Producer terminal reports:
- Host MacBook-Air.lan, Python 3.13.7 / Darwin.
- Command: python3 -I -B -S integrated_controller_cas.py; process 96337; exit 0.
- Private synthetic SQLite Store, four synthetic project leases, four controller constructions and 15 synthetic GET calls.
- GhReadOnlyGet was replaced with an in-process JSON double. No network, token, credential, real repository, Oracle or Quant service was used.

Reported scoped results:
1. M03 Store.claim → typed LeaseScope.is_running → M04 controller callback passed on the creating thread.
2. M04 generated an absolute private native scope with mode 0700.
3. The exact pinned Hermes registry isolated nested same-name tool scopes; inner cleanup preserved the outer registration; both were removed on exit.
4. Native binder nominal read and M06 verify_find_many_receipt passed. The receipt states controller_coverage=COMPLETE_VERIFIED, model_coverage=EXCERPTS_ONLY, claim_status=UNKNOWN, authority_granted=false.
5. Unknown arguments, duplicate find_many, bool-as-index, bare-thread access and escaped handler after close were refused before additional transport.
6. Project STOP revoked the exact LeaseScope; clearing STOP did not revive it; M04 remained revoked and issued no extra GET.
7. Native registry stale-identity CAS preserved the foreign replacement; cleanup raised NATIVE_DOCUMENT_CLEANUP_CONFLICT rather than deleting the foreign entry.

M06 consumed these producer results; it did not rerun the test.

## Challenge and limits

A copied Hermes ContextVar scope is visible in a worker thread, but the exact M03 SQLite-backed LeaseScope.is_running raises sqlite3.ProgrammingError under default SQLite thread affinity. The M04 handler returns DOCUMENT_READ_REFUSED before transport. This is fail-closed, not a successful cross-thread read; it is an availability limit if dispatch is offloaded.

The pinned Hermes ToolRegistry.dispatch source calls synchronous handlers inline (registry.py lines 1014–1035); this binder registers a synchronous handler. Therefore the nominal tested path is same-thread. Whether the admitted runtime dispatches on another thread remains UNKNOWN.

The witness uses direct synthetic Store.claim and scope_for_lease; it does not load or call Supervisor.claim_document_scope. It does not test the M03 Supervisor producer wiring, trusted request origin, objective_version binding, full JARVIS/Hermes package import, maintained package suites, real GitHub GET/credential path, admitted runtime, model, iPhone, endurance, activation, or promotion. The source-pinned Hermes modules are imported directly; this is not a full Hermes package runtime.

The second R07 branch support/r07-m03-lease-to-m04-controller-composition-20261216 is a narrower 8/8 source-derived composition using a binder stub. It adds no native registry/CAS coverage beyond the stronger source-pinned native harness above and is not a separate M06 lot.

## Decision and next action

- PASS within the narrow source-pinned harness scope: M03 LeaseScope, M04 controller-owned scope, actual pinned Hermes registry, M06 CAS cleanup, and synthetic document verification compose on the creating thread.
- No new status change: the prior M06 receipt already records this source-pinned native registry/CAS harness. Keep its narrow scope and all of its limits; do not count this branch as another verification.
- Keep BLOCK on the actual Supervisor-to-M04 call site: this witness uses direct Store.claim, not Supervisor.claim_document_scope. The Supervisor API candidate remains unintegrated.
- Keep UNKNOWN on admitted runtime dispatch threading, trusted request origin, objective_version, and full-package behavior.
- PARK full package/runtime and any promotion until M03 Supervisor.claim_document_scope is actually wired through a trusted M04 call site, the exact composition is run on an admitted synthetic checkout with maintained package regression, the cross-thread limitation is resolved or the admitted runtime's same-thread dispatch is evidenced, and a distinct review is recorded.

No product source, main, ETAT, PR, skill, permission, grant, credential, model, runtime, Oracle, Quant, real project, cost, service, activation, C2, or STOP state was changed. C2 remains STOP/NON_EXECUTED; N4/N5 remain BLOCK. No prior witness or test was rerun by M06.
