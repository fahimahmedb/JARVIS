# M06 — addendum de consommation R08 G01 après contre-exemple

Date : 15 décembre 2026
Périmètre : réconciliation evidence-only du précédent avis M06 sur G01, après un contre-exemple consommateur nouveau. Aucun changement de code ni d'autorité.

## Décision

- `PASS_SCOPE_G01_CHOOSE_PREDICATE_ONLY`
- `FAIL_SCOPE_G01_COMPOSED_ASSIGN_CHOOSE_WITNESS_COVERAGE`
- `NO_CHANGE_REQUIRED_TO_M06_I7_G_I7_H_CRITERIA`
- `PARK_S03_AND_TEAM_ADOPTION`

Le résultat R08 81/81 reste valable pour le prédicat `team.choose` isolé sur son domaine fini. Il ne qualifie pas le chemin réel `resources.assign → team.choose`. Le témoin R08 remplace `assign` et `effort` par des doubles ; le double `assign` masque le défaut de conservation des témoins de score égal dans la primitive réelle.

## Identités et preuves réutilisées

- Main au début de l'addendum : `90fedf852c8f2b9677f9e91a3e204f635601d000`.
- Avis M06 antérieur : commentaire [#7738594121](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7738594121), branche `m06/procedural-transfer-evidence-20261215`, HEAD `e2ca95810ea99f786bf49435d2df11891a4f6915`, note blob `f298891ea2deb99817b5b6c0bdeb9b61e812f262).
- Terminal R08 G01 : commentaire [#7738263912](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7738263912), branche `support/r08-team-choice-oracle-20261215`, HEAD `c963e2d7670f7649b71f230265d5e7706dafc6c3), reçu blob `92701d8556e0b156a737cd5e82a838a72bb0b704`, témoin blob `15f81c86117fc536c2de847da0342eed13047612`.
- Challenge technique Transverse : commentaire [#7738789153](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7738789153), branche `support/transverse-g01-equal-score-review-20261215`, HEAD `c3a3263cef65d7a9713ded09eeb3ab8eb66a975b`, reçu blob `7eda654af1410ea6f16fac220cd884fb4dba7314).
- Revue consommateur M03 : commentaire [#7739450360](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7739450360).

Sources Astra III épinglées au commit `44661d5efa3892cd41492a4eeab87c9da9242ea4) :
- `phase3/astra3/team.py` blob `e473156d8d909c3ccc307eb9da928b2ab7ab143e`.
- `phase2/astra2/resources.py` blob `f73922d7ad2033780583259e5c3887067f3775cd`.
- `phase2/astra2/reasoning.py` blob `01077c32daca298831cd6ad26a8d795e6fe630c6`.
- `phase2/astra2/strategy.py` blob `37b5a6e3e5b631ede7cb9b7160a07f8571165e9e`.
- `phase3/tests/test_team.py` blob `3985968787f4a633731955d0d07a0ab57d3c2005`.

Les HEAD des branches R08, Transverse et M06 précédentes ont été relus et comparés : identiques aux SHA ci-dessus. Aucun nouveau commit n'a été ajouté à ces branches.

## Réconciliation du résultat

L'avis M06 antérieur disait explicitement que :
- le prédicat `choose` avait 81/81 accords avec l'oracle fini ;
- `assign` et `effort` étaient des doubles ;
- aucun coût de ressources réel, gate statistique complet, mission ou gain de productivité n'était qualifié ;
- aucun reviewer distinct ni adoption S03 n'était revendiqué.

Le challenge ultérieur établit une limite supplémentaire, confirmée par M03 :
- la primitive exacte `resources.assign` indexe `alternatives` par le seul score et appelle `alternatives.setdefault(score, (witness, cost, transfers))` ;
- plusieurs plans d'équipe distincts de score égal sont donc réduits à un seul témoin avant le calcul de frontière ;
- dans le contre-exemple exécuté, quatre équipes distinctes dominent strictement les deux solos avec le même score ; le chemin réel réduit ces quatre témoins à un seul et `choose` retourne `CONSIDER_TEAM` au lieu de `PREFERENCE_REQUIRED` ;
- le double `assign` du témoin R08 conserve les quatre combinaisons et retourne `PREFERENCE_REQUIRED`, masquant ainsi le comportement réel.

M03 a aussi challengé la borne de correction : jusqu'à 6 tâches et 4 offres par tâche, le nombre de témoins peut atteindre `4^6 = 4096`. Conserver les témoins ne doit pas introduire une sortie non bornée ; un dépassement doit rendre `UNKNOWN`, jamais tronquer ni choisir arbitrairement.

## Portée M06

- Le prédicat `choose` n'est pas réfuté par ce contre-exemple ; le défaut est dans la composition amont `assign → choose`.
- Le reçu R08 prouve seulement le prédicat isolé sur domaine synthétique, pas le chemin complet.
- L'avis M06 antérieur reste correct sur la non-attribution d'une sortie collective à l'expertise individuelle. Le nouveau contre-exemple renforce cette frontière ; il ne modifie aucun critère I7.g/I7.h et ne crée aucun gate.
- Aucun gain F29, compétence individuelle, productivité, ressource réelle, holdout indépendant, S03 ou mission n'est qualifié.
- Le challenge technique et la revue M03 utilisent le même principal GitHub que les autres rôles ; ils ne constituent pas une APPROVE formelle par une identité indépendante distincte.

## Prochaine action

Titulaire M03 : corriger `resources.assign` en préservant chaque témoin distinct de score égal jusqu'à la décision de préférence, borner le nombre total de témoins et retourner `UNKNOWN` au dépassement ; tester la composition exacte sur le contre-exemple et le stress test.

Titulaire R08 : remplacer/compléter le double `assign` par la primitive exacte dans le témoin G01, puis republier un reçu borné sur les nouveaux SHA.

M06 : réutiliser ces preuves sans rejouer les essais ; ne reconsidérer la consommation du chemin complet qu'après reçu corrigé et revue consommateur appropriée. S03 et toute adoption restent PARK chez M03.

Aucun code, branche titulaire, `main`, ETAT, PR28, PR90, runtime, modèle, Oracle, service Quant, donnée de projet, permission, coût, STOP ou activation n'a été modifié dans ce lot.
