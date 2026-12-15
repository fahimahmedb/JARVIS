# R08 — S08 : qualification des changements d'objectif

**Verdict du lot :** PASS_SCOPE_R08_S08_OBJECTIVE_CHANGE_CLASSIFICATION_DEV_ONLY  
**Correction :** candidate contractuelle minimale, non appliquée.  
**Adoption :** PARK / UNKNOWN jusqu'à confirmation du contrat M03 sur Frame.changed.

## Objet et séparation

Lot indépendant du précédent S09 (delayed outcomes) et des claims R08 E03/D04, G01, allocation et science.discriminate. Il porte uniquement sur la rétention des artefacts terminés dans astra3.direction.revise.

Aucune modification de la branche du consommateur, de main ou d'ETAT. Aucun modèle, réseau, hôte, Oracle, projet réel, donnée privée, coût, permission ou activation.

## Sources primaires épinglées

| Source | Référence | Git blob |
|---|---|---|
| Astra III astra3/direction.py | commit 44661d5efa3892cd41492a4eeab87c9da9242ea4 | 61d6eabbecff8162b8d200904ca722630c398f1a |
| Astra III tests/test_direction.py | même commit | bb19d600b53b0bd2b034c426ec5c63eddad438a4 |
| Astra II astra2/board.py | commit 53dfe5207c9c647bb63bbaa8db9f4cb520ea57cd | aa826f34b8a307f5b45361a50b76690a3a000be7 |
| Astra II astra2/strategy.py | même commit | 37b5a6e3e5b631ede7cb9b7160a07f8571165e9e |

Le contrat Frame décrit objective comme une version incluant unités de valeur et de temps, critères et priorités. Le champ changed décrit les changements non résolus, non déjà réconciliés.

## Constat et contre-exemple

revise exige que old.objective et new.objective diffèrent, mais calcule modified à partir des seuls changements d'identité des cartes (evidence, parents, completed, admissible, fresh). Il ne distingue pas un changement de priorité d'un changement d'unité ou de critère.

Le test source pair() change explicitement objective en v2:units/slots, sans renseigner changed, puis test_goal_withdrawal attend que A reste retained. C'est correct si ce changement est seulement une priorité ; ce n'est pas garanti si unités ou critères ont changé.

Contre-exemple isolé : une carte A terminée et prouvée sous v1:hours/criteria-1 reste inchangée, tandis que le nouvel objectif est v2:slots/criteria-2. Le code original retourne CONDITIONAL_ONLY et conserve A, sans recheck. Si les critères ou unités ont réellement changé, cette conservation peut être invalide.

## Correction minimale candidate

Ajouter un paramètre explicite objective_change_kind :
- priority_only : conserve le comportement actuel ;
- criteria_or_units : marque les cartes comme modifiées et déclenche RECHECK des artefacts terminés ;
- valeur absente ou inconnue : UNKNOWN.

Cela rend l'hypothèse explicite sans créer de nouveau moteur ni mémoire. Le diff est candidat seulement ; aucun code Astra n'a été modifié.

## Vérification réellement exécutée

Commande : python3 -I -B -S witness.py  
Environnement : CPython 3.13.5.  
Résultat : 6/6 tests réussis, exit 0.

Cas :
- comportement original reproduit : objectif différent, carte inchangée, A conservée ;
- priorité seule explicitement attestée : A conservée ;
- unités/critères modifiés : A invalidée et RECHECK ;
- classification absente : UNKNOWN ;
- preuve de carte modifiée : RECHECK conservé ;
- STOP : STOP conservé.

Le harnais reproduit les corps de revise, fingerprint et impact épinglés ; le comparateur M03 est un stub DEV déterministe. Aucun board.review complet ni contrôleur natif n'a été exécuté.

## Challenge et décision

Le contre-exemple ne prouve pas à lui seul un défaut en production : si le contrôleur M03 renseigne toujours Frame.changed pour toute modification d'unité ou de critère, board.review peut déjà refuser le statut DEV_ADVICE et revise échoue alors fermé.

Décision : demander au titulaire M03 de confirmer cette garantie. Si elle est démontrée par le contrat et un test consommateur, NO_CHANGE_REQUIRED pour le code et corriger seulement la sémantique du fixture pair(). Sinon, intégrer la classification explicite et sa régression. R08 ne s'auto-approuve pas.

Aucun gain d'intelligence, aucune qualification N4/N5 et aucune capacité active ne sont revendiqués.

## Objets GitHub vérifiés

- witness.py — blob `74884e9f7c6ceda1b2a51902d72883703d196eb6`
- terminal.log — blob `95f553509c4afd9eb6a3d3ba54f3bf09fc3a09d4`
- candidate.patch — blob `f884019a02494a616dc92648ec13bbafca9b3d90`


## Reconciliation with existing R08 direction evidence (15 Dec 2026)

The earlier branch `support/r08-strategic-scope-7723314198` already uses `astra3.direction.revise` as a descriptive companion for admissible-scope and regret comparisons. This branch is a **complementary counterexample** about classifying objective-version changes before retaining completed work; it is not a separate consumer or an independent direction module. M03 should review both together against the same caller contract. Adoption remains PARK; do not duplicate the direction.revise integration work.
