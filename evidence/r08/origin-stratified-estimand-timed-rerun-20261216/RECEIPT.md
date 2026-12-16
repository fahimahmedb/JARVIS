# R08 — rerun horodaté du témoin final intra-origine

Date : 2026-12-16  
Disposition : `PASS_SCOPE_FINAL_WITNESS_BLOB_EXECUTED_IN_NEW_RUN` / `PASS_SCOPE_PRODUCER_TIMESTAMP_CAPTURED` / `UNKNOWN_TRUSTED_HOST_CLOCK_ATTESTATION` / `UNKNOWN_ORIGINAL_RUNNER_CUSTODY` / `PARK_CONTRACT_ADOPTION_AND_PRODUCT_PROMOTION`.

## Motif et périmètre

La revue consommatrice M06 du design R08 intra-origine a accepté le recalcul arithmétique synthétique, mais a conservé `UNKNOWN_TRUSTED_EXECUTION_TIMESTAMP_AND_RUNNER_CUSTODY`. Le terminal initial ne hashait pas le runner exécuté ; le premier blob du témoin différait du blob final par une ligne vide.

Ce lot ne rejoue pas un effet partagé et ne remplace pas l'expérience historique. Il exécute une seule fois le blob final publié dans un scratch local isolé, pour établir la custody du **nouveau processus** et enregistrer son horodatage producteur. Les données, le pré-enregistrement, les critères et les résultats attendus sont inchangés.

## Pré-enregistrement et identité des sources

- Plan de rerun commité avant exécution : `0224f25e8dbfa3747f2ee5e7e27d714e14593c7a` à `2026-12-16T04:09:31Z`, blob `9b8a4f87c783dc347f32d9e816431ecdfa5dd4f4`.
- Branche source R08 : `support/r08-origin-stratified-estimand-sampling-design-20261216` @ `9bf305e54ccd05f0f34fd534cce2d9c380aa24c2`.
- Témoin final exact : `witness.py`, Git blob `342fc0c811fc65cfc89efebf340f9bbeb7a7dd50`, 8 801 octets, SHA-256 `8ea3bdcc5abb191c971c7b12abde513eab842950e06a3baf20a8c986c1014c0c` avant et après.
- Pré-enregistrement exact : `PRE_REGISTERED.json`, Git blob `e205d18061d6746c37a8ed56dc226c554bf70bbc`, 2 984 octets, SHA-256 `2a106d8daee1496076f6f2e5f43c07ca32ff5a5c811a61c0c10c8d9cca82073f` avant et après. Son statut historique `PRE_REGISTERED_NOT_RUN` n'a pas été modifié.
- Résultat attendu et obtenu : `RESULTS.json`, Git blob `ee2ef87267ee6e29adc2586a601fc749929f0d7c`, 6 613 octets, SHA-256 `46d2c911c20d1efe84a2a8c8f064fdea3fdd1ffaf749b35e93f29cf6b66354b9`.

## Exécution réellement effectuée

Le plan gelé a été commité avant le démarrage du processus. Dans un scratch local isolé, commande exacte du témoin : `python3 -I -B -S witness.py`.

- Interpréteur : CPython `3.13.5`, `/opt/pyvenv/bin/python3`.
- Plateforme : Linux `6.18.64`, x86_64, glibc `2.41`.
- Début UTC producteur : `2026-12-16T04:10:04.922285+00:00`.
- Fin UTC producteur : `2026-12-16T04:10:04.965717+00:00`.
- Durée monotone mesurée : `43 314 721 ns`.
- Code de sortie `0`, stderr `0` octet.
- **12 assertions PASS, 0 échec.**
- SHA-256/Git blob du témoin et du pré-enregistrement identiques avant/après.
- Le `RESULTS.json` généré et stdout ont tous deux le SHA-256 attendu `46d2c911c20d1efe84a2a8c8f064fdea3fdd1ffaf749b35e93f29cf6b66354b9`, identique au blob de résultat antérieur.

Le terminal complet et les pins sont dans ce dossier. Le run n'a utilisé que le pré-enregistrement JSON et la bibliothèque standard ; aucune donnée réelle, source produit, API, modèle, réseau, Oracle ou Quant.

## Réconciliation et décision

- `PASS_SCOPE_FINAL_WITNESS_BLOB_EXECUTED_IN_NEW_RUN` : le processus de ce rerun a exécuté les octets du blob final R08 exactement épinglé ; leur identité est vérifiée avant et après.
- `PASS_SCOPE_PRODUCER_TIMESTAMP_CAPTURED` : heures UTC et durée monotone ont été enregistrées par le processus producteur.
- `UNKNOWN_TRUSTED_HOST_CLOCK_ATTESTATION` : l'horloge locale n'est pas attestée par une autorité externe. Ne pas appeler ce timestamp « trusted ».
- `UNKNOWN_ORIGINAL_RUNNER_CUSTODY` : ce nouveau run ne prouve pas rétroactivement quels octets le processus historique a exécutés ni son heure réelle. Le finding M06 historique reste à consommer/requalifier par M06.
- Les 12 résultats sont identiques ; aucun critère, quota, poids, pré-enregistrement, donnée ou résultat scientifique n'a été changé. Aucun calcul statistique nouveau n'est revendiqué.

## Limites, autorités et prochaine consommation

Le résultat demeure un contre-exemple synthétique fini : quotas et poids cibles ne suffisent pas si la sélection intra-origine dépend de l'issue. Ce rerun ne démontre ni sélection outcome-ordonnée en production, ni indépendance réelle des origines, ni calibration réelle, ni validité d'un estimand différent, ni bénéfice économique.

M06 est le consommateur distinct de cette preuve de custody. M02/M06 restent propriétaires du contrat de rapport (population, unité, endpoint, poids cible, quotas, mécanisme et probabilités d'inclusion intra-origine). Aucune politique d'allocation, quota, intégration ou adoption n'est choisie par R08.

Aucun code Astra, `main`, `ETAT.md`, pré-enregistrement historique, seuil, corpus, modèle, runtime produit, Oracle, Quant, service, projet réel, credential, permission, dépense, STOP, C2, activation, PR, merge ou promotion modifié. C2 reste `STOP/NON_EXECUTED` ; N4/N5 restent `BLOCK`.
