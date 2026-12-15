# M02 — contrôle arithmétique ciblé des propositions statistiques N4/N5

Date : 2026-12-15  
Statut : `PASS_SCOPE_M02_STATISTICAL_ARITHMETIC_ONLY` ; puissance réelle, oracle validity et QA indépendante restent `UNKNOWN`.  
Main observé avant publication : `4e85a1fd85bf7042822e48963eedd6360245da7c`.  
Sujet exact : PR #5 DRAFT, auteur `bff2ee0cd8ada57276f949162111e1b838d908d3`.

## Sources primaires consultées

- PR #5, `docs/oracle/M02_INTELLIGENCE_CAMPAGNE.md`, blob `4ae4234fcc89dfae7b25ed1ebfc33a3e98b25f10`, 131 lignes.
- PR #5, `docs/oracle/M02_INTELLIGENCE_DEV.md`, blob `808b9f3e527cdcba384aad5c710065154d6b622e`.
- PR #5, `docs/oracle/M02_INTELLIGENCE_RECHERCHE.md`, blob `bccf263504a01738bebd05af8eaab4ca8b6f0924`.
- Revue consommateur M06 de PR #90, review `6352747626` : la cohorte F7-N4/F7-N5 doit avoir ses propres effectifs/puissance et ses propres références ; le minimum de 72 missions intra-famille ne vaut pas automatiquement pour F7.

PR #5 était ouverte et DRAFT au contrôle. Cette revue ne modifie aucun de ses fichiers ni aucune autre PR M02.

## Calculs exécutés

### 1. Borne inférieure Wilson à 95 %

Formule bilatérale standard, (z=1.959963984540054). Résultats calculés indépendamment :

| Cas | Proportion observée | Borne inférieure Wilson |
|---|---:|---:|
| 55/60 | 91,667 % | 81,931 % |
| 54/60 | 90,000 % | 79,851 % |
| 65/72 | 90,278 % | 81,265 % |
| 64/72 | 88,889 % | 79,577 % |

**Résultat :** les minima cités dans PR #5 (55/60 et 65/72 pour que la borne inférieure dépasse 80 %) sont arithmétiquement corrects.

### 2. Borne exacte Clopper–Pearson en absence de discordance

Pour zéro événement sur (n), la borne supérieure unilatérale à 97,5 % est (1-0.025^{1/n}). Elle vaut :

| n | Borne supérieure |
|---:|---:|
| 60 | 5,963 % |
| 72 | 4,994 % |
| 182 | 2,006 % |
| 183 | 1,996 % |
| 184 | 1,985 % |

**Résultat :** les ordres de grandeur annoncés dans PR #5 sont corrects : 72 donne environ 4,994 % ; 183 est le premier effectif dont la borne tombe sous 2 % dans le cas zéro discordance. Le calcul à 60 donne environ 5,963 %.

La construction (L_{CP}(p_{10};97.5\%)-U_{CP}(p_{01};97.5\%)) est une borne inférieure conservative par Bonferroni pour une différence appariée de taux de réussite, si les unités sont des missions indépendantes et si (p_{10}), (p_{01}) sont les deux proportions de discordance définies dans le document. Ce contrôle arithmétique ne remplace pas une validation statistique indépendante du plan complet.

## Limites matérielles et conditions de validité

1. **72 n'est pas un effectif universel N4/N5.** Dans le texte, il correspond à 6 familles × 12 missions. La F7 proposée par PR #90 est un holdout familial distinct ; son effectif, sa puissance, ses références et ses critères doivent être pré-enregistrés séparément. La revue M06 de PR #90 l'a déjà signalé. Aucun effectif F7 n'est inféré ici.
2. **183 suppose zéro discordance.** Ce n'est pas une puissance garantie. Dès que des discordances apparaissent, que la marge ou l'alpha change, ou que les comparaisons multiples sont prises en compte, il faut recalculer l'effectif avant observation. Le document PR #5 précise déjà que 183 est avant correction multiple.
3. **Les seeds ne sont pas des missions indépendantes.** Le texte fixe l'unité statistique à la mission/cluster et les répétitions au sein de cette unité. Il faut conserver cette règle dans l'analyse ; ne pas multiplier n par trois parce que trois seeds sont exécutés.
4. **Référence humaine et évaluateurs : séparation non démontrée.** PR #5 demande trois baselines humaines qualifiées par mission, deux reviewers aveugles et un tiers d'adjudication en cas de désaccord, mais le texte ne dit pas explicitement si les personnes qui produisent les baselines peuvent aussi noter les sorties ou arbitrer. QA devrait pré-enregistrer l'absence de chevauchement entre ces fonctions, ou justifier explicitement toute exception, afin d'éviter une référence auto-évaluée.
5. **Les seuils restent proposés.** Le texte qualifie ses seuils de prospectifs et à valider indépendamment. Aucun seuil n'est gelé par ce contrôle et aucune qualification N4/N5 n'en découle.

## Décision

- `NO_CHANGE_REQUIRED` pour les calculs Wilson et Clopper–Pearson vérifiés ci-dessus, sous leurs hypothèses déclarées.
- `UNKNOWN` pour la puissance effective des campagnes finales et F7, faute d'effectifs/effets/discordances attendus et de gel QA.
- `PARK` toute revendication N4/N5 ou F7 jusqu'au gel distinct du corpus, des références, des effectifs, des seeds, des versions, du budget, de la métrique primaire, des exclusions, de l'arrêt et de la correction des comparaisons multiples.
- Clarification à faire par QA : séparer les humains de référence des évaluateurs/adjudicateurs, ou justifier explicitement l'indépendance si une personne assume plusieurs rôles.

## Périmètre de vérification

- Calculs numériques exécutés dans un environnement Python local, sans accès réseau.
- Lecture des sources GitHub exactes et contrôle des formules ; aucun test du dépôt, benchmark, modèle, runtime Hermes/Qwen, service Oracle, corpus final, opération C2, branche ou effet partagé exécuté.
- Aucun changement de PR #5, #90, #92, #23, #87, des seuils historiques, des droits, des ressources ou du budget.
- Ce reçu est une vérification arithmétique ciblée, pas une revue QA indépendante, une certification statistique globale ni une preuve de performance du modèle.
