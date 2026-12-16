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
