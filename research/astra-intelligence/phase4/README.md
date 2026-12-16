# Astra IV · Recherche en copie isolée

Suite de la [passation III](../phase3/HANDOFF.md) sur la branche de recherche `research/astra-intelligence-phase4`. Conserver les [62 décisions de départ](../phase2/INVENTAIRE.md), revendications et limites des phases I–III. Les résultats ci-dessous concernent des données DEV connues. Aucune action partagée, inflation des effectifs, modification des seuils INT/TI, admission d’un modèle ou qualification N4/N5.

## Réconciliation du 16 décembre 2026 à 18 h 34 UTC

[Coupe de reprise](evidence/resume.json) à partir des 949 têtes Git, 121 PR toutes pages et 1 448 nouveaux commentaires #21 après [7720660760](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7720660760). Lecture des deltas `d8e3a3b..c40178f`, mandats et preuves ciblées. Les liens ci-dessous renvoient à des travaux rapportés par leurs auteurs. Ils ne comptent pas comme essais Astra. Le mandat étendu du 15 décembre confie également la recherche Astra à R08. Les incidents relèvent désormais de l’Ingénieur transverse. Astra reste extérieure à la rotation.

| Titulaire | Ce qui change la décision de recherche |
|---|---|
| M01 | [Frontière des mesures archivées](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7778236611). Conserver le coût de mission inconnu. Retour Oracle documenté par main, aucune inférence déduite. |
| M02 | [Terminal de la réservation concurrente](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7720678741), candidat 7a1424ec, MockTransport, non intégré. [Critères de mesure](https://github.com/fahimahmedb/JARVIS/blob/c40178fcf47db9aa1344ee78046975927d12654a/docs/oracle/m02/04_STRATEGIE_TESTS.md) renforcés sur l’aveugle et l’accord. |
| M03 | [PR106 et chevauchement PR99](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7777842476). Le contrat de consommation unique M04 n’établit pas le site d’appel du superviseur. Conserver un avis pur, aucun ordonnanceur. |
| M04 | [Même contenu, chemins distincts](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7779063087). Ne pas assimiler identité de contenu, origine indépendante et admissibilité du document. |
| M05 | [Restitution distincte](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7779405712). Conserver la séparation des cartes et les limites natives. |
| M06 | [Décision d’opportunité](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7779499294). Conserver l’échec initial 32/33 malgré le diagnostic ultérieur. Ne pas rejouer le lot I7.c. |
| Transverse | [Revue des entrées R3](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7779330143). Pas de mise à jour des références partagées. |
| R07 | [Lecture de reçus persistés](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7777729443). Persistance et consommation restent deux observations distinctes. |
| R08 | [D01 PARK](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7776222446), [G01 réfuté sur égalité](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7755274346), [budget par origine](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7756090338), [missions mixtes](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7777990742). Poursuivre les raccords manquants, garder les tirs natifs et les contrastes B/E, F29 aux titulaires. |
| R09 | [Cycle synthétique et temps partiels](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7777903106). Mesurer localement et distinguer coûts d’assemblage, de calcul et d’action. |

**D01 · NEEDS_NATIVE_QUALIFICATION / PARK.** Le terminal attendu de #7720651137 est arrivé. [R08 a déjà réconcilié le transport](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7720704941). Ni le verrou par observateur ni le contrôle EXPECTED d’un canari ne démontrent la consommation transactionnelle d’une tentative et la remise indépendante du verdict à Hermes. Aucun changement de `jarvis/` ou `tools/` sur main entre les deux coupes. Aucun raccord attesté repéré dans les preuves du delta. Garder [turn.review](../phase3/astra3/turn.py) et son test de concurrence existants. Reprendre uniquement sur une primitive et une permission effectives. Aucune nouvelle file.

## G01 · M03 avec M06, R08, M01 · REPAIR READY_FOR_INTEGRATION en DEV

[Plan antérieur](PLAN.md) `394c59c0`. Sources S19–21, S37. Le [correctif réversible](patches/assignment.patch) pour `phase2/astra2/resources.py::assign` applique les groupes de solutions de R08 sur le module complet. Les identités d’une même offre sont partagées entre affectations. Le tri sert uniquement à reproduire la sortie. Chaque affectation distincte d’un profil non dominé reste disponible. Un nom ne tranche aucune préférence. La borne structurelle est 4⁶. Au-delà de 256 vecteurs distincts, UNKNOWN est maintenu.

| Sortie DEV | [Référence](evidence/g01-before.json) | [Candidat](evidence/g01-after.json) |
|---|---:|---:|
| Affectations omises sur 2 213 attendues | 560 | 0 |
| Tableaux sur 1 000 où l’inversion change l’ensemble | 290 | 0 |
| Options erronées, dupliquées | 0, 0 | 0, 0 |
| Tableaux sans solution | 96 | 96 |
| Avis lié aux parents synthétiques favorables sur trois paires | CONSIDER_TEAM selon l’ordre | PREFERENCE_REQUIRED, 27 choix |
| Cas maximal, options rendues | 1 | 4 096 |
| Même cas, médiane locale et pic Python | 35,3 ms et 316 ko | 42,3 ms et 1 272 ko |

Inverser les entrées recalcule ici la signature de chaque politique avant le test. Même correctement liée à ses 256 parents synthétiques, une politique ne justifie pas une préférence entre les 27 alternatives. Le cas unique conserve CONSIDER_TEAM. Perte de capacité face à la composition attendue, UNKNOWN. Origines partagées, revue requise. Aucune délégation. Le [contraste secondaire](evidence/g01-equal-output.json) rend les mêmes options que l’extrait R08. Pour 4 096, pic Python 1,27 contre 2,86 Mo, médiane 40,8 contre 39,5 ms. Huit mesures par variante en ordre alterné et deux pics séparés. Les chemins de validation de l’extrait et du module entier diffèrent. Aucune attribution causale du temps à la seule optimisation. Coûts Hermes et humains inconnus. Le cas extrême reste trop volumineux pour l’insérer tel quel dans le contexte du modèle.

Depuis ce dossier, avec le dépôt complet, CPython 3.12 et Git, lancer séparément les commandes suivantes.

```sh
python3 -I -B trial_g01.py reference
python3 -I -B trial_g01.py candidate
python3 -I -B compare_g01.py
python3 -I -B check.py test_assignment
```

[9 régressions II–III](evidence/g01-regression.log) sur copie corrigée et 4 contrôles de composition. [Harnais](lab.py) avec empreintes des modules R08, application puis inversion et comparaison octet par octet. M03 peut reprendre le diff sur une **copie** au blob `f73922d7ad2033780583259e5c3887067f3775cd` et vérifier la préférence du décideur avant toute intégration. Retrait avec `git apply -R` dans cette copie. L’avis de III et `bound_choose` restent inchangés. Adoption S03, effet comportemental et revue indépendante du correctif restent PARK.

## E03/D04/H · M06 avec M02, R08 et M01 · CONNECT VALIDATED_DEV

[Plan GitHub dfc3a4d2](https://github.com/fahimahmedb/JARVIS/commit/dfc3a4d2ba086e5bc9af295e01f612f9754a9e08) et [constat R08](https://github.com/fahimahmedb/JARVIS/commit/73b0ca1d95a0c861077af1771d81f2d9363ae9ea). Le bénéfice visé est de ne plus investir dans une hypothèse déjà incapable de satisfaire le test prévu. Risque majeur, une fin anticipée censure les diagnostics. Voir [Cohen 1970](https://doi.org/10.1080/00401706.1970.10488668), [Hald et Møller 1976](https://doi.org/10.1080/00401706.1976.10489451) sur le contrôle par attributs et sa taille moyenne. [Lan et DeMets 1983](https://doi.org/10.1093/biomet/70.3.659) et [Silva et al. 2020](https://academic.oup.com/jrsssb/article/82/4/1141/7056022) motivent le contraste prospectif de répartition du risque. Notre calendrier linéaire est un choix DEV, aucune optimalité revendiquée.

**Raccord minimal.** [curtail.design](astra4/curtail.py) prend avant observation la sortie de `astra3.learning.learn`, les données de découverte et la liste ordonnée de `Slot` sans verdict. Le contrôleur conserve l’empreinte obtenue, l’identité des parents réellement indépendants et les attestations d’ordre et d’intégrité du préfixe. L’empreinte seule ne prouve rien sur leurs origines. Appeler `review` sur les seuls épisodes observés. Repli immédiat sur le test fixe si les caractéristiques futures ne peuvent être connues avant l’essai. Conserver les protections, notamment STOP et le veto sur incident. Aucun enregistrement en mémoire, aucune promotion. Aucun nouvel arrêt automatique.

**Identité du succès.** Pour un nombre prévu de cas évités fixé à n, le plus grand nombre d’erreurs compatible avec la queue binomiale de III est k. Ce nombre vaut 6 à n=256. Les erreurs observées ne décroissent jamais. Dès la septième erreur, aucune suite ne permet de succès. Une perte ou un incident critique déjà constaté interdit aussi le succès. Dans tous les autres cas attendre et appeler `learning.validate` sans modification sur le jeu complet. Cette équivalence de l’événement favorable ne suppose aucune loi. Les probabilités ci-dessous supposent, elles, des erreurs de Bernoulli indépendantes et de même paramètre et l’absence de veto. Elles ne s’appliquent pas à une dérive de régime ou à des tentatives corrélées.

| Risque construit | Lecture unique, parents | Arrêt négatif par 64 | Par parent | Probabilité favorable commune |
|---|---:|---:|---:|---:|
| 0 % | 256 | 256 | 256 | 1 |
| 1 % | 256 | 255,76 | 255,37 | 0,98459 |
| 2 % | 256 | 249,10 | 242,13 | 0,74578 |
| 5 % | 256 | 169,67 | 139,16 | 0,02625 |
| 10 % | 256 | 100,02 | 70,00 | < 0,00001 |
| 20 % | 256 | 65,17 | 35,00 | < 0,00001 |

**Limites observées.** Pour un préfixe tronqué, FUTILE et VETO_OBSERVED ne rendent ni probabilité conditionnelle ni bilan complet. La suite du même préfixe de sept erreurs peut donner NOT_ESTABLISHED ou VETO. Si la détection exhaustive d’incidents, la mesure du risque ou le bilan de transfert est requise, terminer le protocole. Avec uniquement des succès, aucune économie et coût local de relecture d’environ 197 ms au total pour contrôler les 256 préfixes successifs, 3,63 ms pour quatre et 1,46 ms pour un. Coûts natifs inconnus. Préférer les blocs quand la mesure du temps les justifie. Retrait en omettant l’avis et en maintenant la lecture finale.

[Calcul séparé](astra4/stages.py), à 5 % sous le nul. Les quatre lectures naïves franchissent au moins une fois avec probabilité 0,08781. Les frontières Bonferroni et dépense linéaire exacte donnent 0,02355 et 0,03570. À 2 % d’erreurs, puissance 0,64412 et 0,76225 contre 0,74578 en lecture unique. Un franchissement précoce peut précéder un incident critique. **PARK pour tout usage positif séquentiel.** Les seuils de III et de qualification ne changent pas. [Calculs et coûts](evidence/e03.json) par `python3 -I -B trial_e03.py`, fractions exactes avant affichage, espérance contrôlée par somme des probabilités de survie et 512 suites binaires exhaustives sur petit horizon. [7 tests](evidence/e03-tests.log) par `python3 -I -B check.py test_curtail`.

## A02/H/I · M02 et M06 avec R08, M01 · CONNECT VALIDATED_DEV

[Plan cae78b64](PLAN.md). [Wright 2014, Census Bureau](https://www.census.gov/content/dam/Census/library/working-papers/2014/adrm/rrs2014-07.pdf) motive une allocation entière sous bornes. Le [module](astra4/strata.py) réserve le minimum de chaque origine, puis choisit la plus grande réduction marginale de variance, poids² × variance finie / (n × (n+1)). La série décroît par origine. Les meilleurs gains disponibles forment donc une solution optimale à effectif fixé et coût unitaire commun. Les cinq plafonds et la réserve de III restent séparés. Le premier [échec du contrôle des ex æquo](evidence/allocation-red.log) vient de deux gains nuls consécutifs de la même origine. Une répartition différente demande un transfert entre deux origines. Régression dédiée.

- Réutilisation de [la fixture R08](https://github.com/fahimahmedb/JARVIS/commit/0a66a9fc), du vrai `reasoning.route` de II, de [la référence stratifiée](https://github.com/fahimahmedb/JARVIS/commit/9bf305e5) et du [calcul générique R08](https://github.com/fahimahmedb/JARVIS/commit/b460aae2). 500 appels DEV du routeur par allocation sans effet. Les deux derniers coûts, CPU et temps humain, sont à zéro dans cette projection du vecteur historique à trois axes. Ils restent inconnus en opération.
- [500 problèmes énumérés](evidence/strata.json), aucune divergence, 81 optimums multiples. Sur 40 tirages exhaustifs, moyenne 1/3 et variance 4/243 retrouvées. La formule spécialisée par origine et le calcul par paires de R08 donnent la même estimation, le même taux brut et la même variance estimée sur ces tirages et les deux grands témoins.
- Sans connaissance des résultats, le majorant binaire retrouve 450 A et 50 B. La variance de référence est 28 243 / 795 025 000. Avec les taux **déjà connus** de la fixture, 440 A et 60 B, variance réduite de 13,47 %. Après la dérive annoncée, ce choix l’augmente de 13,64 %. Écarter toute préférence universelle pour 440/60. Un tirage de cette allocation donne un taux brut de 15 % et une estimation pondérée de 25/176, pour une vérité finie de 14 %.
- Sur 500 unités, reconstruction et rapport spécialisés en 2,7 et 3,5 ms, contre 1,96 et 2,03 s pour la construction des paires et l’appel générique. Deux mesures locales, sans revendication de vitesse stable. La formule spécialisée suppose des tirages uniformes indépendants entre strates, sans remise à l’intérieur. Elle ne s’étend pas à des inclusions inégales arbitraires.

**Consommation.** Avant observation, fixer les unités, les poids cibles et l’enveloppe. `allocate` produit le plan. Conserver son empreinte et la provenance indépendante des rangs uniformes. `draw` reconstruit les sous-ensembles par rang combinatoire. `report` exige la liste exacte des unités observées, renvoie les probabilités conditionnelles et garde l’origine aléatoire non attestée. Les rangs de graine 161202 ne constituent pas une preuve d’aveugle. Refuser ce raccord pour un flux ouvert, un coût hétérogène, une origine absente ou un échantillon sélectionné d’après ses réponses. Le premier geste M02/R08 est de vérifier l’identité des parents et le mécanisme de tirage retenu hors échantillon. Retrait en conservant le contrat R08. [Banc](trial_strata.py) par `python3 -I -B trial_strata.py`, [6 tests](evidence/strata-tests.log) par `python3 -I -B check.py test_strata`.

## C02/C03/C07/C08, B02 et A · M03 avec M02, M04, M01 · CONNECT VALIDATED_DEV

[Plan dfa1287e](PLAN.md) motivé par la [limite prouvée du raccord S08/S10](https://github.com/fahimahmedb/JARVIS/commit/8a209c78). Nouveau calcul borné pour une seule observation et des travaux obligatoires. [Certificat et composition](astra4/contingent.py), [adaptateur intact](lab.py) de M03 au blob `5df7a56c295822879563129b1e7dee3b43048c2c`, appel de `strategy.recourse` d’Astra II sur chaque observation. L’ordre ne dépend jamais du monde resté caché. Un signal ? conserve le monde dans les deux branches.

**Justification.** Adaptation de l’argument d’échange de [Lawler, 1973](https://doi.org/10.1287/mnsc.19.5.544). Pour un même ensemble de tâches et une même précédence, le temps de fin de la dernière tâche est la somme des durées du préfixe, indépendamment de son ordre, dans chaque monde. Chercher un sommet sans successeur dont cette date respecte toutes les échéances et réserves. S’il en existe un, le décaler à la fin dans un ordre réalisable ne retarde aucune autre tâche et préserve le suffixe déjà fixé. Sinon, aucun dernier choix n’est possible. Répéter vers le début. La preuve vaut pour un ordre commun, des dates de départ données, un traitement sériel sans interruption, sans date de libération future, coût de séquence ni travail optionnel. Ne pas l’étendre aux ordres modifiables en cours d’exécution. Ce certificat ne commande pas les tâches.

| [Résultats DEV](evidence/contingent.json) | Observation |
|---|---|
| Engagement A et transition B à date limite | Le calcul global autorise à tort avec valeur 9 ou interdit partout avec valeur 0. Le raccord reste en A après 0 et propose B après 1, garantie 5. |
| 800 graphes, dont 237 ordres communs réalisables | 94 faux accords en autorisant un ordre différent par monde caché. 87 solutions perdues avec l’enveloppe des pires durées. Aucune divergence du certificat avec les permutations. |
| 300 tables, 900 engagements, dont 87 tables avec signal incertain | 176 garanties strictement meilleures que le filtre qui interdit globalement toute transition impossible dans une branche. Aucune divergence avec l’énumération des politiques par signal. |

Médianes locales d’environ 50 µs par certificat, 60 µs pour les calculs S10 séparés et 33 µs pour l’enveloppe sur ces petits graphes. Appel conditionnel complet environ 429 µs par table. [Premier échec du banc](evidence/contingent-red.log), réserve supérieure au budget hors domaine de S10. Le banc écarte désormais ce cas impossible avant de lancer S10. Aucun changement de S10. [8 tests](evidence/contingent-tests.log) par `python3 -I -B check.py test_contingent` et [comparaisons](trial_contingent.py) par `python3 -I -B trial_contingent.py`.

**Raccord.** M03 fournit l’objectif versionné, la même unité pour toutes les utilités terminales et les pertes irrécupérables, les acquis certifiés et le temps réellement restant **après** acquisition du signal. `Move.after` couvre chaque observation possible avec un `Window` par monde compatible ou une interdiction explicite. Les fenêtres ne chiffrent pas l’utilité. Le maintien de chaque engagement doit être attesté. En cas d’information manquante, de refus de maintien ou de topologie divergente, conserver UNKNOWN. Ne déduire aucun droit de la faisabilité temporelle. Relever à nouveau objectifs, conditions, droits et échéances avant tout usage. Pour le retrait, conserver S08 et son filtrage conservateur. L’intégration opérationnelle et les gains de mission restent inconnus.
