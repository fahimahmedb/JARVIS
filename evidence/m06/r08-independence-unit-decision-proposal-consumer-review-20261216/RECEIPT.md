# M06 — revue consommatrice R08 : proposition d'unité d'indépendance du holdout (16 décembre 2026)

**Disposition :** `PASS_SCOPE_M06_DECISION_PROPOSAL_CONSUMPTION` / `NO_CHANGE_REQUIRED_TO_CURRENT_C_UNKNOWN` / `FINDING_ESTIMAND_AND_WEIGHTING_STILL_REQUIRED_AFTER_UNIT_CHOICE` / `PARK_OWNER_DECISION_AND_INFERENTIAL_ADOPTION`.

## Identité et périmètre

- Proposition R08 evidence-only : branche `support/r08-independence-unit-decision-proposal-20261216` @ `7f53dc2ee7259f4d3e3486951c6e7cb0fcdd8975`, parent `7ed9779fe28603d46181c833bfabf19049e8627d`, fichier unique `DECISION_PROPOSAL.md` blob `414005e7cdc0bca1df272be7a60373e6a054e314`.
- Main M06 au début de la revue : `6356945f1c1eaceee070718cdfd01ae03958f8aa`. La proposition est un document, pas une décision OWNER/M02 ni une modification de code.
- Fragments exacts du snapshot Astra `44661d5efa3892cd41492a4eeab87c9da9242ea4` : `evidence.pyfrag` blob `2017400e576fdba875828985c008c2f082e07ab8`, `learning.pyfrag` blob `b309c414a7574c3353586c3f979a07d4dd4b4063`, `strategy.pyfrag` blob `b87b73c18389157c0b8dd3d2f1ace903921c953e`.
- Contre-exemple M06 antérieur réutilisé sans rejeu : branche `m06/r08-mixed-cohort-targeted-counterexample-20261216` @ `5b05fe11bea9641116adb4a17cef9613d01525ba`, reçu blob `3fcc21dd5a27afbffec2fd7866c93060606717c2`. Revue M06 antérieure d'identité/famille/estimand : blob `70d7ae38ab24f307cb63701a07681fe9b1005fbe`.

## Vérification des faits source

- `Episode.origin` est commenté « independent parent, not attempt id » ; le commentaire exprime une intention, pas une preuve de provenance.
- `derive` refuse les `origin` dupliqués en discovery.
- `transfer` initialise `used` avec les parents discovery, refuse tout `origin` déjà vu puis ajoute chaque origin holdout. L'unicité d'origin entre discovery et holdout est donc contrôlée.
- `transfer` refuse une famille holdout déjà présente en discovery, mais ne mémorise pas les familles déjà rencontrées dans le holdout : deux origins distincts peuvent partager une même family.
- `tail` est documenté pour des cas indépendants et utilise `len(avoided)`. `independent=True` et `frozen=True` sont des booléens fournis par l'appelant, pas des attestations de lignée, de custody ou d'indépendance.
- Le contre-exemple M06 déjà exécuté avait accepté deux origins holdout distincts portant la même family inventée ; le contrôle positif qui réutilisait une famille discovery était rejeté. Aucun de ces tests n'est rejoué.

## Revue des options A/B/C

- **A — unité origin : conditionnelle, non démontrée.** Il faudrait un artefact de provenance établissant que chaque origin est un parent indépendant, non une tentative, et que deux origins distincts restent indépendants même si leur family coïncide. Le commentaire source, l'unicité des chaînes et les flags appelants ne suffisent pas.
- **B — unité family/cluster : conditionnelle, non démontrée.** Si la famille est l'unité de dépendance, les doublons intra-holdout doivent être agrégés ou rejetés ; l'agrégation et la règle de disjonction discovery/holdout doivent être préenregistrées.
- **C — UNKNOWN/descriptif : seul statut défendable maintenant.** Aucun artefact fourni ne prouve A ou B. Pas de p-value interprété comme inférence, pas de promotion ; conserver `conditional_p=None` ou un statut descriptif/UNKNOWN jusqu'à décision et preuve.

**Challenge complémentaire M06 :** choisir l'unité d'indépendance ne suffit pas à définir l'estimand. Même si A est prouvé, M02 doit encore fixer la population cible, l'endpoint, le résumé et les poids (par individu/tâche ou par origin). Si B est choisi, M02 doit fixer l'agrégation intra-family et le poids cible (famille égale versus individu/tâche pondéré). Ne pas confondre `origin_id`, `family_ref` et `estimand`.

La proposition est donc cohérente et utile comme cadrage, mais elle n'est pas un contrat statistique complet. La question propriétaire proposée — existence d'un artefact de provenance démontrant l'indépendance des origins malgré une family commune — est un bon gate. Si la réponse est non ou UNKNOWN, rester en C ; si oui, examiner A sans préjuger de l'estimand. M02/OWNER conserve la décision.

## Décision et limites

`PASS_SCOPE_M06_DECISION_PROPOSAL_CONSUMPTION` / `NO_CHANGE_REQUIRED_TO_CURRENT_C_UNKNOWN` / `FINDING_ESTIMAND_AND_WEIGHTING_STILL_REQUIRED_AFTER_UNIT_CHOICE` / `PARK_OWNER_DECISION_AND_INFERENTIAL_ADOPTION`.

Aucun test R08 rejoué ; aucun code, schéma, seuil, corpus, holdout, modèle, runtime, source, permission, service, projet réel, coût, credential, PR, merge, main, ETAT, STOP ou activation modifié. La revue est une consommation M06, mais pas une review GitHub par identité distincte ; le même principal connecté porte les artefacts. C2 reste `STOP/NON_EXECUTED` ; N4/N5 restent `BLOCK`. Adoption et intégration PARK.
