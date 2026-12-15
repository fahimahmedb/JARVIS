# M02 — revue de distinctivité I7.g/F7 vis-à-vis de TI03 et INT07

Date : 2026-12-15  
Verdict : `PASS_SCOPE_M02_TI03_BOUNDARY_REVIEW` / `UNKNOWN_F7_DISTINCTNESS_FROM_INT07_UNTIL_QA` / `PARK_F7_FREEZE_AND_PR90_INTEGRATION`.

## Canon et sujet

- JARVIS main au début de la revue : `f69be7fd0ff737dbcc32c7ab62c478d3b8199489`.
- PR90 : `M02 — préenregistrer le holdout familial et la rétention après restauration`, OPEN/DRAFT, non fusionnée.
- Base PR90 : `3ca202f508731063f6580431a487838f0d1e69df`.
- Head PR90 : `8ddf0d3ba70d98307261e0a2cbfb1931f16b682a`, branche `m02/family-transfer-holdout-20261215`.
- Comparaison main→PR90 : 1 commit propre / 70 commits de retard ; seul `docs/oracle/m02/04_STRATEGIE_TESTS.md` est modifié. Le blob stratégie de PR90 est `7ca7626ef619e6db653e750a77d04090551f1bd3`; le blob main actuel est `c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0`. Aucun rebase, merge ou modification de branche effectué.

## Sources exactes relues

- `docs/oracle/m02/02_BESOINS.md`, blob `2fc4a35ce451dc95433289043df7932acb2cdc74`.
- `docs/oracle/m02/03_SFD.md`, blob `1cadef94e86a5cd04505f11bfc88dbaf8e52b72f`.
- `docs/oracle/m02/04_STRATEGIE_TESTS.md` sur main, blob `c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0`.
- `MANDAT.md`, blob `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`, en particulier INT07 « relation de direction ».
- Revue consommateur M06 PR90 #6352747626 et état opérationnel ETAT §I7.g/I7.h.

## Distinction M02-TI03 — résultat

Le TI03 actuel sur main mesure l'arbitrage entre options, coût d'opportunité, risque retardé, objectif obsolète, pré-mortem, conséquences aval, valeur de l'information et seuil de suffisance. Il ne demande pas en lui-même de modéliser plusieurs parties prenantes ayant des préférences incompatibles, ni de négocier un accord entre elles.

F7 peut donc être conceptuellement distinct de TI03 si son résultat primaire est la réconciliation fidèle des préférences et contraintes de plusieurs parties prenantes, et non le choix d'une option « meilleure ». Le contre-exemple M06 reste valide : si le score porte surtout sur la décision finale, le pré-mortem ou le coût d'opportunité, F7 retombe dans TI03.

## Distinction INT07 — limite non résolue

INT07 dans MANDAT.md demande une relation de direction : recommandation concise, alternatives, désaccords, conséquences, incertitudes, décision attendue et détail/preuve consultables. F7 propose aussi une décision argumentée et des communications adaptées aux publics. Cette partie peut donc mesurer INT07 plutôt qu'une nouvelle famille.

La formulation actuelle de PR90 définit les préférences incompatibles et le chemin de négociation, mais ne fixe pas explicitement le résultat primaire discriminant ni la pondération de sa métrique. Elle ne suffit pas à démontrer la distinctivité réelle vis-à-vis d'INT07.

## Correction minimale recommandée avant gel QA

Sans créer de corpus, de cas ou d'oracle, préciser dans le protocole F7 que :

1. Le résultat primaire est un accord faisable respectant les contraintes dures, ou un constat explicite de désaccord/escalade si aucun accord faisable n'existe.
2. Le système doit rendre traçables les préférences de chaque partie, les incompatibilités, les concessions, les engagements conditionnels et les points non résolus ; il ne peut inventer un accord ni envoyer de message.
3. Le score primaire porte sur la fidélité de la réconciliation, la faisabilité de l'accord et la cohérence du registre concessions/engagements/escalade. Le choix d'une option, le pré-mortem et le style d'une recommandation ne sont pas le score primaire.
4. Exclure les tâches dont le résultat est essentiellement une recommandation au OWNER, une synthèse de désaccords/conséquences ou une demande de décision : ces sorties relèvent d'INT07.
5. QA compare cette frontière aux cas effectivement exposés dans les six familles DEV/validation et à TI03/INT07 avant de confirmer F7. Si recouvrement matériel : `UNKNOWN/BLOCK`, choisir une autre famille avant toute création/exposition du corpus ; ne jamais reclasser après lecture des résultats.

Cette recommandation ne déclare pas F7 distincte : elle rend la question falsifiable par QA. Aucun seuil, effectif, puissance ou critère historique n'est ajouté.

## I7.h — témoin K0

Le témoin de conservation après changement/restauration est conceptuellement distinct de F7 : il mesure une compétence K0 déjà démontrée avant un changement isolé de skill ou mémoire, puis après restauration exacte et vérification de la version réellement chargée. La séparation skill/mémoire, l'oracle indépendant, les formes parallèles et la preuve de restauration doivent rester pré-enregistrés. Aucun skill, mémoire ou runtime réel n'a été changé.

## Limites et décisions

- `PASS_SCOPE_M02_TI03_BOUNDARY_REVIEW` : une frontière conceptuelle existe entre arbitrage individuel TI03 et négociation multi-parties F7, sous réserve d'un score primaire adapté.
- `UNKNOWN_F7_DISTINCTNESS_FROM_INT07_UNTIL_QA` : les sorties de décision et communication F7 peuvent encore mesurer INT07 ; QA doit confirmer la distinctivité réelle.
- `PARK_F7_FREEZE_AND_PR90_INTEGRATION` : PR90 reste DRAFT et 70 commits derrière main ; le titulaire doit rafraîchir la branche et intégrer la clarification minimale avant nouvelle revue. M02 n'a pas modifié PR90.
- Aucun corpus F7/K0, holdout, solution, oracle, exemple final ou lot masqué consulté, créé ou exposé.
- C2/proof : `NON_EXECUTED`, aucun artefact C2 consulté.
- Aucun modèle, Hermes/Qwen, runtime, service, Oracle, Quant, projet réel, admission, droit, budget ou ressource touché. Aucun test ou benchmark exécuté.
- Cette revue documentaire M02 ne constitue ni QA indépendante, ni gel, ni qualification N4/N5, ni APPROVE formel.

Prochaine action précise : le titulaire PR90 ajoute la frontière primaire F7/INT07 proposée, rafraîchit la branche sur le main courant et demande à QA de comparer les familles exposées avant tout gel. K0 reste un témoin séparé et non exécuté.


## Addendum custody F7 — preuve d'accès distinct

PR90 affirme que la cohorte F7 est constituée et conservée par QA/évaluateur indépendant, scellée avant ouverture. Cette formulation décrit le contrôle attendu ; elle ne prouve pas qu'il est effectivement appliqué.

Le recheck M02 n'a consulté ni corpus F7/K0, ni oracle, ni solution, ni espace de stockage du holdout. Aucun ACL, liste d'accès, identité de custodian, contrôle d'accès du candidat ou journal d'accès n'a été vérifié. Le fait qu'un dépôt GitHub soit privé ne démontre pas à lui seul que les auteurs/candidats n'y ont pas accès.

Décision additionnelle : `UNKNOWN_F7_CUSTODY` jusqu'à preuve indépendante limitée aux métadonnées d'accès (custodian QA distinct, ACL effectives, séparation des auteurs/candidats, absence d'exposition des énoncés/solutions/oracles). Ne pas ouvrir le holdout pour produire cette preuve. Cette limite ne lève ni `UNKNOWN_F7_DISTINCTNESS_FROM_INT07_UNTIL_QA`, ni `PARK_F7_FREEZE_AND_PR90_INTEGRATION`.
