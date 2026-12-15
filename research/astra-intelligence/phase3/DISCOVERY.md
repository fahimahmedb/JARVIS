# F01–F06 · Recherche de réfutations et référence exacte

Prolongement DEV de [la règle déjà observée](LEARNING.md). La décision de ne pas confier l’exactitude à la règle de désaccord est acquise. Cette nouvelle étape cherche automatiquement d’autres conditions sous lesquelles une approximation pourrait être prouvée. Elle ne modifie aucun résultat antérieur.

**Prédictions fixées avant l’essai.** À partir de caractéristiques antérieures au jugement et des 256 épisodes d’apprentissage existants, former les conjonctions minimales de largeur au plus deux prédisant l’exactitude du raccourci sur au moins deux cas non déjà certifiés et sans erreur observée dans leur support. Première prédiction à réfuter, une telle régularité empirique suffit à garantir l’optimum. Prédiction opposée, certaines conjonctions échouent sur une nouvelle combinaison d’objets et de capacité. Témoin négatif, permuter les succès par rotation d’un rang avant de sélectionner les règles. Ne pas traiter la survie à la recherche finie comme une preuve.

**Recherche bornée.** Objets de durée 1 à 4 et valeur 1 à 4, tous les multisets de deux à quatre objets et toutes les capacités de 1 à la durée totale. Utiliser un oracle d’énumération indépendante et conserver un premier témoin par réfutation ordonné par cardinal, budget, puis liste canonique. Les traces restent publiques et synthétiques. Réserver les erreurs, les non-réponses et les résultats des contrôles. Les conclusions sont conditionnelles à cette grammaire.

**Référence forte.** Pour la seule valeur avec un témoin réalisable, comparer le calcul général, le certificat antérieur et une programmation dynamique sur la capacité comprimée par le PGCD. À temps borné par la dimension, repli vers le solveur général quand la dimension dépasse la limite de la fixture. Valider sur toutes les données ci-dessus. Mesurer séparément sur un nouveau tirage de 120 tâches par taille de 5, 9 et 12 objets, graines 35005, 35009, 35012, budgets au tiers ou à la moitié. Ordre alterné entre méthodes. Une accélération ne justifie aucune substitution si les objectifs, pertes marginales, dates, dépendances ou autres contraintes diffèrent.

## Premier résultat scellé avant extension

[Résultats et temps](evidence/discovery.json) par `python3 -I -B discovery_trial.py`. 45 560 problèmes distincts, 35 870 résolus par le majorant initial. Le nouveau calcul retrouve la valeur de l’oracle sur 45 560 cas sans refus. Sur les cas non certifiés, l’extraction génère neuf hypothèses de décision réelles et huit de contrôle dont trois communes. Sept hypothèses réelles réfutées. Deux survivent (`equal&tight`, `tie_ratio&tight`) et deux survivent côté contrôle (`equal&fills`, `tight`). Conserver le résultat initial avant toute extension.

Extension exploratoire motivée par les quatre survivantes. Chercher des changements de représentation ne modifiant pas le choix admissible, en ajoutant une tâche individuellement trop longue à un contre-exemple. Chercher aussi des combinaisons à valeurs plus grandes qui remplissent exactement la capacité. Ces recherches postérieures au résultat initial ne constituent pas une validation en aveugle.

## Extension et décision

[Recherche postérieure](falsify_more.py), `python3 -I -B falsify_more.py`, [résultat](evidence/refutations.json). 671 propositions examinées. Les quatre survivantes, dont deux témoins négatifs, tombent avec deux exemples. C’est la couverture minimale parmi les témoins trouvés, calculée avec `science.mutate`. La famille sélectionnée ne doit être ni validée ni promue en regardant les seules réussites du premier espace.

- Budget 6, objets (durée, valeur) (3,2), (3,2), (4,3), (19,1). Le dernier objet est impossible. Il modifie l’indicateur de tension du budget sans changer les plans réalisables. Les deux gloutons donnent 3 pour un optimum de 4. La tension calculée sur la charge totale est donc une caractéristique fragile. Toute version filtrant d’abord les tâches impossibles devrait être évaluée sur de nouveaux cas.
- Budget 4, objets (3,8), (2,5), (2,5), (1,1). Les deux gloutons remplissent le budget et valent 9. L’optimum vaut 10. Tous les candidats empiriques découverts ont désormais un contre-exemple. Le recalcul indépendant des valeurs ne constitue pas une réplication externe.

## B02/H · Raccord spécialisé exact

`python3 -I -B check.py test_value` pour les [limites](evidence/value.log). [best_value](astra3/value.py) destiné à M02 avec M01/M03. Pour une requête de valeur seule plus un témoin, appliquer les gardes de `domain.choose` puis exiger l’attestation du domaine strict. La capacité est divisée par le PGCD des durées et arrondie vers le bas. Chaque mise à jour parcourt les capacités en ordre décroissant pour ne pas sélectionner deux fois un objet. Coût O(nC) en temps et O(C) en mémoire pour C la capacité comprimée, masque entier limité à 14 tâches. Le titulaire fournit `cell_limit` de 0 à 4 096. Au-delà du plafond de cellules, repli direct vers `portfolio`. En cas d’hypothèse absente, ne pas utiliser ce trajet. Une égalité d’optimum n’assure pas le même départage de témoins. Pour les contraintes générales ou le détail des pertes marginales, conserver `portfolio`. Retrait en conservant uniquement ce dernier.

| Objets | Solveur général µs | Certificat puis repli µs | Capacité µs | Plus rapide que le général |
|---:|---:|---:|---:|---:|
| 5 | 48,71 | 76,74 | 22,91 | 114/120 |
| 9 | 583,95 | 499,26 | 55,13 | 120/120 |
| 12 | 5 528,42 | 2 582,28 | 95,93 | 120/120 |

Médianes locales par appel sur instances identiques, contrôlées par énumération. Le calcul général fournit aussi des sorties non demandées dans ce banc. Le gain correspond à cette spécialisation. Aucun prix d’inférence ou de mission mesuré. Les résultats restent **VALIDATED_DEV**.

[Martello, Pisinger et Toth, 1999](https://doi.org/10.1287/mnsc.45.3.414) étudient les bornes et la programmation dynamique du sac à dos. [Solar-Lezama et al., 2006](https://people.csail.mit.edu/asolar/papers/Solar-LezamaTBSS06.pdf) motivent l’alternance entre génération et contre-exemple. Le présent banc teste des prédicats sur une grammaire finie. Il n’établit ni nouveauté scientifique ni qualification N5.
