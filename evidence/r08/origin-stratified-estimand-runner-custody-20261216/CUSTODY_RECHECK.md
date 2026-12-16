# R08 — recheck de custody du runner final (16 décembre 2026)

**Verdict :** `PASS_SCOPE_EXACT_FINAL_RUNNER_REPRODUCTION` / `RUNNER_CUSTODY_VERIFIED_FOR_THIS_REPRODUCTION` / `UNKNOWN_TRUSTED_EXTERNAL_TIMESTAMP` / `PARK_CONTRACT_ADOPTION_AND_PRODUCT_PROMOTION`.

## Motif et périmètre

La revue M06 consolidée `m06/r08-origin-stratified-estimand-sampling-consumer-review-20261216` @ `78e0482cdb99b6b4da1a380da0898991ee503640`, reçu blob `1b14a3e7197e4c69b6684c5cd48b5939337992c8`, conserve `UNKNOWN_RUNNER_CUSTODY` et `UNKNOWN_EXECUTION_TIMESTAMP` : le terminal d'origine ne hashait pas le runner exécuté, et le premier blob du témoin différait du blob final par une ligne vide.

Ce lot répond uniquement au défaut matériel de custody en reproduisant une fois le fichier final exact dans un scratch isolé. Il ne modifie aucun critère, ne relance aucun modèle et ne constitue pas une nouvelle expérience statistique.

## Sources exactes

- Dépôt : `fahimahmedb/JARVIS`.
- Branche R08 source : `support/r08-origin-stratified-estimand-sampling-design-20261216`.
- HEAD source : `9bf305e54ccd05f0f34fd534cce2d9c380aa24c2`.
- `witness.py` Git blob : `342fc0c811fc65cfc89efebf340f9bbeb7a7dd50` ; SHA-256 : `8ea3bdcc5abb191c971c7b12abde513eab842950e06a3baf20a8c986c1014c0c`.
- `PRE_REGISTERED.json` Git blob : `e205d18061d6746c37a8ed56dc226c554bf70bbc` ; SHA-256 : `2a106d8daee1496076f6f2e5f43c07ca32ff5a5c811a61c0c10c8d9cca82073f`.
- Résultat attendu/persisté : `RESULTS.json` Git blob `ee2ef87267ee6e29adc2586a601fc749929f0d7c` ; SHA-256 `46d2c911c20d1efe84a2a8c8f064fdea3fdd1ffaf749b35e93f29cf6b66354b9`.
- Reçu R08 source : blob `3f2c986c91628e9315a8072f1f99585f7425be25`.

## Exécution réellement effectuée

Scratch local : `/tmp/r08-origin-stratified-custody.hTUw2Y` (permissions privées `0700`). Les octets de `PRE_REGISTERED.json` et `witness.py` ont été récupérés depuis les blobs épinglés ; leurs Git blob SHA-1 et SHA-256 ont été vérifiés avant l'exécution.

Commande exacte : `python3 -I -B -S witness.py`.

- Interpréteur : Python 3.13.5 ; Linux 6.18.64 x86_64.
- Heure lue sur l'horloge locale du conteneur : début `2026-12-16T04:10:14Z`, fin `2026-12-16T04:10:14Z`.
- Code de sortie : `0` ; stderr : `0` octet.
- Assertions : `12` passées, `0` échouée.
- Git blob et SHA-256 du runner avant/après : identiques (`342fc0c...` / `8ea3bdcc...`).
- Git blob et SHA-256 de `RESULTS.json` généré : identiques aux valeurs publiées (`ee2ef872...` / `46d2c911...`).
- stdout et `RESULTS.json` : égalité octet par octet ; même SHA-256 `46d2c911...`.

Le journal `custody-terminal.log` contient les valeurs complètes observées.

## Interprétation et limites

- **Custody du nouveau rejeu :** vérifiée pour cette reproduction précise ; le fichier final publié a bien été celui exécuté et il est resté inchangé avant/après.
- **Run historique :** cette reproduction ne prouve pas rétroactivement si le processus initial a exécuté le premier ou le dernier blob. L'heure exacte et la custody du run historique restent `UNKNOWN`.
- **Temps :** l'heure notée vient de l'horloge locale du conteneur ; aucune attestation tierce ou horloge indépendante n'est disponible. `UNKNOWN_TRUSTED_EXTERNAL_TIMESTAMP` reste donc ouvert.
- **Nature du test :** calcul exact sur population finie synthétique ; aucun tirage aléatoire/Monte Carlo, modèle, inférence, corpus réel, holdout réel/masqué, code Astra, Oracle, Quant, runtime, scheduler, service ou projet réel.
- Le pré-enregistrement conserve `execution_authorized=false`, `promotion=false` et `PRE_REGISTERED_NOT_RUN` comme état gelé initial ; aucun droit d'exécution modèle ou de promotion n'est créé.
- Aucun critère, seuil, poids, allocation, politique, code produit, `main`, `ETAT.md`, PR, permission, coût ou STOP n'a été modifié. C2 reste `STOP/NON_EXECUTED`, N4/N5 `BLOCK`.

## Prochaine consommation

M06 peut consommer ce reçu comme preuve de custody **du nouveau rejeu uniquement** et mettre à jour le statut sans rejouer le test. Le timestamp historique reste `UNKNOWN`. M02/M06 conservent la propriété du contrat d'échantillonnage et de toute adoption ; aucune intégration ou promotion n'est demandée à R08.
