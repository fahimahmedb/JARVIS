# M06 — consommation du prototype R07 bound LeaseScope project guard

Date : 2026-12-16

**Disposition :** `PASS_SCOPE_R07_BOUND_LEASE_SCOPE_GUARD_PROTOTYPE_11_OF_11` / `FINDING_PROTOTYPE_NOT_CURRENT_M04_IMPLEMENTATION` / `FINDING_PROJECT_ONLY_NO_STORE_TASK_OWNER_GENERATION_BINDING` / `BLOCK_M04_OWNER_ADOPTION_AND_FULL_CHECKOUT_REGRESSION` / `KEEP_UNKNOWN_GRANT_PROVENANCE_ORIGIN_OBJECTIVE_VERSION_AND_THREAD_MODEL` / `PARK_NATIVE_BINDER_AND_RUNTIME` / `NO_REPLAY`.

## Canon et sujet

- Base exacte : main `d74c6419e160170af6c64847ea28f0296b097237`; ETAT blob `d343243c157865a736eb650a199838c7601a3bec`; MANDAT `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`; AGENTS `cc8adf9ab5ba620f242f64898aee50464778d1fc`.
- Lot R07 consommé : `support/r07-bound-lease-scope-project-guard-20261216` @ `32c85ab32a059496ad0854755f55494dcd762d9f`.
- Reçu R07 blob `d30096d9619ff882977f0d06e2adea0507505b7d`; witness blob `1fc2214d111543ed425bfc03502a8de950f7bc3e`; terminal blob `7f4c2f4bf1f266888eed5eb5ff0ac33dcebf4ea2`; source-pins blob `cddf143d860dac0e6e4a33bd580edd13f286acc0`; SHA256SUMS blob `3e4710cf974964d20ad964ed3f1741a8e28cc020`.
- Branche R07 evidence-only, divergente du main courant (1 ahead / 19 behind au relevé). Aucun rebase, merge ou patch produit.
- Cette consommation M06 est distincte du reçu M06 précédent sur la composition R07 live-GH (commit `4670962b335ebad73a07b3ebc70d9325e120a0ad`) et de la consommation antérieure du garde M04 tuple-based (commit `4dddb50fd451605b142c20adbe0e2bd153ad1f27`, reçu blob `c710f5021d49e051713b063f3b14e9687b817ed6`). Ces preuves sont réutilisées, non rejouées.

## Identités vérifiées

- M03 `supervisor.py` blob `1abc6f00e0433c47b7ce999c20a2a374989b14cb`, lignes 56–74 ; `core.py` / `LeaseScope` blob `8d94f837c7c40f39e9478fda6715012883c5c6fe`, lignes 50–68.
- M04 ancien contrôleur callback-only blob `be9c32b853a01f267f4903a2d2ca3217d53083fa`.
- M04 tuple project-binding candidate blob `77450c3f3bdbb204b610fe25c7c974a6814b2a56`, régression ajoutée blob `4aca563e93969bab07b9b9713072bf7b6648f237`, reçu M04 blob `1c99ad518d92404ac68631d6b9a8078bc75ca69f`.
- M04 acceptation callback M03 receipt blob `5e7cafff7832051485b677a0a80b6b0a90bcc6f0`.
- M04 strict helper candidate distinct : branche `m04/controller-owned-registry-cas-composition-20261216`, contrôleur blob `066ddd668232ce908fad63fd4a716c544bed9034`, reçu `SUPERVISOR-LEASE-RECEIPT.md` blob `73d7c1781aa2ff52ebcaede7f1eb730dc3a1f8f7`.
- Les six pins source/receipt déclarés dans `source-pins.json` ont été re-fetchés sur leurs refs exactes et correspondent (6/6). Le commit M06 lié `4dddb50...` résout son reçu au blob `c710f5021d49e051713b063f3b14e9687b817ed6`.

## Ce que le 11/11 démontre réellement

- Environnement rapporté : CPython 3.13.5, Linux 6.18.64 x86_64 ; commande `python3 -I -S -B witness.py` ; exit 0 ; terminal : 11/11 PASS.
- `LeaseScope` et `Supervisor.claim_document_scope` sont source-derived des blobs M03 épinglés. `Store`, `DocumentGrant` et `GitMemory` sont des fixtures.
- La fonction exécutée est `proposed_m04_guard`, définie dans le witness R07. Le witness dit explicitement que ce garde est proposé, et non présent dans le contrôleur M04 courant. Il ne lance pas le contrôleur M04, le binder M06, le registre Hermes, `GhReadOnlyGet`, un transport ou un accès réseau ; le compteur de transport est un simple stub.
- Le prototype vérifie : type exact `LeaseScope`, `scope.project == grant.project`, puis `is_running() is True`. Il refuse le callback P1 avec grant P2, les lambdas et lookalikes, et un bail stoppé.
- Le prototype ne compare pas `scope._store` au Store du Supervisor, ni task id, owner, génération, lease exacte, commit/source ou snapshot complet du grant. Le witness le démontre lui-même : une `LeaseScope` forgée avec un Store personnalisé always-active passe ; un grant différent du même projet mais d'un autre commit passe.
- Verdict M06 : PASS limité à la correction prototype du mauvais appariement projet le plus simple. Ce n'est ni un test de l'implémentation M04 ni une qualification du cycle M03→M04→Hermes→M06.

## Challenge des contrats existants

- Le contrôleur M04 tuple-based (`77450c3f...`) compare `m03_scope[1]` à `grant.project`, mais ce tuple est un argument séparé de `is_running`. Le reçu R07 6/6 prouve le chemin nominal où le caller dérive les deux de la même lease ; il ne lie pas intrinsèquement le callback au tuple. Le reçu M06 antérieur `4dddb50...` avait déjà consommé cette garde fonctionnelle sans prétendre au bridge natif.
- Le contrôleur M04 callback-only (`be9c32...`) exige un callable et le résultat exact True ; il s'appuie sur le caller trusted, sans vérifier lui-même `is_running.__self__`.
- Le helper strict M04 (`066ddd...`) va plus loin : type exact `LeaseScope`, même Store que le Supervisor, projet, task id, owner, génération et cohérence avec lease/grant. Mais son reçu M04 rapporte 25/25 avec un SHA du témoin local exécuté différent du témoin commité ; le reçu M06 antérieur `evidence/m06/m03-m04-supervisor-lease-cas-composition-consumer-review-20261216`, blob `f1b5d4b89cd1b3847e6c909f30ac43b3e5af5710`, conserve `BLOCK_EXACT_EXECUTION_WITNESS_CUSTODY`. Aucun de ces tests n'est rejoué ici.
- Le modèle de menace explicitement couvert par le prototype est l'erreur de raccord du caller. Un caller in-process délibérément hostile peut fabriquer un `LeaseScope` avec un Store personnalisé ; le prototype n'est pas une capability ni une authentification. La provenance du grant et le lien à l'origine/version objective restent séparés.

## Écart constaté dans ETAT.md

Le delta M03 actuel d'ETAT (blob `d343243c157865a736eb650a199838c7601a3bec`, ligne 959) attribue au reçu R07 11/11 des contrôles de même Store que le Supervisor et d'égalité project/task/owner/generation.

Le reçu et le witness R07 effectivement épinglés (`d30096d...` / `1fc2214...`) ne démontrent pas ces contrôles : `proposed_m04_guard` ne reçoit pas le Supervisor et compare uniquement le type exact et le projet. Les contrôles Store/task/owner/generation appartiennent au helper strict M04 distinct (`066ddd...`), dont la preuve d'exécution reste bloquée par le mismatch de witness.

**FINDING_ETAT_SUMMARY_OVERSTATES_R07_PROTOTYPE.** À corriger par le propriétaire de la consolidation ETAT ; M06 ne modifie pas ETAT.md.

## Limites maintenues et prochaine action

- `Supervisor.cycle()` n'est pas câblé au claim ; aucun callsite intégré ni cycle complet n'est prouvé.
- `request origin`, `objective_version`, provenance/fraîcheur du grant et thread model runtime restent UNKNOWN.
- Aucun test package maintenu, binder natif, registre Hermes, vrai transport, réseau, credential, modèle, runtime, iPhone, projet réel, Oracle ou Quant exécuté dans ce lot.
- C2 reste `STOP/NON_EXECUTED`, T03 `NON_EXECUTED`, T04 `BLOCK_REAL_M04_ADMISSION`, N4/N5 `BLOCK`. Aucun droit ou STOP modifié.
- M04 OWNER doit choisir un seul contrat à adopter : le contrôle minimal du bound method (avec limites explicites) ou le helper strict existant. Ne pas créer un troisième adaptateur. Pour le helper strict, réconcilier d'abord les octets exacts exécutés et committés, puis exécuter les tests maintenus sur checkout exact. M03 garde séparément le callsite `Supervisor.cycle()` et la provenance/origine/version.
- M06 consommera les nouveaux blobs sans rejouer les 11 assertions, les 25 assertions ni les témoins précédents.

**Effets de cette revue :** aucun test rejoué, aucun code source modifié, aucun main/ETAT/PR/rebase/merge, aucune activation, aucun droit ou STOP modifié.
