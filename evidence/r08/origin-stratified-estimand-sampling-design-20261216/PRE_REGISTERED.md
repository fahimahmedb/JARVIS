# R08 — pré-enregistrement : allocation par origine et sélection intra-origine

Date : 2026-12-16  
Statut : `PRE_REGISTERED_NOT_RUN`  
Type : contre-exemple mathématique synthétique, DEV-only, non confirmatoire.

## Question décisionnelle

Le conseil M06 antérieur exige qu'un budget global ait un propriétaire explicite et que l'ordre ou la stratification par origine soit préenregistré. Est-ce suffisant pour rendre interprétable un estimateur de risque quand la sélection à l'intérieur d'une origine reste déterministe et peut être corrélée à l'ordre des résultats ?

Ce lot ne répète pas les trois permutations du reçu R08 `origin-budget-oversubscription`. Il conserve les mêmes tailles de population, nombres d'erreurs et budget, mais éprouve une question différente : l'effet de la sélection *à l'intérieur* des strates et la distinction entre poids d'allocation et poids de l'estimand cible.

## Hypothèses gelées

- **H0 — suffisance** : à tailles de strates, quotas et poids cibles identiques, l'estimateur stratifié reste identique quel que soit l'ordre déterministe des observations sélectionnées dans chaque origine.
- **H1 — insuffisance** : deux ordres intra-origine d'une même population finie, avec mêmes quotas et poids cibles, peuvent produire des estimations différentes ; les quotas et la stratification ne remplacent pas un mécanisme d'échantillonnage connu.

## Sources primaires et réemploi

- JARVIS `main` au démarrage : `23c222c0f35469c5dc1853d95865d6403aeaaad7` ; `ETAT.md` blob `2afbb5b463d91fa7fdb0546790891c7b36bc1294`.
- R08 précédent `support/r08-origin-budget-oversubscription-20261216` @ `69bed4e63b00a8c1070e509c1ab4588b3906faa8` : `RESULTS.json` blob `6f039086b6bb6d2651c8ad0ba1920dcbcc1a4968`, reçu blob `5b7bad8cc717c4a7d983d1de912f4da54e95f197`.
- Revue consommatrice M06 `m06/r08-origin-budget-oversubscription-consumer-review-20261216` @ `08a096914e29b8bbd3436e6a9addd917f5e0d71e` : reçu blob `c103a520eadb50a334acb5f8cdc79ae81475c6aa`. Elle confirme le calcul précédent sans rejouer le témoin et maintient `UNKNOWN_EXECUTION_TIMESTAMP`.
- Reçu R08 sur la pondération de l'estimand : commentaire #7758364379. Réutilisé comme contexte seulement ; aucun test de ce lot n'est rejoué.

Les valeurs de population ci-dessous sont celles du `RESULTS.json` R08 épinglé. Aucun code Astra n'est exécuté dans ce lot.

## Population finie et estimand cible

| Origine | Population `N_h` | Erreurs `K_h` | Risque réel `K_h/N_h` | Poids cible `N_h/N` |
|---|---:|---:|---:|---:|
| A | 540 | 54 | 10 % | 90 % |
| B | 60 | 30 | 50 % | 10 % |
| Total | 600 | 84 | 14 % | 100 % |

Estimand primaire fixé : risque individuel pondéré par la population finie, soit `P = Σ_h (N_h/N) p_h = 14 %`. Ce n'est ni la moyenne non pondérée des risques d'origine, ni une moyenne de clusters.

Budget total fixé : 500 observations, coût unitaire identique. Aucun acte d'exploration n'est exécuté.

## Plans et permutations gelés

1. **Quota proportionnel, ordre B alterné** : `n_A=450`, `n_B=50`; préfixe A : 45 erreurs ; préfixe B de l'ordre alterné source : 25 erreurs.
2. **Même quota, ordre B trié par résultat** : `n_A=450`, `n_B=50`; même préfixe A : 45 erreurs ; permutation des mêmes 60 résultats B plaçant les 30 erreurs avant les 30 succès, donc 30 erreurs dans le préfixe de 50.
3. **B sur-échantillonné en recensement** : `n_A=440`, `n_B=60`; 44 erreurs A et les 30 erreurs B. Allocation observée 88/12, poids cible 90/10.
4. **A seul** : `n_A=500`, `n_B=0`; 50 erreurs A. La valeur brute est calculable, mais l'estimand de population ne l'est pas faute de couverture de B.
5. **Référence SRS stratifiée** : échantillonnage aléatoire simple sans remise de 450 A et 50 B. Aucun tirage Monte Carlo ; calcul exact de l'espérance et de la variance hypergéométriques.

## Oracle et critères fixés avant exécution

- Calculer l'estimateur brut `Σ erreurs sélectionnées / Σ observations sélectionnées`.
- Calculer séparément l'estimateur cible `Σ (N_h/N) × (erreurs_h/n_h)`. Si `n_h=0` pour une origine de poids cible non nul, retourner `UNKNOWN`, jamais imputer zéro.
- H1 est soutenue si les deux plans proportionnels de mêmes quotas diffèrent d'au moins 1 point de pourcentage sous le même estimand cible.
- Le plan B-sur-échantillonné doit montrer que le poids d'allocation `n_h/n` n'est pas le poids cible `N_h/N` et que l'estimateur brut diffère de l'estimateur cible d'au moins 0,5 point.
- Pour le SRS stratifié, vérifier exactement que l'espérance de l'estimateur pondéré vaut 14 % et que sa variance finie est strictement positive : `Var(P_hat)=Σ_h W_h² p_h(1-p_h)(N_h-n_h)/(n_h(N_h-1))`.
- Calculer exactement `Pr(X_B=30)` pour un tirage SRS de 50 parmi les 60 B ; le seuil diagnostique gelé est inférieur à 1/1000.
- Vérifier conservation du budget et l'absence de toute promotion.

## Décision attendue et correction minimale candidate

Ce lot ne choisit aucune politique d'allocation, aucun quota et aucun seuil. Si H1 est soutenue, la correction minimale à transmettre à M02/M06 est une exigence de rapport séparant : (a) l'estimand et ses poids cibles ; (b) les quotas/allocation par origine ; (c) le mécanisme de sélection intra-origine et ses probabilités d'inclusion. Rapporter résultats bruts et pondérés avec incertitude ; couverture nulle d'une strate cible => `UNKNOWN`.

Ce n'est pas un nouveau schéma produit, registre, file, architecture, mémoire ou intégration.

## Limites et interdictions

Population et résultats synthétiques uniquement ; pas de modèle, corpus réel, holdout réel/masqué, Oracle, Quant, runtime, scheduler, service, projet réel, credential, permission ou transaction. Aucun code Astra, seuil, préenregistrement antérieur, `main`, `ETAT.md`, PR, mandat ou STOP modifié. C2 reste `STOP/NON_EXECUTED`, N4/N5 `BLOCK`. Aucun coût ni activation. Résultat non confirmatoire, sans qualification produit.
