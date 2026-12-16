# R08 — reçu : biais intra-origine malgré quotas stratifiés

Date : 2026-12-16  
Verdict : `PASS_SCOPE_WITHIN_ORIGIN_ORDER_CAN_BIAS_STRATIFIED_ESTIMAND` / `PARK_POLICY_SELECTION_AND_PRODUCT_ADOPTION`.

## Identité et pré-enregistrement

- Branche support R08 : `support/r08-origin-stratified-estimand-sampling-design-20261216`.
- Base exacte : `main` `23c222c0f35469c5dc1853d95865d6403aeaaad7` ; `ETAT.md` blob `2afbb5b463d91fa7fdb0546790891c7b36bc1294`.
- Pré-enregistrement commité avant exécution : Markdown commit `4a4a85de3836a164d9ca64b3d7c255a9c694c225`, blob `83af771f821c2c3105417f81068f8df124ed0fe7` ; JSON commit `db0c5f1f89c9310a62ac7e15f508d9bc7b7dff28`, blob `e205d18061d6746c37a8ed56dc226c554bf70bbc`, SHA-256 `2a106d8daee1496076f6f2e5f43c07ca32ff5a5c811a61c0c10c8d9cca82073f`.
- Entrées réutilisées sans rejeu : R08 `origin-budget-oversubscription` `RESULTS.json` blob `6f039086b6bb6d2651c8ad0ba1920dcbcc1a4968`, reçu blob `5b7bad8cc717c4a7d983d1de912f4da54e95f197` ; revue M06 blob `c103a520eadb50a334acb5f8cdc79ae81475c6aa`. Cette revue conserve `UNKNOWN_EXECUTION_TIMESTAMP` sur le lot précédent ; le présent lot ne corrige pas cette inconnue.
- Runner exact exécuté et publié : `witness.py` blob `342fc0c811fc65cfc89efebf340f9bbeb7a7dd50`, SHA-256 `8ea3bdcc5abb191c971c7b12abde513eab842950e06a3baf20a8c986c1014c0c`. Le premier blob runner publié `a7bbb80e1a7f97f3739253077b2c1bb33bda80ba` a été remplacé par les octets exacts du fichier local exécuté ; le blob final concorde. Aucun rejeu n'a été effectué pendant cette correction de publication.
- Résultats générés par ce run : `RESULTS.json` blob `ee2ef87267ee6e29adc2586a601fc749929f0d7c`, SHA-256 `46d2c911c20d1efe84a2a8c8f064fdea3fdd1ffaf749b35e93f29cf6b66354b9`.
- Métadonnées de terminal : `terminal.log` blob `f5d6d58851c90f64ba5153322aa0a5c718236ff0`, SHA-256 `2b072909f73ac0603699a182401a82bb6bbbd2546acbbcc307bc3b89ab239683`. Il s'agit du relevé de commande/état de sortie, pas d'une capture brute octet par octet du terminal ; `RESULTS.json` contient la sortie JSON persistée par le runner.

## Exécution réellement effectuée

Commande : `python3 -I -B -S witness.py`  
Interpréteur : CPython `3.13.5` ; Linux `6.18.64` x86_64.  
Résultat : exit `0`, aucune erreur rapportée, **12 groupes de test réussis, 0 échec**. Calculs exacts par `Fraction` et combinatoire entière ; aucun Monte Carlo, aucun appel modèle ou exploration réelle.

## Résultat discriminant

Population finie reprise du reçu R08 source : A `N=540`, `54` erreurs (10 %) ; B `N=60`, `30` erreurs (50 %) ; total `84/600 = 14 %`. Estimand cible gelé : risque individuel pondéré par les poids de population `W_A=90 %`, `W_B=10 %`. Budget fixé : 500 observations.

- Même quota proportionnel `450 A / 50 B`, même poids cible, même population : ordre B alterné `25` erreurs dans le préfixe donne `14,0 %` ; permutation des mêmes résultats B avec les erreurs en tête donne `30` erreurs et `15,0 %`. Écart exact : `1/100` (1 point). H0 est réfutée dans cette fixture ; H1 est soutenue.
- B recensé (`440 A / 60 B`) : poids d'allocation `88/12`, poids cible `90/10`. Estimation brute `74/500 = 14,8 %` ; estimation pondérée cible `14,0 %`, écart `1/125` (0,8 point).
- A seul (`500 A / 0 B`) : valeur brute `10 %`, mais estimation de l'estimand global `UNKNOWN_NO_B_COVERAGE`.
- Référence SRS stratifiée sans remise (`450 A / 50 B`) : espérance exacte de l'estimateur pondéré `14 %` ; variance finie `28243/795025000`, erreur-type `0,005960257464` (environ 0,596 point). Sous ce plan SRS, la probabilité d'inclure les 30 erreurs B dans l'échantillon de 50 est exactement `805/2020042`, soit `0,000398506566` (environ 0,03985 %).

## Challenge et limites

- Le préfixe B trié par résultat est un contre-exemple adversarial volontaire, pas une preuve que le caller JARVIS trie actuellement ses observations par résultat.
- Le calcul SRS donne une espérance et une variance théoriques ; aucun tirage aléatoire n'a été effectué. Une randomisation connue n'élimine pas l'incertitude d'échantillonnage.
- Le diagnostic ne prouve ni biais en production, ni calibration réelle, ni équité générale, ni gain économique. Les poids sont ceux d'un estimand individuel fini précis, pas une règle universelle.
- La revue indépendante M06 de ce nouveau lot reste à faire ; R08 ne s'auto-qualifie pas et ne décide aucune adoption.
- Activité physique de l'ancien chat R08 : `UNKNOWN`. Ce lot est sur une branche distincte, sans effet partagé ; aucune cessation exclusive n'est revendiquée.

## Décision et point de consommation

Constat limité : préenregistrer le propriétaire du budget, l'ordre ou les quotas par origine et les poids cibles ne suffit pas si le mécanisme de sélection intra-origine est inconnu ou dépend de l'issue. Proposition minimale à M02/M06 : rapporter séparément l'estimand/poids cible, les quotas d'allocation et le mécanisme/probabilités d'inclusion intra-origine ; donner les résultats bruts et pondérés avec leur incertitude ; couverture nulle d'une strate cible => `UNKNOWN`.

Aucune politique d'allocation ou quota n'est choisi. Aucun schéma produit, registre, file, architecture, mémoire, code Astra, seuil, corpus, `main`, `ETAT.md`, PR, permission, dépense, modèle, runtime, Oracle, Quant, service, projet réel, activation ou STOP modifié. C2 reste `STOP/NON_EXECUTED` ; N4/N5 restent `BLOCK`. Prochain consommateur : M02/M06 pour décision sur le contrat de rapport et revue distincte ; intégration/adoption restent PARK.
