# R08 — proposition de décision : unité d'indépendance du holdout

Date : 2026-12-16  
Statut : `PROPOSAL_NOT_OWNER_DECISION` / `NO_NEW_TEST_NO_REPLAY` / `INFERENCE_UNKNOWN_UNTIL_UNIT_AND_BASIS_ARE_ADMITTED`.

## Canon et preuves épinglés

- JARVIS `main` au démarrage : `7ed9779fe28603d46181c833bfabf19049e8627d` ; `ETAT.md` blob `b3e5185b13dc68e1aa201024f576fc963dfe7279`.
- R08 producteur : branche `support/r08-mixed-cohort-veto-20261216` @ `298a9658ccbe6b3f888354027f40c641e24c4ded`, reçu `evidence/r08/mixed-cohort-veto-20261216/RECEIPT.md` blob `f936162493ffacc20fb0d4e39493b4c7941d308e`.
- Fragments exacts du snapshot Astra `44661d5efa3892cd41492a4eeab87c9da9242ea4` : `evidence.pyfrag` blob `2017400e576fdba875828985c008c2f082e07ab8`, `learning.pyfrag` blob `b309c414a7574c3353586c3f979a07d4dd4b4063`, `strategy.pyfrag` blob `b87b73c18389157c0b8dd3d2f1ace903921c953e`.
- Contre-exemple M06 déjà exécuté, non rejoué : branche `m06/r08-mixed-cohort-targeted-counterexample-20261216` @ `5b05fe11bea9641116adb4a17cef9613d01525ba`, reçu blob `3fcc21dd5a27afbffec2fd7866c93060606717c2`.
- Réconciliation : le `ETAT.md` courant demande explicitement à R08/M02 de définir l'unité d'indépendance, puis à M06 de consommer un nouvel artefact propriétaire. Les revues M06 précédentes sont des contrôles consommateurs utiles, mais le canon note qu'elles proviennent du même principal connecté : elles ne constituent pas deux validations indépendantes.

## Faits établis par le code et les reçus

1. `Episode.origin` est commenté « independent parent, not attempt id ». `derive` refuse les `origin` dupliqués dans discovery.
2. `transfer` initialise `used` avec les origins de discovery, refuse tout origin déjà vu, puis ajoute chaque origin du holdout à `used`. L'unicité d'origin dans le holdout est donc contrôlée.
3. `transfer` refuse qu'une famille du holdout apparaisse dans discovery, mais ne mémorise pas les familles déjà rencontrées dans le holdout. Deux origins distincts peuvent donc porter la même famille.
4. `tail` est documenté comme un test sur des « independent fixed cases ». `validate` appelle `tail(len(avoided), errors, 1/20)` si les entrées appelantes `independent=True` et `frozen=True`, et si aucun cas critique n'est présent.
5. Le contre-exemple M06 déjà exécuté confirme le comportement : deux lignes holdout avec origins distincts et une même famille inventée sont acceptées par `transfer`; le contrôle positif qui réutilise une famille de discovery est rejeté.
6. `independent=True` et `frozen=True` sont des booléens fournis par l'appelant. Ni ces flags, ni les commentaires du code, ni la distinction nominale entre `origin` et `family` ne prouvent la provenance ou l'indépendance réelle.

Aucun des trois cas R08 existants n'est rejoué. Le présent artefact n'ajoute pas un quatrième test.

## Les unités ne sont pas interchangeables

| Unité candidate | Sens | Condition pour une inférence défendable |
|---|---|---|
| Attempt / exécution | Répétition d'une mesure ou tentative | Ne doit pas être comptée comme une nouvelle unité indépendante sans justification. |
| Origin / parent | Parent indépendant déclaré par le modèle de données | Il faut une preuve de génération/provenance établissant que deux origins distincts sont indépendants, y compris si leurs familles coïncident. Le commentaire source seul ne suffit pas. |
| Family / cluster | Groupe de lignes susceptibles de partager une cause ou une lignée | L'unité statistique devient la famille ; les résultats doivent être agrégés au niveau famille ou une seule unité préenregistrée doit être retenue par famille. |

Le code actuel mélange deux responsabilités : `origin` porte l'unité utilisée par le dénominateur de `tail`, tandis que `family` sert de garde anti-fuite discovery/holdout. Cette garde n'est pas une correction de dépendance intra-famille.

## Options à trancher par M02 / OWNER

### A — Inférence au niveau origin

Admissible uniquement si le propriétaire fournit un artefact de provenance démontrant que chaque `origin` est un parent indépendant, non une tentative, et que deux origins distincts restent indépendants même lorsque leurs labels `family` coïncident. Le dénominateur de `tail` doit alors être le nombre d'origins indépendants. Les familles restent une garde de fuite séparée.

### B — Inférence au niveau family

Admissible si les familles représentent les clusters de dépendance. Il faut alors préenregistrer une agrégation de toutes les lignes d'une famille en un résultat familial, ou sélectionner une seule unité par famille selon une règle gelée ; le dénominateur statistique devient le nombre de familles. L'unicité/disjonction des familles discovery/holdout doit être contrôlée, et les doublons intra-holdout doivent être agrégés ou rejetés.

### C — Unknown / descriptif tant que la preuve manque

C'est le statut prudent actuel. Tant qu'aucune unité et aucun fondement d'indépendance ne sont admis, ne pas interpréter le p-value comme une inférence : conserver `conditional_p=None` ou un statut `DESCRIPTIVE/UNKNOWN`, et aucune promotion. Un flag appelant ne peut pas remplacer la preuve.

## Recommandation R08 — sans préempter la décision propriétaire

Les éléments disponibles ne démontrent ni A ni B. Le commentaire `origin: independent parent` suggère l'intention de conception, mais ne prouve pas la génération indépendante des origins. Le label `family` signale un regroupement, mais ne prouve pas à lui seul une dépendance statistique. La seule position défendable en l'état est donc C.

Si M02 peut produire la provenance des parents et démontrer l'indépendance des origins, A pourra être évaluée. Sinon, M02 devra choisir B et fournir un protocole d'agrégation familiale préenregistré. R08 ne choisit pas à la place de M02 et ne modifie aucun seuil ni test.

## Décision attendue du propriétaire

**Question unique :** existe-t-il un artefact de provenance qui démontre que des `origin` distincts sont des parents statistiquement indépendants, même lorsque leur `family` est identique ?  
- Si oui : le référencer et faire examiner l'hypothèse A par M06.  
- Si non : retenir provisoirement C, puis faire préenregistrer par M02 l'unité family et sa règle d'agrégation avant tout nouvel usage inférentiel.

## Limites et non-changements

Cette proposition n'est ni un contrat accepté, ni une correction de source, ni une validation scientifique indépendante. Aucun code Astra, schéma, seuil, corpus, holdout réel/masqué, modèle, runtime, Oracle, Quant, projet réel, permission, dépense, service, activation, `main`, `ETAT.md` ou STOP n'est modifié. C2 reste `STOP/NON_EXECUTED`; N4/N5 restent `BLOCK`. L'adoption reste PARK.
