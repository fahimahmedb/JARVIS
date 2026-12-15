# R08 — S09 : classification d'un risque prévenu

**Verdict du lot :** PASS_SCOPE_R08_S09_PREVENTED_RISK_COUNTEREXAMPLE_DEV_ONLY  
**Correction :** candidate minimale, non appliquée.  
**Adoption :** PARK — sémantique du champ Outcome.needed à confirmer par M03/M06.

## Objet et séparation

Lot de recherche appliquée indépendant des claims R08 E03/D04, G01, allocation et science.discriminate. Il examine uniquement le calcul descriptif astra3.direction.delayed et son appel à astra2.evaluation.trajectory.

Aucune modification de la branche du consommateur, de main ou d'ETAT. Aucun modèle, réseau, hôte, Oracle, projet réel, donnée privée, coût, permission ou activation.

## Sources primaires épinglées

| Source | Référence | Git blob |
|---|---|---|
| Astra III astra3/direction.py | commit 44661d5efa3892cd41492a4eeab87c9da9242ea4 | 61d6eabbecff8162b8d200904ca722630c398f1a |
| Astra III tests/test_direction.py | même commit | bb19d600b53b0bd2b034c426ec5c63eddad438a4 |
| Astra II astra2/evaluation.py | commit 53dfe5207c9c647bb63bbaa8db9f4cb520ea57cd | 12b8d1c297594f691a1350aa58c685b1d6af3fb7 |
| M03 S09 m03_risk_handoff.py | main au relevé | 8ddc97904780cf6a3fbf59ab754713c2a443b08a |

Le rapport synthétique du test reproduit la forme DEV_GRAPH_ONLY / DEV_RISK_ADVICE_ONLY consommée par delayed. Le test n'exécute pas le contrôleur M03 ni la base native.

## Hypothèse falsifiable

Si Outcome.needed=True signifie qu'une intervention était effectivement justifiée pour ce risque, alors l'absence de matérialisation de l'événement après une intervention nécessaire ne peut pas être classée automatiquement comme une fausse alerte.

Le code actuel construit trajectory avec event=ref.present. La fonction trajectory compte alors false_alarm = alarm and not event, sans tenir compte de needed ni de l'intervention.

## Contre-exemple exécuté

Une alerte ALERT précède la date limite. Le résultat indépendant est :

- present=False : aucun événement observé à la clôture ;
- needed=True : intervention jugée nécessaire ;
- intervention=True : intervention effectivement réalisée.

Résultat du code actuel : false_alarm=1, unnecessary_escalation=0. Il assimile donc ce cas au témoin de fausse alerte, alors que le verdict indique qu'une intervention était nécessaire.

Un second cas (needed=True, intervention=False, present=False) est également compté false_alarm=1 tout en comptant missing_escalation=1.

## Correction minimale candidate

Le diff joint :
1. conserve event_present=ref.present ;
2. expose séparément prevented et need_without_intervention ;
3. utilise ref.present or ref.needed comme indicateur de risque pour le diagnostic trajectory.

Cette correction ne doit être retenue que si M03 confirme que needed est une adjudication indépendante de la nécessité de mitigation pour ce risque. Si cette sémantique n'est pas garantie, ne pas appliquer le diff : enrichir d'abord le contrat d'issue avec un champ explicite prevented ou risk_positive, fourni par le consommateur et lié à la même observation. À défaut, le cas reste UNKNOWN, pas une fausse alerte.

## Vérification réellement exécutée

Commande : python3 -I -B -S witness.py  
Environnement : CPython 3.13.5.  
Résultat : 7/7 tests réussis, exit 0.

Contrôles :
- trois cas historiques (événement réel, fausse alerte, risque manqué) : sorties identiques avant/après ;
- risque prévenu (present=False, needed=True, intervention=True) : faux positif actuel reproduit, faux positif supprimé par la candidate ;
- besoin sans intervention : missing_escalation=1, pas de fausse alerte ;
- besoin sans signal : missed_risk=1 et missing_escalation=1 ;
- absence d'indépendance ou de gel : UNKNOWN conservé.

Le premier lancement du harnais avait un paramètre as_of incohérent pour le cas revealed=9 et a échoué ; le fixture a été corrigé puis le run isolé final a passé 7/7. Le log final est celui du run -I -B -S, sans avertissement de démarrage.

## Limites et prochaine consommation

- Le témoin est synthétique, à un risque, et n'est pas une validation complète du package Astra III.
- Les corps de delayed et trajectory ont été reproduits dans un harnais isolé ; aucune suite complète test_direction n'a été revendiquée.
- La sémantique normative de Outcome.needed n'est pas documentée dans le type actuel : UNKNOWN jusqu'à confirmation M03.
- La revue doit être distincte de l'auteur R08. M03/M06 peuvent confirmer le sens de needed, puis le titulaire peut accepter, adapter ou rejeter le diff.
- Aucun gain d'intelligence, aucune qualification N4/N5 et aucune capacité active ne sont revendiqués.

## Objets GitHub vérifiés

- witness.py — blob `93d05bad94ed958f6125df82c52b286ff75f8822`
- terminal.log — blob `ba4f95a26e3785fc62570777149cacb3a8ab43fe`
- candidate.patch — blob `931c6cb680b1b3efad61d86b2bfa45e1a99668e9`

Ces identités sont les blobs réellement relus sur le commit de support ; aucun manifeste SHA-256 local n'est revendiqué.


## Reconciliation with existing R08 S09 evidence (15 Dec 2026)

The earlier branch `support/r08-censored-risk-7735088286` already tests the same `astra3.direction.delayed` / `astra2.evaluation.trajectory` consumer, with censored-risk bounds. This branch is a **complementary counterexample** about classifying an intervention judged necessary when the event is not observed; it is not a new independent consumer or a replacement for the censored-risk bounds. Treat both as one S09/TI08 evidence family for distinct review, keep adoption PARK, and do not duplicate the delayed() integration work.
