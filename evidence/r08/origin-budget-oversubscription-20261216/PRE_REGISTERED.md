# R08 — diagnostic préenregistré de compétition du budget par origine

Date : 2026-12-16  
Statut : `PRE_REGISTERED_NOT_RUN`  
Type : diagnostic synthétique post-revue, non confirmatoire, sans qualification produit.

## Question

La propriété d'invariance d'ordre observée dans le reçu `origin-calibration-drift-20261216` se maintient-elle lorsque le nombre de candidats `EXPLORE` dépasse le budget global géré par le caller ?

Le reçu initial avait exactement 500 candidats éligibles pour un budget de 500. La revue M06 a explicitement noté que cela ne démontre pas l'invariance sous sursouscription ni la compétition entre origines. Ce diagnostic teste uniquement cette limite.

## Hypothèse et contre-exemple

- **H0 (invariance)** : les permutations d'un même ensemble de candidats produisent les mêmes allocations `EXPLORE/BLOCK` par origine et le même risque observé parmi les candidats sélectionnés.
- **H1 (ordre-dépendance)** : avec 600 candidats éligibles et un budget global de 500, le ledger séquentiel du caller alloue différemment les 500 décisions selon l'ordre, ce qui modifie la composition par origine et le risque sélectionné.
- Le test est un contre-exemple synthétique fixé à l'avance, pas une estimation de fréquence ni une réplication confirmatoire.

## Sources épinglées

Snapshot : `44661d5efa3892cd41492a4eeab87c9da9242ea4`.

- `research/astra-intelligence/phase2/astra2/reasoning.py`, blob `01077c32daca298831cd6ad26a8d795e6fe630c6` :
  - `fits`, lignes 128–136 ;
  - `route`, lignes 139–187.
- `research/astra-intelligence/phase2/astra2/strategy.py`, blob `37b5a6e3e5b631ede7cb9b7160a07f8571165e9e` :
  - `require`, `natural`, `label`, lignes 8–18.

Les fonctions exactes seront extraites en fragments, hashées et exécutées isolément. `route` ne reçoit aucun champ d'origine et ne décrémente pas le budget ; le ledger testé est explicitement caller-side. Aucun code source ne sera modifié.

## Fixture gelée

- 600 cas, identifiants fixes et uniques : 540 A, 60 B (90/10).
- Chaque cas est éligible : `stage="exploration"`, `benefit_floor=8`, `cost_ceiling=5`, coût `(1,1,1)`.
- Probabilité assignée : `p=0.8` pour tous les cas.
- A : 486/540 corrects, motif déterministe 9 corrects puis 1 incorrect.
- B : 30/60 corrects, alternance correcte/incorrecte.
- Budget global : `(500,500,500)`, réserve `(0,0,0)`.
- Le caller décrémente le budget seulement quand `route` retourne `EXPLORE`. Aucun acte d'exploration réel n'est exécuté.

Trois permutations du même ensemble :
1. `A_FIRST` : les 540 A, puis les 60 B.
2. `B_FIRST` : les 60 B, puis les 540 A.
3. `INTERLEAVED_9A_1B` : neuf A puis un B, répété 60 fois.

## Oracle et critères fixés avant exécution

Attendus arithmétiques :
- `A_FIRST` : 500 A sélectionnés, 0 B ; 40 A et 60 B bloqués ; risque sélectionné 0,100.
- `B_FIRST` : 440 A et 60 B sélectionnés ; 100 A bloqués ; risque sélectionné 0,148.
- `INTERLEAVED_9A_1B` : 450 A et 50 B sélectionnés ; 90 A et 10 B bloqués ; risque sélectionné 0,140.
- Chaque ordre doit consommer exactement 500 unités de chaque dimension et laisser le solde à zéro.
- Le pool complet a un risque de 0,140 ; les risques complets par origine sont A=0,100 et B=0,500.

**H1 soutenue dans ce seul diagnostic** si les décisions par origine ou le risque sélectionné diffèrent entre les permutations, alors que les IDs, les étiquettes, les coûts et le budget sont identiques. Sinon, H0 reste soutenue pour ces permutations seulement.

Le verdict ne sera jamais étendu à une garantie générale de fairness, d'équité, de calibration réelle ou d'invariance universelle. Aucune politique de quota nouvelle n'est testée ou recommandée.

## Limites et interdictions

Données et oracle synthétiques ; pas de modèle, corpus externe, holdout réel/masqué, Oracle, Quant, runtime, service, projet réel, secret, accès, coût ou transaction. Pas de modification de seuil, du pré-enregistrement précédent, de source, de permission, de STOP/C2, de `main` ou d'`ETAT.md`. Résultat limité à la sélection caller-side sous sursouscription.
