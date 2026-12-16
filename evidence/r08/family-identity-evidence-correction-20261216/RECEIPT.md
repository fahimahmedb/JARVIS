# R08 — Correction documentaire après revue consommatrice M06 : N5 et références cluster

Date : 2026-12-16  
Base exacte : `main@23c222c0f35469c5dc1853d95865d6403aeaaad7`  
Nature : evidence-only ; aucun code produit, protocole gelé, corpus, seuil ou ETAT modifié.

## Disposition

`CORRECT_N5_PRE_REGISTRATION_REPORTING` / `CORRECT_COCHRANE_BIBLIOGRAPHIC_METADATA` / `UNKNOWN_JARVIS_ORIGIN_FAMILY_INDEPENDENCE_AND_CUSTODY` / `BLOCK_CONSUMER_STATUS_FIRST_INTEGRATION` / `PARK_CONTRACT_ADOPTION_SOURCE_INTEGRATION_AND_PROMOTION`.

## Preuves consommées sans rejeu

- Revue consommatrice M06 : branche `m06/r08-independence-family-estimand-consumer-review-20261216`, reçu blob `70d7ae38ab24f307cb63701a07681fe9b1005fbe`, base main `170c29d54241c73bedbe83d45e270c57242baaec`. Aucun des quatre témoins R08 n'a été rejoué par M06.
- Défi d'identité familiale R08 consommé par M06 : `support/r08-family-identity-normalization-challenge-20261216@fffe154dfeac8383e2f82cf1f6aea53679961520`.
- Contrat d'unité statistique R08 : `support/r08-independence-unit-contract-20261216@1abf3d290dcc664e2ae20343e613d706dcd5eb6a`, reçu blob `35e6b87c479cdcbb4773d87de0ea899d38e7cf52`.
- Pondération de l'estimand R08 : `support/r08-cluster-estimand-weighting-counterexample-20261216@d5bd33d50f6d2113392b3e59547e72368db25ec4`.

Les activités physiques des anciens chats restent UNKNOWN ; les commits établissent les artefacts publiés, pas la cessation d'un chat.

## Correction 1 — dérive du N5 pré-enregistré

Le pré-enregistrement définit N5 comme N3 appliqué au couple `(registry_namespace, label)`. Le runner publié applique en réalité N4 avant d'ajouter le namespace (NFKC + casefold + retrait de U+200B). Le score publié N5 `(2 faux négatifs, 1 faux positif)` décrit donc N4+namespace, et non la méthode pré-enregistrée.

La revue de rôle M06 rapporte un spot-check de la méthode pré-enregistrée N3+namespace : `(3 faux négatifs, 1 faux positif)`. Ce résultat n'a pas été reproduit par R08 dans ce lot. Il ne constitue pas une validation par une identité GitHub indépendante : le commentaire transverse #7758556871 précise que les travaux de rôles distincts peuvent provenir du même principal connecté et ne valent ni approbation indépendante d'identité ni review GitHub formelle. Le score `(3,1)` reste donc un résultat rapporté par M06, pas une mesure indépendamment vérifiée.

Décision :
- invalider l'attribution du score publié N5 à la méthode pré-enregistrée ;
- conserver le résultat de code exécuté `6/6` uniquement comme test de la matrice effectivement codée ;
- classer le spot-check N3+namespace `(3,1)` et la conclusion « aucune méthode ne passe » comme constats rapportés par M06, non comme qualification indépendante ; garder `UNKNOWN` pour la performance corrigée tant qu'une reproduction traçable et une revue par identité distincte ne sont pas disponibles ;
- ne pas réécrire rétroactivement le pré-enregistrement ni les reçus historiques ; toute nouvelle matrice doit être pré-enregistrée avant exécution.

## Correction 2 — métadonnées bibliographiques Cochrane

La page officielle du chapitre 23 donne la référence suivante : Higgins JP, Eldridge S, Li T. “Chapter 23: Including variants on randomized trials” (last updated October 2019), dans *Cochrane Handbook for Systematic Reviews of Interventions*, version 6.5, Cochrane, 2024.

Les métadonnées antérieures « version 6.5.1 (2026), mise à jour novembre 2026 » sont incorrectes. La source soutient le principe méthodologique suivant : dans les essais randomisés en grappes, le groupe est l'unité d'allocation ; les observations d'une même grappe peuvent être corrélées ; ignorer cette structure peut produire des intervalles de confiance artificiellement étroits et des valeurs P artificiellement petites. Cela ne démontre pas que des données JARVIS sont effectivement clusterisées.

Références BMJ vérifiées :
- McKenzie et al., CONSORT extension for cluster randomised crossover trials, *BMJ* 2025;388:e080472, publiée le 6 janvier 2025. Son périmètre est le reporting des essais croisés randomisés en grappes.
- Kahan et al., CRT-Estimands Framework, *BMJ* 2026;393:e089050, publiée le 21 mai 2026. Ce cadre concerne les essais randomisés en grappes et explicite notamment les pondérations individu/cluster et les résumés marginaux/propres aux grappes.

Ces deux articles sont des analogies méthodologiques utiles, pas des contrats universels pour JARVIS et pas une preuve d'identité ou d'indépendance des origines.

## Séparation des trois concepts à préserver

1. `origin_id` : unité d'échantillonnage, d'allocation ou de dépendance uniquement si la lignée canonique, la custody et l'indépendance sont attestées par une source de provenance fiable. Un identifiant distinct ou un booléen appelant ne suffit pas.
2. `family_ref` : groupe de transfert/généralisation. L'unicité des familles est pertinente pour une revendication de transfert hors famille ; elle ne prouve pas l'indépendance statistique.
3. `estimand` : population cible, endpoint, résumé populationnel, pondération tâche/individu versus origine/cluster et choix marginal versus spécifique au cluster.

Si la provenance, la custody, l'indépendance ou l'estimand manquent, garder le verdict `UNKNOWN` et ne pas interpréter une valeur P comme preuve d'indépendance ou de transfert. Le consommateur doit traiter `status=VETO` avant tout nombre ; la suppression de P côté producteur est une défense en profondeur, pas un remplacement du contrôle status-first.

## Autorité, limites et prochaine consommation

- M02 conserve la propriété du contrat statistique/TI et du comportement consommateur status-first.
- M03/M04 conservent la propriété des sources d'identité et de provenance selon leurs composants.
- M06 conserve la revue consommatrice distincte de rôle ; aucune indépendance d'identité ni review formelle n'est démontrée.
- R08 fournit une correction de preuve et une recherche appliquée ; R08 ne s'auto-approuve pas, n'intègre pas et ne promeut pas ses candidats.

Aucun corpus réel ou masqué, modèle, runtime, réseau d'inférence, Oracle, Quant, projet réel, credential, service, permission, coût, activation ou STOP n'a été consulté/modifié. C2 reste `STOP / NON_EXECUTED` ; N4/N5 restent `BLOCK`. Aucun test R08 n'a été rejoué dans ce lot ; aucun seuil, pré-enregistrement ou source produit n'a été modifié. Aucune review formelle par une identité GitHub distincte n'est revendiquée.

**Prochaine action propriétaire :** M02/M03 publient le contrat gelé couvrant les trois axes et le contrôle consommateur status-first ; M06 consomme ce seul artefact. R08 attend cette consommation sans reprendre la propriété de ces contrats.
