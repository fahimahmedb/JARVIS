# M06 — addendum consommateur R08 : rerun horodaté du budget par origine

Date : 2026-12-16. Revue de preuves seulement ; aucun rejeu de `witness.py`.

## Verdict

`PASS_SCOPE_M06_TIMESTAMPED_R08_RERUN_CONSUMED` /
`PASS_SCOPE_ORIGINAL_R08_MANIFEST_7_OF_7_REHASHED` /
`FINDING_PRIOR_M06_RUNLOG_PATH_MISMATCH_CORRECTED` /
`UNKNOWN_ORIGINAL_EXECUTION_TIMESTAMP` /
`UNKNOWN_TRUSTED_CLOCK_ATTESTATION` /
`PARK_ORIGIN_AWARE_BUDGET_CONTRACT_AND_PRODUCT_ADOPTION` /
`NO_PROMOTION`.

## Canon, continuité et branches

- Base exacte de ce reçu : `main@23c222c0f35469c5dc1853d95865d6403aeaaad7`, `ETAT.md` blob `2afbb5b463d91fa7fdb0546790891c7b36bc1294`.
- Revue M06 antérieure : `m06/r08-origin-budget-oversubscription-consumer-review-20261216` @ `08a096914e29b8bbd3436e6a9addd917f5e0d71e`, reçu blob `c103a520eadb50a334acb5f8cdc79ae81475c6aa`, `SOURCE_PINS.json` blob `172195f1696ab122f0e2886cb934711c2433ec19`.
- Producteur initial : `support/r08-origin-budget-oversubscription-20261216` @ `69bed4e63b00a8c1070e509c1ab4588b3906faa8`.
- Nouvel addendum producteur horodaté : `support/r08-origin-budget-timed-rerun-20261216` @ `c1d35de9fd9bd1cbcd575ddb9ac2899260783c5f`.
- La nouvelle branche R08 compare au main observé à sa publication : 1 ahead / 6 behind, merge-base `6f1d6b37be4363049512345cc4faa652f3cef834`, quatre chemins ajoutés uniquement sous `evidence/r08/origin-budget-timed-rerun-20261216/`. Aucun rebase, merge ou intégration.

## Réconciliation du précédent reçu M06

Le reçu M06 antérieur R08 (`m06/r08-origin-budget-oversubscription-consumer-review-20261216`, blob `c103a520eadb50a334acb5f8cdc79ae81475c6aa`) conserve `UNKNOWN_EXECUTION_TIMESTAMP` et indique que M06 n'avait pas rehashé le manifeste complet. Il ne déclare pas de mismatch `run.log`.

Le mismatch `run.log` (blob `ba8d312d6f53234214a664e228ceab3c6fc106ce`, SHA-256 recalculé `b11ef3a359d6331e5b23974fe76b4144007d28e68939c8703d7a819f7666d2c5`) appartient au sujet distinct I7.f, branche `m06/i7f-synthetic-profile-guard-check-20261216`, et non au diagnostic R08 de budget par origine. Il est traité dans le reçu consommateur I7.f séparé (`m06/i7f-synthetic-profile-consumer-reconciliation-20261216`, blob `dccc6207f574655ede2ac2b3d63760e8b7dd9e79)) et dans son nouveau reproducer.

Pour R08, M06 a maintenant rehashé indépendamment les sept fichiers du manifeste original, dont le `terminal.log` canonique (blob `e756870dcf5cea2ef12f8c6199add8da165b779c`, SHA-256 `6a3dfe46ad09e52851de2fff0635c6495bca1482f491b824ed8f5d0e30af5fce)), tous concordants. Le finding d'intégrité restant dans l'ancien reçu R08 est donc fermé ; seule l'absence d'horodatage de l'exécution initiale demeure.

## Réconciliation d'intégrité

**Manifeste original R08 :** Git blob `4d3c26160be3f3133e7f8c97488406550b7f43ab`. M06 a recalculé SHA-256 et Git blob SHA-1 des sept fichiers, tous concordants avec le manifeste et les blobs GitHub :

| Fichier | Git blob SHA-1 | SHA-256 vérifié |
|---|---|---|
| `PRE_REGISTERED.md` | `f76e558bb4fda4d68303294f6877a816665e527f` | `4955144955b0d688b4d0ac88fd96363cf1710cfdd426f831e69640de827132a9` |
| `PRE_REGISTERED.json` | `4376b24adbe1137a62bdc3562bfd81dc037b60a9` | `27b75dae516a22a5e45c7e8c5432ee9f4fb4cf2e1b3fcb2ff5988c81629fea57` |
| `source-pins.json` | `4cdcd260b2cb434fe770995426958053a6e06522` | `2240d0a84d179d5382d3f817860a459e067a27334c60feca7ae22d31755b0d9c` |
| `witness.py` | `22fa9803383b5cd9cc8e3b995ff9dc362988e080` | `f45b7fa2febd10dc8cbceac72a81489aee387751a7d8b36d86130843f0159334` |
| `RESULTS.json` | `6f039086b6bb6d2651c8ad0ba1920dcbcc1a4968` | `cba46644a5b6eca9e38c6ed7d8a9d25bc88c854fdac30e2749aec25650172838` |
| `terminal.log` | `e756870dcf5cea2ef12f8c6199add8da165b779c` | `6a3dfe46ad09e52851de2fff0635c6495bca1482f491b824ed8f5d0e30af5fce` |
| `RECEIPT.md` | `5b7bad8cc717c4a7d983d1de912f4da54e95f197` | `be3f5235abcdefb01268c77e023a471d4b4d7515a217d3fefed450787a1b8834` |

Le témoin original `witness.py`, le pré-enregistrement JSON et les résultats sont ainsi reliés aux identités exactes déjà consommées par M06. Les fragments source `reasoning.fits`, `reasoning.route` et `strategy.require/natural/label` restent ceux vérifiés byte-for-byte dans le reçu M06 antérieur.

**Nouvel addendum :** `RESULTS.json` blob `6f039086b6bb6d2651c8ad0ba1920dcbcc1a4968`, `terminal.log` blob `633b83222360646a588205bb95d8790d7f40ab27`, `RECEIPT.md` blob `e91ca88a87e60f8f1cfdbd3d1aeedfce32dcec27`, manifeste blob `6698d596939d99106006ad10eb768f45ca44df35). M06 a recalculé les trois SHA-256 du nouveau manifeste : `RESULTS.json` `cba46644a5b6eca9e38c6ed7d8a9d25bc88c854fdac30e2749aec25650172838`, terminal `96f7cbbe5b6bc86d038b0719e703aefa2e142fba65eb909ad876a7beff2a1b19`, reçu `522c2ac3df872d162e633f3bee2a600987edb27607b09adc4952f171b6644c5b) : 3/3 concordants.

## Consommation du rerun horodaté

Le terminal producteur lie le nouveau processus aux mêmes octets avant/après :

- Début enregistré : `2026-12-16T03:43:22.268643+00:00`.
- Fin enregistrée : `2026-12-16T03:43:22.573388+00:00`.
- Durée monotone annoncée : `304710206 ns`.
- Commande : `python3 -I -B -S witness.py`, CPython 3.13.5, exit 0, stderr vide, 10 groupes PASS / 0 échec.
- `witness.py` avant/après : blob `22fa9803383b5cd9cc8e3b995ff9dc362988e080`, SHA-256 `f45b7fa2febd10dc8cbceac72a81489aee387751a7d8b36d86130843f0159334`.
- `PRE_REGISTERED.json` avant/après : blob `4376b24adbe1137a62bdc3562bfd81dc037b60a9`, SHA-256 `27b75dae516a22a5e45c7e8c5432ee9f4fb4cf2e1b3fcb2ff5988c81629fea57`.
- `RESULTS.json` identique au résultat initial, blob `6f039086b6bb6d2651c8ad0ba1920dcbcc1a4968`, SHA-256 `cba46644a5b6eca9e38c6ed7d8a9d25bc88c854fdac30e2749aec25650172838`.

Le commit de pré-enregistrement JSON `271b3a8d897de072cd26f82be2322704a1380516` est horodaté GitHub `01:36:44Z), avant le nouveau run déclaré à `03:43:22Z). Le résultat est identique : A_FIRST 500 A / 0 B, risque 0,100 ; B_FIRST 440 A / 60 B, risque 0,148 ; intercalé 450 A / 50 B, risque 0,140 ; budget dépensé exactement 500 dans chaque dimension.

M06 n'a pas rejoué le témoin. Le nouvel addendum résout le manque d'horodatage **pour ce nouveau run producteur**, pas rétroactivement pour le terminal initial, qui reste non horodaté. Les heures et la durée sont enregistrées par le processus producteur ; aucune autorité d'horodatage externe ni attestation indépendante de l'horloge de l'hôte n'est fournie. Le statut gelé `PRE_REGISTERED_NOT_RUN` et le champ `execution_authorized=false` du JSON sont conservés ; aucune autorisation d'exécution réelle ou produit n'en est déduite.

## Décision M06 et frontières

- Fermer le mismatch de manifeste antérieurement allégué : c'était le mauvais chemin `run.log`, alors que le chemin canonique `terminal.log` est intégralement vérifié.
- Fermer `UNKNOWN_EXECUTION_TIMESTAMP` uniquement pour le rerun horodaté du 16 décembre ; garder `UNKNOWN_ORIGINAL_EXECUTION_TIMESTAMP` pour le processus du terminal initial.
- Accepter la reproduction du même résultat synthétique et la chaîne d'identité du témoin/pré-enregistrement/résultat. Le diagnostic reste borné au ledger séquentiel caller-side sous sursouscription ; `route()` ne reçoit pas `origin_id` et ne possède pas le budget.
- Aucun contrat d'allocation par origine, quota, stratégie de fairness, intégration ou adoption produit n'est défini par cette revue. M02/M06 restent propriétaires de la décision de budget ; toute politique doit être pré-enregistrée et possédée explicitement.
- `execution_authorized=false` reste un champ du pré-enregistrement ; le seul résultat consommé ici est le témoin synthétique. Aucun modèle, données réelles, Oracle, Quant, runtime, scheduler, projet réel, service, credential, coût, permission ou activation.
- D01 reste `PARK`, C2 `STOP/NON_EXECUTED`, N4/N5 `BLOCK`. Aucun changement de `main`, `ETAT.md`, code source, seuil, pré-enregistrement, branche productrice, PR, merge ou rebase.

**Prochaine action :** aucune action M06 supplémentaire sur ce rerun ; attendre la décision propriétaire M02/M06 sur le contrat de budget caller-side. La consolidation d'ETAT appartient au coordinateur.