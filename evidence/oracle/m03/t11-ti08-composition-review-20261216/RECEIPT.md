# M03 T11 — composition du classifieur TI08 avec le comparateur T11

Date : 2026-12-16
Statut : PASS_SCOPE_M03_T11_TI08_COMPOSITION_CHALLENGE / CONFIRMS_T11_DEADLINE_SEMANTICS_NOT_BOUND / PREPARATION_ONLY_NOT_FROZEN / PARK_T11_QUALIFICATION.

## Base et sources exactes

- Base main : 965fd532576aacb581225a3f67f13af385ddea27.
- SFD M03 : blob 99a8fec59204f49cb4bcb69516afae1b39f4db23 ; stratégie M03 : blob e03be74f55af497bd16dfaa9f65863d69dd3bea7. Ces deux blobs sont inchangés sur la base courante.
- Producteur M03 T11 : branche m03/t11-human-cost-comparability-dev-20261216, commit 461557c6e609a067480b01bae1720b6128f53a4b ; reçu blob 0f946f9ba0884f560c40f5fd6a677adbfc2e5dee ; archive evidence.json.gz.b64 blob c7c90dc8dec4714935b9e89415fb5898eabd59eb, SHA-256 gzip 674dbb53ae35704a6d7caab57e9795dbf89476035c26a9b4a84dd2f72361a462 ; témoin extrait blob a24728c419e7070f6c0207279f939b0cf73715b6 ; extrait frontier blob 41a1fb9d1ff1b0a319763213aed83fd7343ce853.
- Le bundle exact des fonctions person_seconds/compare/arm/fixture, extrait du témoin M03, est épinglé par ce lot au blob ad45737d237473f448c2d5d9ab92302e5897cc6f.
- Référence M02 TI08 : branche m02/ti08-deadline-contract-fixture-20261216 ; module classify_deadline blob 5715b61ab2f608c59db0961d247ef4b2e2e47dec ; tests blob dcd74cbc78fc0adcd17b20726136588e0bd9c48b ; run.log blob dae13cac6e8cc4da6d1b55c44e2e817d3982c6a4. Le reçu annonce py_compile PASS et 8/8 tests, mais les booléens clock_trusted/finish_verified restent des entrées synthétiques, non des attestations authentifiées.
- Challenge M03 T11 des échéances : commit c2bc1938795f192a3bbb605b76912668b6241bf2 ; reçu blob a0c95fca3b6dc032b045c5dde2447eefa5d742bd ; challenge blob 176b8c66a8928b8d88c60183fce268b7a9aecee2 ; terminal blob c34f65d5814c4801fce44157272ced7eb298783e, 2/2 contre-exemples.
- Revue M02 du coût humain T11 : reçu blob 8bd368cffafbda6688eb36ef3384caa9d5dbd08f ; elle confirme l'arithmétique d'union des intervalles, mais trouve la complétude déclarative et la provenance réelle du temps humain UNKNOWN. La revue M02 TI08 initiale est le blob 1603d353a03b386e09ca330be0f6c4d118db17f0.

## Exécution réellement effectuée

Script reproductible : composition_witness.py ; terminal : terminal.log.
Commande : python3 -I -S -B t11_ti08_composition_witness.py.
Environnement : CPython 3.13.5, bibliothèque standard, scratch local, aucune connexion.
Résultat final : EXIT=0, 5/5 tests PASS. Le script épingle les extraits M03 et le module M02 par Git blob avant de les exécuter. Il ne rejoue ni la suite M03 T11 7/7, ni la suite M02 TI08 8/8 ; il teste uniquement leur composition sur cinq cas synthétiques.

Transparence du harnais : quatre brouillons préalables ont échoué sur la construction du témoin uniquement (copie de module dont les blancs ne correspondaient pas au blob, échappement de newline pour l'archive, framing NUL du Git blob, puis omission des constantes SCOPE/CATEGORIES donnant 5 erreurs de setup). Ils ont été corrigés avant le run final. Aucun de ces brouillons n'a exécuté ou modifié le produit ; seuls le script final et son terminal sont publiés.

## Résultats de composition

1. PASS_DEADLINE : lorsqu'il est explicitement mappé à deadline_met=True, l'arm A reste éligible.
2. FAIL_DEADLINE : mappé à deadline_met=False, il devient UNKNOWN_OR_INCOMPARABLE dans le comparateur T11, pas FAIL_DEADLINE.
3. UNKNOWN : si le booléen deadline_met reste True, le comparateur T11 ignore le champ deadline_classification et conserve A dans les vectors. C'est un contre-exemple à un raccord naïf qui transmettrait un booléen déclaratif ou périmé ; ce n'est pas la preuve qu'un tel effet réel s'est produit.
4. SOFT_MISS_PRE_REGISTERED_PENALTY : avec deadline_met=True, A reste éligible sans pénalité visible ; avec False, A devient UNKNOWN_OR_INCOMPARABLE. Aucun des deux booléens ne préserve la classe et la pénalité séparée.
5. Mapper un hard miss sur critical_violation=True exclut A comme FAIL_CRITICAL, mais perd la catégorie FAIL_DEADLINE.

Conclusion de portée : le comparateur T11 consomme uniquement deadline_met (booléen) ; il ne consomme ni deadline_kind, ni deadline_classification, ni clock_trusted, ni finish_verified. Il n'existe pas de mapping booléen sans perte vers les classes TI08. Le challenge M03 précédent avait déjà identifié cette lacune ; le présent lot est une preuve de composition supplémentaire, pas une nouvelle qualification produit ni une nouvelle cause racine indépendante.

## Proposition de gel BA/QA — NON FROZEN

- Préserver les états TI08 distincts : hard pass, hard fail, UNKNOWN, UNKNOWN_SOFT_POLICY et SOFT_MISS_PRE_REGISTERED_PENALTY. Un hard miss prouvé ne doit pas devenir UNKNOWN ; une horloge/fin non fiable ne doit pas être réputée PASS ; aucune pénalité soft ne doit être inventée après observation.
- Définir comment le comparateur T11 consomme ces états et comment un soft penalty préenregistré apparaît dans le rapport/frontière. Aucun champ ni mapping n'est adopté par ce reçu.
- Remplacer les booléens déclaratifs par des preuves liées à la mission/claim/task et à la version d'objectif : source d'horloge admissible, base temporelle, fin terminale vérifiable et reçu correspondant. Le module M02 TI08 reste un classifieur de fixture, pas un vérificateur de clock/finish réel.
- Geler la complétude du temps humain : catégories briefing/supervision/validation/coordination/correction, identité d'acteur, provenance des intervalles, couverture de l'horizon et des reworks tardifs. Conserver l'union par acteur puis la somme entre acteurs ; distinguer temps-personne et wall-time. Une simple valeur complete=True déclarée par le candidat ne suffit pas.
- Préserver l'enveloppe, la politique, les ressources, les réserves, l'OWNER validation, l'absence de double effet et l'interdiction de compenser une violation critique par un gain CPU/humain. Aucun seuil, poids, échantillon ou marge n'est inventé ici.
- Tests à intégrer au lot T11 après gel : hard pass, hard miss, soft miss sans pénalité, soft miss avec pénalité préenregistrée, horloge/fin UNKNOWN, timestamp invalide, preuve de fin non liée à la mission, correction tardive manquante, intervalle humain incomplet, et frontière D/F/A avec même scope/enveloppe.

## Verdict, limites et prochaine action

- PASS_SCOPE_M03_T11_TI08_COMPOSITION_CHALLENGE / CONFIRMS_T11_DEADLINE_SEMANTICS_NOT_BOUND / PREPARATION_ONLY_NOT_FROZEN / PARK_T11_QUALIFICATION.
- Aucun test package, runtime, modèle, Oracle, Quant, projet réel, clock réelle, reçu de fin réel ou mesure humaine réelle exécuté. Aucun seuil, critère, politique, code produit, main, PR, permission, quota, STOP, service, coût ou activation modifié.
- BLOCK_RUNTIME_ACCESS et C2 STOP/NON_EXECUTED inchangés. Activité de l'ancien chat M03 : UNKNOWN ; aucune quiescence revendiquée.
- Prochaine action : gel BA/QA des classes hard/soft, de leur consommation par le comparateur et de la provenance clock/finish/temps humain ; ensuite seulement adaptation minimale du comparateur T11 existant pour préserver les classes TI08, puis tests ciblés et relecture. Ne pas traiter le classifieur synthétique M02 comme une preuve temporelle de production.