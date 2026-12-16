# R08 — receipt : compétition du budget global par origine

Date : 2026-12-16  
Statut : `PASS_SCOPE_SYNTHETIC_ORDER_DEPENDENCE_UNDER_OVERSUBSCRIPTION` / `PARK_ORIGIN_AWARE_BUDGET_CONTRACT_AND_PRODUCT_ADOPTION`.

## Pré-enregistrement et sources

- Branche support : `support/r08-origin-budget-oversubscription-20261216`.
- Base observée : `main` `48448db134cca242f1c8eb8b6dad60fd7e4c15f9`.
- Pré-enregistrement gelé avant exécution : commit `271b3a8d897de072cd26f82be2322704a1380516`, parent `e04d8294d15b3eec1b65049629eea9742595a387`.
- `PRE_REGISTERED.json` : blob `4376b24adbe1137a62bdc3562bfd81dc037b60a9`, SHA-256 `27b75dae516a22a5e45c7e8c5432ee9f4fb4cf2e1b3fcb2ff5988c81629fea57`.
- Snapshot source : `44661d5efa3892cd41492a4eeab87c9da9242ea4`.
- `reasoning.py` blob `01077c32daca298831cd6ad26a8d795e6fe630c6` ; `fits` et `route` fragments hashés.
- `strategy.py` blob `37b5a6e3e5b631ede7cb9b7160a07f8571165e9e` ; helpers `require/natural/label` hashés.

## Exécution réellement effectuée

Commande : `python -I -B -S witness.py`  
Interpréteur : CPython `3.13.5`  
Résultat : exit `0`, stderr vide, **10 groupes de test réussis, 0 échec**.

Le témoin exécute les fragments source exacts après vérification de leurs SHA-256. Le même ensemble de 600 cas est passé dans trois permutations. Le ledger de budget est simulé dans le caller et décrémenté uniquement quand `route` retourne `EXPLORE`. Aucun acte d'exploration n'est exécuté.

## Résultats

| Ordre | EXPLORE A | EXPLORE B | BLOCK A | BLOCK B | Risque sélectionné |
|---|---:|---:|---:|---:|---:|
| `A_FIRST` | 500 | 0 | 40 | 60 | 0,100 |
| `B_FIRST` | 440 | 60 | 100 | 0 | 0,148 |
| `INTERLEAVED_9A_1B` | 450 | 50 | 90 | 10 | 0,140 |

Chaque ordre dépense exactement `(500,500,500)` et laisse `(0,0,0)`. Le pool complet a un risque de `0,140`, avec A=`0,100` et B=`0,500`. Dans `A_FIRST`, aucun cas B n'est sélectionné ; le risque observé `0,100` masque donc entièrement l'origine minoritaire B. Dans `B_FIRST`, les 60 cas B sont sélectionnés et le risque monte à `0,148`.

## Interprétation et challenge

- H0 — invariance d'ordre sous sursouscription : réfutée pour cette fixture.
- H1 — dépendance à l'ordre du ledger global séquentiel caller-side : soutenue pour cette fixture.
- Le résultat ne révèle pas un défaut interne de `route` : la fonction ne reçoit pas `origin_id` et ne possède pas le ledger. La dépendance vient de l'ordre des appels et de l'allocation caller-side d'un budget global fini.
- L'ancien H2 demeure valide seulement dans son cas fixe non sursouscrit (500 candidats éligibles pour un budget de 500). Il ne doit pas être généralisé.
- Aucune politique de quota, équité ou allocation par origine n'est proposée ou qualifiée par ce diagnostic.

## Limites et décision

Diagnostic synthétique post-revue, non confirmatoire. Les taux de réussite sont construits ; aucun modèle, corpus réel, holdout, Oracle, Quant, runtime, scheduler, projet réel, transaction ou exploration réelle. Pas de mesure de calibration produit, de gain économique, de fairness générale ou d'endurance.

Décision : conserver la stratification par origine au niveau caller et ne pas présenter l'invariance d'ordre comme générale sous budget concurrent. Une future intégration doit faire définir et posséder explicitement le contrat de budget par le consommateur (M02/M06) ; aucun quota n'est ajouté ici. C2 reste STOP/NON_EXECUTED ; D01 et l'adoption produit restent PARK ; N4/N5 restent BLOCK.

Aucun code source, seuil, pré-enregistrement antérieur, `main`, `ETAT.md`, permission, modèle, runtime, Oracle, Quant, coût ou activation modifié.
