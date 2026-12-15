# TRANSVERSE — challenge consommateur R08 G01

Date : 15 décembre 2026  
Verdict : `FAIL_SCOPE_G01_EQUAL_SCORE_WITNESS_PRESERVATION`  
Décision : `BLOCK_ARBITRARY_TEAM_SELECTION / NO_PRODUCT_PATCH_BY_TRANSVERSE`

## Canon et séparation

- Main lu avant le lot : `cf7e6bfb8c2afd9957a6f900fe615904be83cf4f`.
- ETAT blob à ce HEAD : `4512488f6ee1d72fa6a076a17a19fce7737e46e4`.
- Le commit main `cf7e6bfb8c2afd9957a6f900fe615904be83cf4f` est `docs(M01): record read-only repository protection boundary`; comparaison avec `main` : 0 ahead / 0 behind au contrôle.
- R08 G01 examiné : commentaire #7738263912 et branche `support/r08-team-choice-oracle-20261215`. Cette branche de preuve est restée distincte ; au relevé, elle était 5 commits ahead / 1 behind main, avec uniquement ses quatre fichiers evidence dans le delta. Aucun rebase/merge.
- Ce lot transverse est une revue/challenge de composition, pas une prise de responsabilité M03/R08. Aucun code produit, main, ETAT, PR ou branche titulaire modifié.

## Sources exactes relues

Snapshot Astra III : `44661d5efa3892cd41492a4eeab87c9da9242ea4`.

- `research/astra-intelligence/phase3/astra3/team.py`, blob `e473156d8d909c3ccc307eb9da928b2ab7ab143e` — `Evidence`, `_known`, `choose`.
- `research/astra-intelligence/phase2/astra2/resources.py`, blob `f73922d7ad2033780583259e5c3887067f3775cd` — `Bid`, `assign`; ligne 205 : `alternatives.setdefault(score, (witness, cost, transfers))`.
- `research/astra-intelligence/phase2/astra2/reasoning.py`, blob `01077c32daca298831cd6ad26a8d795e6fe630c6` — `fits`, `effort`.
- `research/astra-intelligence/phase2/astra2/strategy.py`, blob `37b5a6e3e5b631ede7cb9b7160a07f8571165e9e` — `impact`, `frontier`.
- Tests existants `research/astra-intelligence/phase3/tests/test_team.py`, blob `3985968787f4a633731955d0d07a0ab57d3c2005`.

## Question et précritère

Le contrat G01 exige qu'une équipe soit proposée seulement si elle domine chaque option solo complète, et qu'aucune équipe ne soit choisie arbitrairement si plusieurs plans satisfont ce critère. En cas de plusieurs plans forts, le résultat attendu est `PREFERENCE_REQUIRED`.

## Contre-exemple déterministe

Deux tâches indépendantes : `t1`, `t2`. Quatre producteurs aux origines attestées disjointes, capacités à 2, reviewer distinct. Chaque offre a le même coût `(1,1,1)`; enveloppe `(10,10,10)`, réserve `(0,0,0)`, handoff et coût reviewer `(1,1,1)`.

| Producteur | Qualité t1 | Qualité t2 |
|---|---:|---:|
| A | 9 | 4 |
| B | 4 | 9 |
| C | 9 | 4 |
| D | 4 | 9 |

Options solo complètes : `(9,4)` ou `(4,9)`. Quatre équipes mixtes distinctes dominent strictement chaque solo sur au moins une dimension, sans perte sur l'autre :

- A(t1) + B(t2)
- A(t1) + D(t2)
- C(t1) + B(t2)
- C(t1) + D(t2)

Chaque équipe a la même qualité `(9,9)` et le même coût tout compris `(4,4,4)`. Le jeu d'observations synthétiques fourni au gate `effort` (256 parents distincts, même stratum, delta net positif, aucun événement critique) rend le gate local `CONSIDER`. Aucune observation réelle n'est impliquée.

## Exécution réellement faite

Python 3.13.5, noyau d'analyse isolé de cette conversation. Les corps de fonctions épinglés `choose`, `assign`, `fits`, `effort`, `impact` et `frontier` ont été reconstitués dans un harnais local à partir des sources ci-dessus ; ce n'est pas un import du package complet ni une exécution sur l'hôte JARVIS.

Résultats :

- Oracle indépendant énumérant les plans avant déduplication : 4 équipes fortes distinctes.
- `assign` réel reconstitué : 3 options de frontière seulement ; les quatre équipes de score identique sont réduites à un seul témoin.
- `choose` : `CONSIDER_TEAM`, équipe A/B, au lieu de `PREFERENCE_REQUIRED`.
- Le double `assign` du témoin R08, qui ajoute les combinaisons sans déduplication par score, retourne bien `PREFERENCE_REQUIRED` avec les quatre options. Ce double masque donc le comportement de la primitive réelle.
- Variante locale minimale qui conserve les témoins distincts de score égal : `PREFERENCE_REQUIRED` avec les quatre options.

Les sorties des chemins testé et corrigé conservent `execution_authorized=False`. Aucun dispatch ni effet partagé.

## Cause et correction minimale proposée

La déduplication se produit avant le calcul de frontière : `alternatives` est un dictionnaire indexé uniquement par `score`; `setdefault` conserve le premier `(witness, cost, transfers)` et élimine les autres plans ayant le même score. `choose` ne peut donc plus détecter qu'il existe plusieurs équipes fortes.

Correction minimale à examiner par le titulaire M03 : préserver l'identité de chaque témoin (clé d'option unique ou liste de témoins par score) jusqu'à la décision de préférence. Les scores égaux ne doivent pas effacer les alternatives distinctes. Ne pas introduire de tie-break implicite.

## Limites, gouvernance et suite

- Défaut démontré sur la composition locale des fonctions épinglées ; pas une qualification du package complet, des ressources réelles, du gate statistique réel, de S03 ou d'une mission.
- Aucun patch produit, aucune PR, aucun merge/rebase, aucune activation, aucun accès Oracle/Mac/Quant, aucun modèle, aucun droit ou coût ajouté.
- Aucun STOP, refus, opération bloquée ou masquée rejoué.
- L'identité GitHub utilisée est le même principal `fahimahmedb` que les autres rôles : ce commentaire de challenge n'est pas une APPROVE formelle par une identité GitHub distincte.
- R08 E03/D04 #7736426917 reste un sujet séparé ; ce lot ne le rejoue ni ne le clôt.

Prochaine action précise : titulaire M03 conserve la propriété du code, décide du correctif minimal, puis vérifie ce cas sur le package exact et ses tests. Transverse ne modifie pas le code titulaire.
