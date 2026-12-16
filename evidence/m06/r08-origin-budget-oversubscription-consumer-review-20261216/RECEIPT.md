# M06 — revue consommateur R08 : sursouscription du budget par origine

Date : 2026-12-16

Disposition : PASS_SCOPE_M06_SYNTHETIC_CALLER_LEDGER_OVERSUBSCRIPTION_REVIEW / FINDING_ORDER_DEPENDENT_ORIGIN_ALLOCATION_UNDER_OVERSUBSCRIPTION / UNKNOWN_EXECUTION_TIMESTAMP / PARK_ORIGIN_AWARE_BUDGET_CONTRACT_AND_PRODUCT_ADOPTION

## Sujet et continuité

Consommation du diagnostic R08 post-revue qui répond au gap identifié par la revue M06 de origin-calibration : le H2 précédent ne couvrait que 500 candidats éligibles pour un budget de 500 et ne démontrait aucune invariance sous sursouscription ou compétition entre origines.

- Revue M06 antérieure : branche m06/r08-origin-calibration-consumer-review-20261216, reçu blob 79af41dcf906b8a8798da78d9f82cd8ce4b29146.
- Réparation d'intégrité déjà consommée séparément : branche m06/r08-origin-calibration-integrity-recheck-20261216, reçu blob 5591789fc3d43403a8b04ac925ea6506a54b0d2a.
- Nouveau sujet exact : support/r08-origin-budget-oversubscription-20261216, HEAD 69bed4e63b00a8c1070e509c1ab4588b3906faa8.
- Pas de branche M06 existante pour ce lot au contrôle. Cela ne prouve pas l'inactivité de l'ancien chat ; son activité reste UNKNOWN.

## Identités et fraîcheur

- Main JARVIS au début de la revue : 145d75fae0bf186dba8513878f3a77cf1e903da2.
- ETAT.md à ce main : blob e7b4d2e5138abc53c6dc7f12782d305ffbc0c684. Aucun changement ETAT par M06.
- Base de la branche R08 : main 48448db134cca242f1c8eb8b6dad60fd7e4c15f9.
- Comparaison R08/current main : 8 ahead / 8 behind, merge-base 48448db134cca242f1c8eb8b6dad60fd7e4c15f9 ; les huit chemins divergents sont exclusivement sous evidence/r08/origin-budget-oversubscription-20261216/. Aucun rebase, merge ou intégration.

Chaîne Git observée pour le diagnostic :
-  e04d8294d15b3eec1b65049629eea9742595a387 — pré-enregistrement Markdown, 2026-12-16T01:36:35Z.
-  271b3a8d897de072cd26f82be2322704a1380516 — pré-enregistrement JSON, 01:36:44Z, parent e04d829.
-  1eb3af779881f2e85ce21fe62f37482b41d2ba19 — pins source, 01:39:47Z, parent 271b3a.
-  424dc217ce7361f27223fadf09b1b7e85122e9f7 — témoin, 01:40:04Z, parent 1eb3af.
-  5fd769416f609478092ea6ebc13413327732f7b5 — résultats, 01:40:17Z, parent 424dc2.
-  32ea7d732eb64727e6cb1c8f26702d7afd192dff — terminal, 01:40:44Z, parent 5fd769.
-  0a66a9fcadc7667b0247fc864e7015ee79bfa37b — reçu, 01:40:54Z, parent 32ea7d.
-  69bed4e63b00a8c1070e509c1ab4588b3906faa8 — manifeste SHA256, 01:40:59Z, parent 0a66a9.

Le pré-enregistrement est donc commité avant la publication des fragments, résultats et terminal. Le terminal ne contient toutefois aucun horodatage d'exécution : la chronologie exacte de l'exécution par rapport au commit de pré-enregistrement reste UNKNOWN ; l'ordre Git des artefacts ne suffit pas à dater le processus.

## Réconciliation indépendante M06

Sources épinglées au snapshot 44661d5efa3892cd41492a4eeab87c9da9242ea4 :
- reasoning.py, blob 01077c32daca298831cd6ad26a8d795e6fe630c6 :
  - fits, lignes 128–136 ;
  - route, lignes 139–187.
- strategy.py, blob 37b5a6e3e5b631ede7cb9b7160a07f8571165e9e :
  - require/natural/label, lignes 8–18.

Comparaison byte-for-byte effectuée par M06 entre les chaînes exécutées par witness.py et les plages des fichiers source exacts à ce snapshot : les trois fragments correspondent exactement. Le témoin vérifie en outre le blob Git et le SHA-256 du JSON préenregistré, ainsi que les SHA-256 des fragments contre les valeurs gelées. Le témoin exécute les fragments dans un namespace synthétique ; il ne charge pas le package complet ni un runtime produit.

Aucun rejeu de witness.py par M06. Le terminal R08 rapporte CPython 3.13.5, commande python -I -B -S witness.py, exit 0, stderr vide, 10 groupes réussis, 0 échec. M06 a effectué uniquement un contrôle arithmétique indépendant des résultats.

## Résultat et calcul indépendant

Fixture gelée : 600 candidats uniques, 540 origine A (486 corrects, 54 erreurs), 60 origine B (30 corrects, 30 erreurs), coût EXPLORE (1,1,1), budget global (500,500,500), réserve nulle. Le caller décrémente le solde uniquement après EXPLORE.

| Ordre | EXPLORE A | EXPLORE B | BLOCK A | BLOCK B | Erreurs sélectionnées | Risque sélectionné |
|---|---:|---:|---:|---:|---:|---:|
| A_FIRST | 500 | 0 | 40 | 60 | 50 | 0,100 |
| B_FIRST | 440 | 60 | 100 | 0 | 74 | 0,148 |
| INTERLEAVED_9A_1B | 450 | 50 | 90 | 10 | 70 | 0,140 |

Dans chaque ordre : 500 éléments sélectionnés, dépense (500,500,500), reste (0,0,0). Le pool complet a 84 erreurs sur 600, soit 0,140 ; risque par origine A=0,100 et B=0,500.

Le calcul M06 indépendant reproduit les trois risques et la conservation du budget. Pour ce jeu fixe, les trois permutations du même ensemble produisent des allocations par origine et des risques sélectionnés différents. H0 (invariance sous sursouscription) est réfutée dans cette fixture ; H1 (dépendance à l'ordre du ledger global caller-side) est soutenue dans cette fixture.

## Challenge et portée

- Ce n'est pas un défaut interne démontré de route() : la fonction ne reçoit pas origin_id et ne possède pas le ledger. La dépendance observée vient du caller qui transmet le solde courant et décrémente après chaque EXPLORE.
- Le contre-exemple est borné à trois permutations déterministes d'une fixture synthétique. Il ne démontre ni distribution générale des effets d'ordre, ni équité, ni fairness, ni calibration réelle, ni gain économique.
- Les risques sont des fractions d'erreurs construites ; p=0,8 et les seuils sont des paramètres synthétiques, pas une calibration de modèle.
- Le témoin embarque les fragments, mais M06 a vérifié leur identité exacte avec les sources épinglées. Le manifeste SHA256 complet n'a pas été recalculé par M06 ; ces entrées restent producteur-déclarées au-delà des contrôles de pins et de l'identité des fragments.
- Aucun caller produit, scheduler, modèle, corpus réel, holdout, Oracle, Quant, runtime, service, projet réel ou exploration réelle n'a été exécuté. Aucun transfert de compétence, acquisition de skill ou non-régression I7.g/I7.h n'est démontré.

## Décision M06

PASS_SCOPE_M06_SYNTHETIC_CALLER_LEDGER_OVERSUBSCRIPTION_REVIEW : accepter le constat étroit de dépendance à l'ordre sous budget global caller-side pour cette fixture. Ne pas généraliser l'ancien H2 au-delà du cas non sursouscrit.

Pour toute future qualification M06/F29/R8 qui utilise un budget global, exiger que le propriétaire du budget soit explicite et que l'ordre ou la stratification par origine soit préenregistré et rapporté. Cette revue ne crée aucun quota, ne recommande aucune politique d'allocation et ne modifie aucun seuil ni code source.

PARK_ORIGIN_AWARE_BUDGET_CONTRACT_AND_PRODUCT_ADOPTION : aucune intégration ou adoption produit. D01 reste PARK ; C2 reste STOP/NON_EXECUTED ; N4/N5 restent BLOCK. Aucune permission, ressource, dépense, activation ou admission modifiée.
