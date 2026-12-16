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
