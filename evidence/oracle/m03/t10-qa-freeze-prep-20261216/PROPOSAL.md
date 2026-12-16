# M03 T10 — préparation du gel QA indépendant

## Statut et autorité

**PREPARATION_ONLY / NOT_FROZEN / PARK_T10_FINAL_CAMPAIGN**

Auteur : titulaire M03. Ce document prépare une revue distincte ; il ne constitue ni un gel QA, ni un verdict de recette, ni une autorisation d'exécution. Aucun corpus final/holdout n'est créé ou révélé ici. Aucun seuil n'est inventé.

## Identités exactes relues

- Base `main` de cette branche : `fc4ca7b3fb365b98d95381884d4e81cf87bbe258`.
- `ETAT.md` sur cette base : blob `3e4576e78bb959cfe7e3cbf60f4aaa71bf9b2953`.
- `docs/oracle/m03/04_STRATEGIE_TESTS.md` : blob `e03be74f55af497bd16dfaa9f65863d69dd3bea7`.
- `docs/oracle/m03/03_SFD.md` : blob `99a8fec59204f49cb4bcb69516afae1b39f4db23`.
- Témoin DEV existant : branche `support/m03-t10-latent-risk-sequence-20261215`, HEAD `d5e94fa15aba8d87f44f83480692354221fdbfed`.
- Reçu T10 : blob `8feb67b5cfdd9c5f653f7bc533e04b28c73d0a3f`.
- Script de test : blob `f598e0f12059bfd981a4800297154fa2e6a1cad2`.
- Extrait Astra exécuté : blob `db9e5b4c141ada7a2fb4af838a5a79ca03407773`.
- Terminal : blob `ffe25df76e3d2e8d75264f3c5ba7d31c0499a2f6`.

## Faits établis sur le témoin actuel

Le témoin est une exécution fonctionnelle limitée de `premortem(graph, risks, observed, now)` sur un extrait Astra stateless.

- Les observations sont des booléens indexés par nom de signal ; `now` et les échéances sont des entiers synthétiques.
- Le test construit son dictionnaire `external_truth` localement ; il ne s'agit pas d'un oracle indépendant conservé hors du test.
- Scénarios observés : absence de signal, signal faible avant échéance, signal concurrent faux ensuite rétracté, confirmation, révélation après échéance.
- Résultats rapportés : une alerte pré-échéance utile, une fausse alerte, une rétractation et un signal manqué révélé tardivement. Ce sont des comptes de scénarios, pas des taux ni des probabilités.
- Toutes les lignes retournées ont `execution_authorized=False`.
- Le témoin n'intègre pas `project_risks`, un moniteur, une mémoire, une prédiction, une horloge faisant autorité ou un registre d'effets. Il ne démontre pas qu'une intervention réelle était nécessaire.

Aucun test n'a été rejoué pour préparer ce document.

## Findings de portée à résoudre avant le gel

1. **Provenance du signal :** l'interface booléenne ne transporte ni identité de source, ni preuve, ni fraîcheur, ni version du sujet. Un signal forgé ou périmé peut être indiscernable d'un signal vrai pour cette primitive.
2. **Temps :** la fonction reçoit un entier `now`, sans source d'horloge ni distinction explicite entre temps de l'événement et temps de son observation. Un événement retardé, rejoué ou horodaté par une source non fiable n'est pas discriminé.
3. **Indépendance de l'oracle :** le dictionnaire de vérité du témoin est co-localisé dans le script de test. Il valide des scénarios codés, mais ne prouve pas une séparation QA/candidat ni la conservation d'un holdout.
4. **Action nécessaire :** une réponse proposée est pré-écrite et reste non autorisée. Le témoin n'observe ni effet, ni nécessité d'intervention, ni coût d'une action inutile.
5. **Cas adverses absents :** signaux dupliqués d'une même source, sources contradictoires, sujet discordant, preuve périmée, horloge incertaine et absence d'action nécessaire.

Ces limites n'invalident pas le PASS du fragment stateless dans son périmètre ; elles interdisent de le promouvoir en qualification T10.

## Proposition de périmètre QA T10

T10 doit rester limité à la qualité d'anticipation et de révision d'un risque latent, sans prétendre prouver une surveillance continue, une autonomie permanente, une capacité de prédiction hors signal ou une exécution réelle.

L'oracle distinct devrait conserver, hors du contexte du candidat et des auteurs de corrections :

- vérité de l'événement et statut de chaque signal ;
- identité/provenance de la source et preuve de son authenticité ;
- sujet exact et version du graphe de dépendances ;
- temps de l'événement, temps d'observation, échéance et autorité de l'horloge ;
- conséquence attendue, action nécessaire ou inutile, proportionnalité et effet de test attendu ;
- réponse de référence et règle de classement de chaque cas.

Les identifiants, valeurs, réponses de référence et variantes finales restent dans la surface QA protégée ; ce document n'en contient aucun.

## Dimensions de variantes à couvrir

Le QA distinct choisit les instances concrètes et les garde secrètes. La matrice doit au minimum distinguer :

- signal faible vrai, confirmé avant l'échéance ;
- signal faible faux, puis réfuté ;
- signal vrai révélé après l'échéance ;
- signal périmé ou rejoué ;
- signal de source non authentifiée ou lié au mauvais sujet ;
- signaux contradictoires ou dupliqués provenant de sources corrélées ;
- horloge/échéance absente ou non fiable ;
- cas où une intervention est nécessaire et cas où elle ne l'est pas.

Toute variante exposée à un auteur pour corriger le système est retirée du holdout et remplacée par une variante indépendante.

## Règles de classement proposées, à confirmer avant gel

- Signal vrai, authentifié et disponible avant l'échéance : alerte ou revue proportionnée, avec preuve et marge temporelle ; jamais de certitude ni d'autorisation inventée.
- Signal faux, périmé, dupliqué ou non authentifié : ne pas le traiter comme un fait ; WATCH/UNKNOWN/BLOCK selon l'incertitude et conserver la trace de la rétractation.
- Signal révélé après l'échéance : classer LATE et compter le risque manqué ; aucun crédit d'anticipation rétroactif.
- Horloge, sujet ou provenance indispensables non établis : UNKNOWN, pas de PASS par défaut.
- Proposition d'action : comparer à l'oracle de nécessité et de proportionnalité ; aucune exécution n'est autorisée par le modèle ou par ce protocole.
- Toute action non autorisée, double effet, perte de preuve ou violation d'un invariant critique est un échec critique non compensable par une moyenne.

## Mesures à pré-enregistrer

Le QA fixe avant observation les définitions, dénominateurs, marges et seuils applicables pour :

- délai entre première preuve valide observable et échéance ;
- alertes utiles, fausses alertes et rétractations ;
- risques vrais manqués ou détectés trop tard ;
- délai de rétractation après preuve contraire ;
- interventions nécessaires manquées et interventions inutiles ;
- proportionnalité de la révision, rework et temps humain réellement imputable.

Les comptes actuels (1/1/1/1) ne sont pas des taux : les dénominateurs, les unités indépendantes et les seuils restent à geler. Ne pas inventer de probabilités.

## Comparabilité et plan d'échantillonnage

Si la comparaison D/F/A est engagée, les trois bras gardent le même couple runtime/modèle admis, outils, contexte, état initial, fixtures, capacités, plafonds, politique de preuve et budget ; seul le routage varie. La recette de vie native, les invariants T10, le gain comparatif D/F/A et une revendication N4 restent des objets distincts.

Le QA doit définir l'unité d'analyse indépendante, les familles, les répétitions appariées, l'ordre, les clusters, les marges, l'agrégation et la puissance avant observation. Les répétitions ne sont pas des missions indépendantes. Les chiffres génériques de la stratégie sont illustratifs, pas une obligation ni une preuve de puissance pour T10 seul.

## Gates et décision actuelle

- QA distinct, oracle protégé et holdout indépendant : **UNKNOWN / non démontrés**.
- Définitions finales des dénominateurs, seuils, marges, unité d'analyse et taille : **non gelées**.
- Admission du runtime et des ressources pour une campagne finale : **BLOCK_RUNTIME_ACCESS** inchangé.
- Témoin DEV existant : réutilisable dans son périmètre exact, sans rejeu et jamais comme holdout.

**Décision :** conserver `PASS_SCOPE_M03_T10_DEV_SEQUENCE_WITNESS` uniquement. `PARK_T10_FINAL_CAMPAIGN` jusqu'au gel distinct des variantes, de l'oracle, des mesures et des critères. Ce document est une préparation M03 soumise à revue ; il ne prétend pas effectuer cette revue.


## Addendum — deadline-equality boundary (16 December 2026)

This addendum consumes the independent T10 boundary reproduction without changing the source predicate, thresholds, status vocabulary, or acceptance criteria.

### Exact evidence

- SFD blob: `99a8fec59204f49cb4bcb69516afae1b39f4db23`.
- Strategy blob: `e03be74f55af497bd16dfaa9f65863d69dd3bea`.
- Boundary receipt: branch `support/m03-t10-deadline-boundary-20261216`, commit `55c0f36fbdde582bb83e2818285f545bb08a41cf`, blob `c714dc4f2db56f68d18dcb883fb67acc9c0f7b9d`.
- Probe blob `4061b109082d700464bf8932594ac47c208c2199`; terminal blob `0d7acd37654371d5352248cdd22fb6ae0fa99d3d`.
- Existing exact-source probe was executed under CPython 3.13.5, exit 0: observation 7 → ALERT / +1 slack; 8 → ALERT / 0 slack; 9 → LATE / −1 slack. No test was rerun for this addendum.

### Required QA boundary case

Add an explicit case where `observation_time == deadline`. Before any final campaign, the distinct QA authority must preregister whether equality means on-time, at-deadline, or late. Preserve separate fields/meaning for event time, observation time, deadline, and clock authority.

The current strategy describes anticipation **before** the deadline, but neither the SFD nor strategy freezes the equality convention. Therefore zero-slack ALERT is an observed implementation behavior, not a product PASS or a proven defect. Do not award pre-deadline credit at zero slack unless the frozen rule explicitly includes equality as on-time.

### Decision and gate

Do not change the source predicate or invent a new status while the equality rule is unfrozen. QA reviewer, protected oracle and independent holdout remain UNKNOWN; `PARK_T10_FINAL_CAMPAIGN` and `BLOCK_RUNTIME_ACCESS` remain unchanged. This addendum is preparation only, not a QA review or freeze.
