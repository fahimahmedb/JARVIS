# R08 — plan de rerun horodaté et custody du témoin final

Date : 2026-12-16  
Statut : PLAN GELÉ AVANT EXÉCUTION — evidence-only, DEV synthétique.

## Motif

La consommation M06 du design intra-origine conclut :
- `PASS_SCOPE_M06_SYNTHETIC_WITHIN_ORIGIN_ESTIMAND_ARITHMETIC_RECHECK` ;
- `UNKNOWN_TRUSTED_EXECUTION_TIMESTAMP_AND_RUNNER_CUSTODY` ;
- `PARK_CONTRACT_ADOPTION_AND_PRODUCT_PROMOTION`.

Le terminal historique ne lie ni l'heure d'exécution ni le hash du runner. Le premier blob du témoin diffère du blob final par une ligne vide. Le présent lot exécute une seule fois le blob final publié afin d'établir la custody de CE nouveau run et de consigner son horodatage producteur.

## Identités gelées

- Branche source : `support/r08-origin-stratified-estimand-sampling-design-20261216`.
- HEAD source : `9bf305e54ccd05f0f34fd534cce2d9c380aa24c2`.
- Témoin final : `evidence/r08/origin-stratified-estimand-sampling-design-20261216/witness.py`, Git blob `342fc0c811fc65cfc89efebf340f9bbeb7a7dd50`, SHA-256 attendu `8ea3bdcc5abb191c971c7b12abde513eab842950e06a3baf20a8c986c1014c0c`.
- Pré-enregistrement JSON : Git blob `e205d18061d6746c37a8ed56dc226c554bf70bbc`, SHA-256 attendu `2a106d8daee1496076f6f2e5f43c07ca32ff5a5c811a61c0c10c8d9cca82073f`.
- Résultats antérieurs attendus : Git blob `ee2ef87267ee6e29adc2586a601fc749929f0d7c`, SHA-256 attendu `46d2c911c20d1efe84a2a8c8f064fdea3fdd1ffaf749b35e93f29cf6b66354b9`.

## Procédure gelée

1. Copier sans modification les octets exacts du témoin final et du JSON préenregistré dans un scratch isolé.
2. Avant exécution, recalculer SHA-256 et Git blob SHA-1 des deux fichiers ; tout écart arrête le lot.
3. Exécuter exactement `python3 -I -B -S witness.py` sous CPython 3.13.5.
4. Capturer l'heure UTC producteur, le compteur monotone, la commande, la version Python, le code de sortie et stderr.
5. Après exécution, recalculer les SHA-256/Git blobs du témoin et du pré-enregistrement ; ils doivent être inchangés.
6. Recalculer le SHA-256 du `RESULTS.json` généré ; il doit être identique au résultat déjà commité. Les 12 assertions embarquées doivent réussir.
7. Conserver le terminal et les empreintes dans ce dossier d'addendum, sans modifier les artefacts historiques.

## Critères d'arrêt et décision

- PASS custody du nouveau run uniquement si le hash du fichier exécuté est exactement celui du blob final épinglé, le hash pré-enregistrement concorde, le code de sortie vaut 0, les 12 assertions réussissent et le résultat généré est octet pour octet identique au résultat antérieur.
- FAIL si un hash dérive, si un test échoue, si le résultat diffère ou si une source/critère a été modifié.
- UNKNOWN si le runtime, l'heure ou l'identité des octets ne peuvent être établis.

Aucun changement des données, du pré-enregistrement, des critères, des quotas, des poids, du code Astra ou des résultats attendus. Aucun modèle, corpus réel/masqué, Oracle, Quant, runtime produit, scheduler, service, projet réel, credential, permission, dépense, STOP, C2, activation, merge ou promotion. Le timestamp produit par l'hôte sera déclaré comme tel ; aucune attestation externe de l'horloge n'est présumée.

## Frontière

Ce rerun peut fermer la custody du témoin final pour le nouveau processus et documenter un timestamp producteur. Il ne prouve pas une horloge de confiance, l'indépendance réelle des origines, un ordre de sélection en production, une calibration réelle, une intégration ou une adoption. M06 reste le consommateur distinct ; M02/M06 restent propriétaires du contrat statistique et du reporting.
