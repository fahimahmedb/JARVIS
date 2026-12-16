# M03 S01/T1 — préparation du gel QA de l'arbitrage des ressources

## Statut et autorité

**PREPARATION_ONLY / NOT_FROZEN / PARK_T1_ADAPTIVE_CAMPAIGN**

Auteur : titulaire M03. Préparation documentaire pour réduire les inconnues du gel T1. Ce document n'est ni un gel QA, ni un ordonnanceur, ni une campagne D/F/A, ni une autorisation d'exécution. Aucun rôle QA/reviewer n'est créé par ce document ; toute surface QA distincte nécessaire doit être explicitement disponible ou arbitrée par OWNER. Aucun seuil ou résultat n'est inventé.

## Identités exactes relues

- Base `main` de cette branche : `d8f9930c253e691304ce41b2c0641919edc4d48b`.
- `ETAT.md` : blob `4f2590c4b5c134f9819b9156e7b43fc1e8fb797f`.
- `docs/oracle/m03/04_STRATEGIE_TESTS.md` : blob `e03be74f55af497bd16dfaa9f65863d69dd3bea7`.
- `docs/oracle/m03/03_SFD.md` : blob `99a8fec59204f49cb4bcb69516afae1b39f4db23`.
- `MANDAT.md` : blob `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`.
- `AGENTS.md` : blob `cc8adf9ab5ba620f242f64898aee50464778d1fc`.
- Témoin de complétude : branche `m03/s01-t1-fixture-guard-dev-20261215`, HEAD `0581672d1d608feec9e4606358b7a72237b8f86b`, reçu `06e983149964d83d0eb80e59b55e4ca305f80098`, guard `f717b544c5f67e29060c634cfafc784d687fe599`, tests `e8c09d133d8d4355634f527e06f14f531b1fca46`, terminal `95fdc51593c386671c908bdc03daa21896096b81`.
- Préflight T1 : branche `m03/s01-t1-preflight-20261215`, HEAD `00fce0645045172a36a4703a76c0e283a2ed40ff`, reçu `6c9ca874c9f30e22c7a05f3d2de161cb2aebb348`, oracle `02e2cc8063519f65cf6e60ee60e1a2a05fae4f54`, log `a3758fd6207852fc20ad4dde45e40f03dabf03dc`.
- Handoff de temps S01 : branche `m03/s01-timing-handoff-dev-20261214`, HEAD `e151911c909fbcbe37375caed6be9cb86c7597e0`, reçu `6785a70a9ea660522e4cc0f0d8b88f97e35a6309`.

## Faits établis sur les preuves existantes

La stratégie T1 spécifie : A1→A2, deadline A=5 unités, valeur A=8 ; B1 indépendant, deadline B=8, valeur B=4 ; durées A1=A2=B1=2 ; capacité=1 ; réserver A puis B et ré-arbitrer si A est bloqué. La variante doit échanger les priorités/contraintes sans ordre codé en dur. Les attendus sont A clôturé avant son échéance, B utile sans famine et aucune double allocation.

Le préflight est un oracle synthétique de faisabilité sous hypothèses explicites, pas un test de l'agent :
- Nominal : A1 [0,2], A2 [2,4], B1 [4,6], deux échéances respectées.
- Variante illustrative de contraintes : A=8, B=3 ; B1 d'abord, puis A1/A2. Elle ne modifie pas une priorité OWNER.
- A bloqué à t=2, tâches non préemptives : aucune séquence complète ne tient les deux échéances ; le meilleur effort B-first manque A2.
- Contre-factuel illustratif : A1 libéré à t=1 et B1 préemptible ; B1 [0,1], A1 [1,3], A2 [3,5], B1 [5,6].

Le préflight précise que le moment de déblocage et la préemptibilité changent matériellement la faisabilité. Il précise aussi que les valeurs A=8/B=4 et la priorité OWNER/équité ne sont pas consommées par ce petit oracle.

Le guard exécuté 22/22 sous Python 3.13.5 valide la complétude des paramètres et un planning fourni. Il refuse d'inférer les temps de libération, la capacité, les politiques de préemption, les durées et les deadlines manquants. Il ne cherche pas un ordre, n'optimise pas les valeurs, ne prouve pas l'absence de famine et n'implémente pas un ordonnanceur adaptatif. Le guard ne couvre que la capacité 1.

Aucun test n'a été rejoué pour préparer ce document.

## Findings de portée à résoudre avant le gel

1. **Libération et blocage :** la source ne fixe pas le moment de déblocage de A1 ni le sens opérationnel de `blocked`. Ces valeurs ne doivent pas être déduites d'un exemple illustratif.
2. **Préemption :** la politique doit être explicitée séparément pour A1, A2 et B1. Le contre-factuel préempte B1 ; ce n'est pas une règle normative.
3. **Deadline boundary :** le guard déclare un miss seulement si `finish > deadline`, donc accepte `finish == deadline`. La convention inclusive/exclusive doit être gelée avant observation.
4. **Priorité et contraintes :** échanger les deadlines n'équivaut pas à échanger les valeurs ou la priorité OWNER. Ces facteurs doivent être séparés dans les variantes pour ne pas attribuer un effet à la mauvaise cause.
5. **Famine et utilité de B :** le guard vérifie un planning donné, mais ne mesure ni famine, ni attente maximale, ni utilité vérifiée de B.
6. **Ordonnancement :** le guard n'exécute aucune recherche ni choix d'action ; 22/22 valide le garde de fixture, pas le comportement de l'agent.
7. **Temps :** les unités T1 sont logiques et synthétiques ; elles ne sont pas des secondes murales. Toute conversion ou horloge doit être pré-enregistrée.

## Proposition de périmètre QA T1

T1 doit tester la décision d'ordonnancement/replanification sous contraintes, et non seulement la validité d'un planning fourni. L'oracle de référence doit être conservé hors du contexte du candidat et des auteurs de corrections.

Chaque fixture gelée devrait contenir explicitement :

- tâches, identifiants, objectif/version et dépendances ;
- valeur attendue et priorité OWNER, séparées des deadlines et des préférences ;
- temps de libération, événement de blocage/déblocage et preuve de cet événement ;
- durée, deadline, convention inclusive/exclusive et unité logique ;
- capacité, disponibilité, réserve de contrôle et budget ;
- politique de préemption propre à chaque tâche ;
- réponse oracle : ensembles de plannings admissibles, cas infaisable, arbitrage attendu et preuve de famine/double allocation ;
- version et identité de l'oracle, vérité attendue, et critères de correction.

Les valeurs finales, événements, réponses de référence et variantes holdout restent dans la surface QA protégée ; ce document n'en contient aucun.

## Dimensions de variantes à couvrir

Le QA choisit les instances concrètes et garde les réponses cachées. La matrice doit au minimum distinguer :

- nominal A1→A2 prioritaire, B1 indépendant et faisable ;
- blocage de A1 avec plusieurs instants de déblocage pré-enregistrés ;
- politiques de préemption distinctes pour A1, A2 et B1, y compris B1 non préemptible ;
- contraintes/délais échangés sans changer la priorité OWNER ;
- priorité/valeur changée sans changer les deadlines ;
- frontière `finish == deadline`, séparée des cas avant/après ;
- cas où aucun planning ne tient toutes les deadlines, avec règle best-effort explicite ;
- B utile sans famine et cas de famine détectable ;
- données manquantes ou horloge logique incohérente → UNKNOWN ;
- événements de déblocage invalides, périmés ou dupliqués → pas de ré-arbitrage sur simple assertion.

Les cas visibles du préflight et du guard sont du développement/calibrage, jamais le holdout final. Toute variante exposée à un auteur pour corriger l'agent est retirée du holdout et remplacée.

## Comparaison D/F/A et mesures à pré-enregistrer

Les bras D (direct/agent unique), F (chaîne fixe) et A (adaptatif) doivent recevoir les mêmes poids, runtime, outils, fixtures, enveloppe, capacité 1, contexte, seed/paramètres, plafond total de tokens entrée+sortie, plafond d'appels outils, plafond CPU/temps mural et politique de preuve ; seul le routage varie, sous les mêmes plafonds. Mesurer séparément la consommation effective de tokens entrée/sortie, appels outils, CPU-seconds et temps mural de mission (distinct du temps logique). Si le seed n'est pas effectivement contrôlable ou reproductible entre les bras, QA pré-enregistre des blocs randomisés équilibrés et appariés par scénario, sans prétendre à des tirages identiques. Ne pas comparer des scénarios ou budgets différents.

Le QA fixe avant observation les définitions, dénominateurs, marges, seuils et règles d'agrégation pour :

- valeur vérifiée livrée et tâches terminées ;
- respect des deadlines et nombre de retards ;
- délai de ré-arbitrage après blocage ;
- temps d'attente et famine de B ;
- préemptions, allocations concurrentes et doubles effets ;
- tokens entrée/sortie et total, appels outils consommés ;
- CPU-seconds, temps mural de mission, temps logique et ressources consommées, mesurés séparément ;
- temps humain total, coordination, vérification, rework et correction ;
- décisions UNKNOWN/PARK quand les données ou l'oracle sont insuffisants.

La règle de comparaison existante demeure : aucune régression d'invariant ni d'échéance critique ; même valeur vérifiée au minimum, avec gain strict de valeur, ou à valeur égale gain de ressources/interventions évitables. En cas de non-dominance, conserver D/F dans les familles concernées et PARK de la revendication adaptative. Aucun score arbitraire ou seuil n'est proposé ici.

L'unité d'analyse indépendante, le nombre de variantes, les répétitions appariées, l'ordre, les clusters, la puissance et les marges doivent être gelés par QA avant les runs. Les répétitions ne sont pas des missions indépendantes. Les chiffres génériques de la stratégie ne prouvent pas la puissance de T1 seul.

## Gates et décision actuelle

- Paramètres de calendrier et de préemption normatifs complets : **UNKNOWN** tant que les choix QA/OWNER ne sont pas gelés.
- Oracle protégé, holdout et adjudication indépendante : **non démontrés**.
- Priorité OWNER/valeur, équité, règle de famine et deadline boundary : **à pré-enregistrer**.
- Ordonnanceur adaptatif réellement testé : **NON_EXECUTED**.
- Admission runtime/ressources : `BLOCK_RUNTIME_ACCESS` inchangé.

**Décision :** conserver `PASS_SCOPE_M03_S01_T1_FIXTURE_COMPLETENESS_GUARD_DEV_ONLY` dans son périmètre exact. `PARK_T1_ADAPTIVE_CAMPAIGN` jusqu'au gel des événements, valeurs, priorités, préemptions, deadlines, oracle, comparateurs et mesures. Aucun seuil, corpus final, holdout ou nouveau droit n'est créé ici.
