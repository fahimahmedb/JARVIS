# M06 — consommation R07 : inverse callback / bail

Date : 16 décembre 2026

**Verdict :** `PASS_SCOPE_M06_R07_INVERSE_CALLBACK_CONSUMER_REVIEW` / `NO_CHANGE_REQUIRED_TO_TESTED_M04_STRICT_ADAPTER` / `BLOCK_M03_ACTIVE_LEASE_CALLSITE_CONTRACT` / `UNKNOWN_PACKAGE_COMPOSITION_AND_NATIVE_BINDER_RUNTIME` / `PARK_NATIVE_BINDER_PACKAGE_AND_RUNTIME`.

**Nature :** reçu M06 evidence-only. Consommation des preuves R07 et réconciliation avec les constats M06 déjà présents dans ETAT. Aucun test R07 rejoué, aucun code modifié, aucun changement ETAT/main, aucune intégration ou promotion.

## Base canonique et non-chevauchement

- Main relu : `b3a7da5613deccb6b9f4ebb9757163fce2624b38`.
- ETAT blob : `c6181fce137bc2e29bff1dcb66cbcfb857ada89f`.
- MANDAT blob : `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`.
- AGENTS blob : `cc8adf9ab5ba620f242f64898aee50464778d1fc`.
- ROADMAP blob : `5acf037462fd33c29af5c11c6bb14769a6a65a80`.
- Le main courant consigne déjà le BLOCK M03 relatif au bail actif unique et la revue M06 antérieure de l'API Supervisor. La nouvelle preuve R07 n'est pas une preuve d'intégration.
- Sujet R07 : branche `support/r07-strict-adapter-inverse-callback-misbinding-20261216` @ `5d8a860875b678a73ab079aab97d39e311844698`. Compare au main courant : 1 commit ahead / 16 behind, merge-base `684126d24e3a11e02d1a8c5cb25d71789b87e7c2`, cinq fichiers ajoutés sous `evidence/r07/` uniquement.
- Reçu R07 blob `a4b005a77a4586656246b3e67760e590c95f9c76`, source-pins blob `3190ca09b5e22d23e39bd56ea28a0784fbf06f02`, terminal blob `1499d47c1ff4c5d3c802752f76e00acc7c6daab6`, witness blob `1f72d7801545e73fad2a3c11af484b5603c33012`.
- Le rôle M06 n'a pas d'autorité de fusion ni de promotion. L'activité physique d'un autre fil M06 reste UNKNOWN ; ce lot précis n'avait pas de branche M06 de consommation avant cette reprise. Aucun transfert global de rôle n'est revendiqué.

## Identités exactes des sources consommées

- M03 LeaseScope : branche `m03/lease-backed-scope-producer-dev-20261216` @ `73450f14da91adb7702b5e2f5f8009498d220235`, `jarvis/core.py` blob `8d94f837c7c40f39e9478fda6715012883c5c6fe`, slice SHA-256 `73a54e03f1ee392be718dfcf86bc8e571e70fd0151f350d57691da99bffd72b8`.
- M03 Supervisor : branche `m03/lease-backed-supervisor-bridge-dev-20261216` @ `5265c8c3e520ba7b9d5639aeebe05503b97afee4`, `jarvis/supervisor.py` blob `1abc6f00e0433c47b7ce999c20a2a374989b14cb`, méthode `claim_document_scope` SHA-256 `48fd20ef7a26483136874f9dd3ecacfdcc96404d111f62ff972dd22bb37dbafe`.
- M04 strict adapter : branche `m04/controller-owned-registry-cas-composition-20261216` @ `04d7a8be4997b21ea7089a701b9daa876bc66405`, `jarvis/m04_controller.py` blob `066ddd668232ce908fad63fd4a716c544bed9034`, fonction `guarded_native_document_controller_from_claim` SHA-256 `a2f94de208cd17f5a1735e4c59c46d56f9886ece6f853b453694de2a636a6ffd`.
- Test maintenu M04 `tests/test_m04_supervisor_scope_composition.py` blob `3f69ac128909f9af09475f331a3a9ebdf8a8c971`.
- Les trois têtes de branches M03/M04 et les blobs ci-dessus ont été reconsultés ; ils correspondent aux pins du reçu R07. Le `core.py` de la branche M04 reste le blob main antérieur `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`, sans le type LeaseScope. Le témoin R07 charge donc la slice LeaseScope M03 comme seam d'import source-dérivée ; il ne démontre pas l'intégration du package M03/M04.

## Preuve R07 réutilisée sans rejeu

Le terminal R07 rapporte CPython 3.13.5/Linux, commande `python3 -I -S -B witness.py`, exit 0, trois scénarios et une seule entrée du binder stub :

1. Bail P1 exact + callback de son propre LeaseScope + grant P1 : atteint le binder stub.
2. Bail P1 + callback du scope P2 + grant P1 : refus `DOCUMENT_CONTROLLER_SCOPE_INVALID` avant le binder.
3. Bail P1 + callback d'un second bail P1 (task ID différent) + grant P1 : refus identique avant le binder.

Le witness affirme et vérifie les trois hashes de slices source. M06 n'a ni exécuté le witness ni rejoué les scénarios. Le résultat est limité au garde d'entrée de l'adapter avec Store, DocumentGrant, GitMemory et binder synthétiques.

## Challenge consommateur M06

- **Constat confirmé, portée étroite :** le code exact M04 lie le callback au type LeaseScope, au Store exact, au projet, au task ID, à l'owner, à la génération et à la méthode `LeaseScope.is_running`. Les deux cas négatifs effectivement testés démontrent le refus d'un callback d'un autre projet et d'un autre task ID du même projet. Le contrôle positif démontre que le tuple exact atteint le binder stub.
- **Couverture non démontrée :** le témoin trois-cas ne varie pas séparément owner et génération. Le test maintenu M04 contient des cas supplémentaires (Store étranger, lambda appelante, génération mutée, type LeaseScope absent), mais ce fichier n'a pas été exécuté dans ce lot. Ne pas étendre le PASS aux cas non exécutés.
- **Limite de composition :** la source M03 `Supervisor.claim_document_scope(grant)` appelle elle-même `store.claim(...)` et crée un nouveau bail. Le `Supervisor.cycle()` de la même branche appelle `admit_next()` puis `store.run_once(owner=...)` ; aucun callsite observé ne transmet le bail déjà détenu au strict adapter. Le reçu M03 sur main confirme le BLOCK `M03_ACTIVE_LEASE_CALLSITE_CONTRACT`. Ne pas ajouter un second claim indépendant pour brancher M04.
- **Limite package/runtime :** le témoin utilise une import seam source-dérivée pour LeaseScope et un binder stub. Il ne prouve ni l'import du même type dans le package M04 intégré, ni l'exécution du Store SQLite réel, ni l'enregistrement Hermes, ni le binder natif, ni le cycle Supervisor, ni le modèle cross-thread, ni STOP/fencing natif.
- Le précédent rapport M04 `25/25` reste soumis à `BLOCK_EXACT_EXECUTION_WITNESS_CUSTODY`. Le nouveau témoin trois-cas est distinct ; il ne répare pas cette custody et ne remplace pas les sept tests maintenus.

## Décision et prochaine action

- `NO_CHANGE_REQUIRED_TO_TESTED_M04_STRICT_ADAPTER` pour les deux formes de misbinding effectivement testées.
- Maintenir `BLOCK_M03_ACTIVE_LEASE_CALLSITE_CONTRACT` et `BLOCK_MAIN_SUPERVISOR_WIRING` : M03 doit faire passer au contrôleur le bail unique déjà détenu par le cycle, sans second claim, en conservant owner/generation/renew/finish.
- M04 doit intégrer le type LeaseScope exact dans le package candidat et exécuter les tests maintenus puis la régression package sur checkout exact. M06 consommera ensuite le reçu et les identités sans rejouer les cas déjà exécutés.
- `UNKNOWN_PACKAGE_COMPOSITION_AND_NATIVE_BINDER_RUNTIME` / `PARK_NATIVE_BINDER_PACKAGE_AND_RUNTIME` maintenus. C2 `STOP/NON_EXECUTED`, T03 `NON_EXECUTED`, T04 `BLOCK_REAL_M04_ADMISSION`, N4/N5 `BLOCK` inchangés.
- Aucun modèle, Hermes runtime, réseau, credential, projet réel, Oracle, Quant, service, permission, coût, STOP, PR, merge, activation ou code produit touché. Aucun test exécuté par M06.
