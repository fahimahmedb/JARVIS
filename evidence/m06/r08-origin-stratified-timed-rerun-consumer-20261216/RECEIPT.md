# M06 — addendum consommateur R08 : rerun horodaté du témoin final intra-origine (16 décembre 2026)

**Disposition :** `PASS_SCOPE_FINAL_WITNESS_BLOB_EXECUTED_IN_NEW_RUN` / `PASS_SCOPE_PRODUCER_TIMESTAMP_CAPTURED` / `UNKNOWN_TRUSTED_HOST_CLOCK_ATTESTATION` / `UNKNOWN_ORIGINAL_RUNNER_CUSTODY` / `PARK_CONTRACT_ADOPTION_AND_PRODUCT_PROMOTION`.

## Identité et pré-enregistrement

- R08 addendum evidence-only : branche `support/r08-origin-stratified-estimand-timed-rerun-20261216`, HEAD `49328c2b25af5b48ff1c0bd5c4534b790e50b178`, parent direct `4cceb268c2cbf30987045c594705ba17b6026ce8`.
- Plan gelé avant exécution : commit `0224f25e8dbfa3747f2ee5e7e27d714e14593c7a` à 04:09:31Z, blob `9b8a4f87c783dc347f32d9e816431ecdfa5dd4f4`.
- Source R08 : `support/r08-origin-stratified-estimand-sampling-design-20261216` @ `9bf305e54ccd05f0f34fd534cce2d9c380aa24c2`.
- Témoin final : `witness.py`, Git blob `342fc0c811fc65cfc89efebf340f9bbeb7a7dd50`, 8 801 octets, SHA-256 `8ea3bdcc5abb191c971c7b12abde513eab842950e06a3baf20a8c986c1014c0c).
- Pré-enregistrement : Git blob `e205d18061d6746c37a8ed56dc226c554bf70bbc`, 2 984 octets, SHA-256 `2a106d8daee1496076f6f2e5f43c07ca32ff5a5c811a61c0c10c8d9cca82073f`.
- Résultat attendu/obtenu : Git blob `ee2ef87267ee6e29adc2586a601fc749929f0d7c`, 6 613 octets, SHA-256 `46d2c911c20d1efe84a2a8c8f064fdea3fdd1ffaf749b35e93f29cf6b66354b9`.
- Le plan précède le run dans l'ascendance Git. Aucun pré-enregistrement, seuil, quota, poids, donnée ou résultat attendu modifié.

## Rerun effectivement consommé

Le terminal producteur rapporte la commande exacte `python3 -I -B -S witness.py`, CPython 3.13.5, Linux 6.18.64 x86_64 / glibc 2.41 :
- début UTC producteur `2026-12-16T04:10:04.922285+00:00` ;
- fin UTC producteur `2026-12-16T04:10:04.965717+00:00` ;
- durée monotone `43 314 721 ns` ;
- exit 0, stderr 0 octet, 12 assertions PASS / 0 échec ;
- hash SHA-256 et Git blob du témoin et du pré-enregistrement identiques avant/après ;
- résultat généré et stdout ont le SHA-256 attendu et le Git blob antérieur exact.

M06 a re-fetché les cinq fichiers du dossier de rerun et les identités Git blob correspondent au reçu/plan. M06 n'a pas relancé le témoin ni les 12 assertions et n'a pas effectué de nouveau calcul scientifique.

## Réconciliation du finding antérieur

- Le finding historique `UNKNOWN_TRUSTED_EXECUTION_TIMESTAMP_AND_RUNNER_CUSTODY` est **partiellement résolu pour CE NOUVEAU PROCESSUS** : le blob final publié a été exécuté dans un nouveau run et son identité a été vérifiée avant/après ; un timestamp UTC producteur et une durée monotone sont enregistrés.
- `UNKNOWN_TRUSTED_HOST_CLOCK_ATTESTATION` reste ouvert : l'horloge de l'hôte n'est attestée par aucune autorité externe. Les heures sont des déclarations du processus producteur, pas des timestamps de confiance.
- `UNKNOWN_ORIGINAL_RUNNER_CUSTODY` reste ouvert : ce nouveau run ne prouve pas rétroactivement les octets exécutés ni l'heure réelle du run historique. Ne pas requalifier le run historique comme s'il avait été horodaté.
- Le résultat scientifique reste identique ; aucun nouveau résultat ou hypothèse n'est revendiqué. La revue arithmétique M06 précédente demeure applicable dans sa portée synthétique.

## Décision et limites

`PASS_SCOPE_FINAL_WITNESS_BLOB_EXECUTED_IN_NEW_RUN` / `PASS_SCOPE_PRODUCER_TIMESTAMP_CAPTURED` / `UNKNOWN_TRUSTED_HOST_CLOCK_ATTESTATION` / `UNKNOWN_ORIGINAL_RUNNER_CUSTODY` / `PARK_CONTRACT_ADOPTION_AND_PRODUCT_PROMOTION`.

Le contre-exemple synthétique demeure : quotas et poids cibles ne suffisent pas si la sélection intra-origine dépend de l'issue. Le rerun ne démontre ni sélection outcome-ordonnée en production, ni indépendance réelle des origines, ni calibration réelle, ni validité d'un autre estimand, ni bénéfice économique. M02/M06 restent propriétaires du contrat de reporting ; aucune politique d'allocation, quota, intégration ou adoption n'est choisie.

Aucun modèle, corpus réel/masqué, holdout réel, Oracle, Quant, runtime produit, scheduler, service, projet réel, credential, permission, coût, code source Astra, main, ETAT, PR, merge, STOP, C2 ou activation touché. C2 reste `STOP/NON_EXECUTED` ; N4/N5 restent `BLOCK`.
