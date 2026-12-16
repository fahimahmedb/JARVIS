# M06 — revue consommatrice R08 : unité statistique, identité familiale et estimand

Date : 2026-12-16. DEV-only, revue de preuves publiées et spot-checks arithmétiques. Aucun test R08 rejoué.

## Verdict

`PASS_SCOPE_M06_R08_ARTIFACT_CONSUMPTION_AND_MATH_RECHECK` /
`FINDING_R08_FAMILY_N5_PREREGISTRATION_DRIFT` /
`FINDING_R08_COCHRANE_CITATION_METADATA_MISMATCH` /
`UNKNOWN_JARVIS_ORIGIN_FAMILY_INDEPENDENCE_AND_CUSTODY` /
`BLOCK_CONSUMER_STATUS_FIRST_INTEGRATION` /
`PARK_CONTRACT_ADOPTION_SOURCE_INTEGRATION_AND_PROMOTION`.

## Canon et non-chevauchement

- Base exacte : `main@170c29d54241c73bedbe83d45e270c57242baaec` ; `ETAT.md` blob `31cd09f79eefc4a9ebf0d2786f36d4db0dd6807b`.
- Dernier reçu M06 pertinent avant ce lot : branche `m06/r08-mixed-cohort-targeted-counterexample-20261216` @ `5b05fe11bea9641116adb4a17cef9613d01525ba`, reçu blob `3fcc21dd5a27afbffec2fd7866c93060606717c2`. ETAT lignes 815–825 conserve comme prochaine action la consommation du nouvel artefact propriétaire.
- Aucun reçu/commentaire M06 ultérieur trouvé pour ces quatre artefacts. Activité physique de l'ancien chat M06 : `UNKNOWN` ; aucune quiescence globale revendiquée.
- Nouvelle branche créée depuis le SHA main ci-dessus. Revue uniquement ; aucune modification des branches R08, du code produit, de `main` ou de `ETAT.md`.

## Artefacts R08 consommés — sans rejeu

1. **Unité d'indépendance** — `support/r08-independence-unit-contract-20261216` @ `e5d69639a030129280beca837977889dd651397c`.
   - Reçu `35e6b87c479cdcbb4773d87de0ea899d38e7cf52` ; témoin `independence_unit_counterexample.py` blob `7c0b0a308fa77d6611fb241f4fb5b3bcf70570cd` ; terminal blob `0af33333dd26e273b4cf92b72caf04ab372204f1`.
   - SHA-256 M06 recalculés : témoin `c52b26e16db009f4d0a292f59cdd3ae39ba65c047adb7335e64f336943d83e06`, terminal `f237f904d31ea3e5c46acf849c295abd7cec7318e2e1a3f86467dfb4d764b366` ; Git blob SHA-1 et sommes déclarées concordants.
   - Le contre-exemple exact `(19/20)^59 = 0.048494525249423...` contre `19/20 = 0.95` est arithmétiquement correct. Il montre qu'étiquettes `origin` et `family` uniques ne prouvent pas l'indépendance si les observations partagent une dépendance réelle. C'est un modèle mathématique synthétique, pas une observation de dépendance JARVIS.

2. **Composition mixed-cohort** — `support/r08-mixed-cohort-combined-composition-20261216` @ `032dad32538116991c82a2b4c3c4bd386402ad31`.
   - Reçu `63188f19695b01a5e2e89d9d67636b0eaf839576`, runner `ee260230590870b1ba6f9e0706615378f02e3c8e`, terminal `173f715bb29855d9285c6b8c8f8912a351665d65`, manifest `991ac295240c26fdc540e2aac20cc704c23a978b`.
   - SHA-256 M06 recalculés : runner `c1b81b2422934e3283c5727dd9b88bf9756c7ba1d47f0776a12da7d168a4269d`, terminal `0aaca51b56d4f997b2ee0435b38308b693511f3cb0b9d11d761667b04938253c` ; blobs et sommes déclarées concordants.
   - Le terminal exact-head rapporte 8/8 PASS après publication du runner corrigé. Les cinq fragments source/candidats sont épinglés par Git blob SHA et le runner vérifie les deux deltas minimaux. M06 n'a pas rejoué les huit tests.
   - Le candidat garde `status=VETO` et supprime `conditional_p` sur perte/critique ; le contrôle p-only ne reçoit alors aucun nombre. Le contre-exemple d'alias `holdout-family` / `HOLDOUT-FAMILY` reste accepté. Le statut-first du véritable consommateur n'est ni implémenté ni testé ici.

3. **Identité familiale** — `support/r08-family-identity-normalization-challenge-20261216` @ `fffe154dfeac8383e2f82cf1f6aea53679961520`.
   - Reçu `155067660501ca6e71833a34d0cb41da2f3399a1`, pré-enregistrement `3c1eeeddaff6f745bfe8d92f895bdcf3e0ce4d47`, runner `a404cfec44a17f29ac5d61eeca6e2fcecdd86a5f`, terminal `492b08b9f43bbe840444df883c4fe9c37700147b`, sommes `827fa318ef167ddcd7e8a924788f88f2619b1a93`.
   - SHA-256 M06 recalculés : runner `bdbe476d7c7df769db065dee6d8cdee552d1585e2cf1a417391e8703382de897`, terminal `bed9964521eeb2ce4345129419873bee96fc23429aadd6053610751635678c54` ; blobs et sommes déclarées concordants.
   - Le producteur rapporte 6/6 tests sur neuf paires synthétiques. Aucun des six normaliseurs testés n'a zéro faux négatif et zéro faux positif. Portée limitée à cette matrice ; cela ne démontre pas l'impossibilité de toute méthode et ne prouve aucune identité de corpus.
   - **Écart pré-enregistrement :** `PRE_REGISTERED.md` définit N5 comme N3 appliqué au couple `(registry_namespace, label)`. Le runner `family_identity_challenge.py`, fonction `key()`, remplace pourtant N5 par N4 avant d'ajouter le namespace (NFKC + casefold + retrait U+200B). Le score publié N5 `(2 FN, 1 FP)` correspond donc à N4+namespace, pas à la méthode pré-enregistrée. Spot-check M06 de la méthode pré-enregistrée N3+namespace : `(3 FN, 1 FP)`. La conclusion « aucune méthode testée ne passe » reste inchangée, mais la matrice N5 publiée n'est pas fidèle au pré-enregistrement. Le 6/6 est un PASS du code effectivement exécuté, pas un PASS intégral du protocole pré-enregistré.

4. **Pondération de l'estimand** — `support/r08-cluster-estimand-weighting-counterexample-20261216` @ `d5bd33d50f6d2113392b3e59547e72368db25ec4`.
   - Reçu `48cef9d2534939e4a5c74a1c48f3037317fa846a`, runner `697d633cc9fb47c318ca32052e43040fe4191acc`, terminal `285594ae475bbf96e048b1ff607b1a5bb888c6a8`, sommes `123512502102d571e9f7525773179657378777dd`.
   - SHA-256 M06 recalculés : runner `662ade723a5aba2df9226c5e80fc7c9080d986f6590eded7b946693a2879b93a`, terminal `5654ae56f3fad68b89c8669f11654a83cd6615807ae3861fbb60bd37e28d0044` ; blobs et sommes déclarées concordants.
   - Spot-check exact : tailles 1 et 9, erreurs 0 et 9 donnent moyenne par tâche `9/10`, moyenne à poids égaux par origine `1/2`, différence `2/5`. Contrôle à tailles égales : `1/2` et `1/2`. Le terminal marque correctement `INDEPENDENCE_ATTESTED=False` et aucun p-value calculé. C'est une différence descriptive d'estimand, pas une inférence.

## Challenge méthodologique et sources

- La page officielle Cochrane Chapter 23 indique **version 6.5 (2024), chapitre mis à jour en octobre 2019**, et non « version 6.5.1 (2026), mise à jour novembre 2026 » comme écrit dans les reçus R08 indépendance et pondération. La métadonnée de citation est erronée ; le fond reste soutenu : le cluster est l'unité d'allocation dans un essai randomisé en grappes, les observations d'un même cluster peuvent être corrélées, et ignorer cette structure fausse la précision. Source : https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-23
- BMJ 2025 CONSORT CRXO est bien une extension de rapport pour les essais randomisés croisés en grappes, publiée le 6 janvier 2025 ; elle ne constitue pas un contrat universel pour JARVIS. Source : https://www.bmj.com/content/388/bmj-2024-080472
- BMJ 2026 CRT-Estimands Framework est réel (BMJ 2026;393:e089050, publié le 21 mai 2026) et demande de préciser la population d'individus et de clusters, les outcomes, les événements intercurrents, ainsi que le résumé populationnel et les pondérations individu/cluster ; marginal/cluster-spécifique lorsque pertinent. C'est une analogie méthodologique pour essais randomisés en grappes, pas une preuve sur les données JARVIS. Source : https://www.bmj.com/content/393/bmj-2025-089050
- Stratégie M02-TI actuelle, blob `c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0`, fige admission, baseline, budget, familles/partitions, critères et oracles ; elle ne spécifie pas le choix de pondération d'estimand relevé ici.

## Conclusion M06 et frontières

- Séparer trois axes dans le futur contrat, à décider par M02/M03 : `origin_id` = unité d'échantillonnage/dépendance seulement si provenance et indépendance sont attestées ; `family_ref` = groupe de transfert/généralisation avec identité opaque et lignée/custody vérifiables ; `estimand` = population cible, endpoint, résumé, pondération individu/tâche vs cluster/origine et marginal/cluster-spécifique lorsque pertinent.
- Une unicité de chaîne, un namespace, un hash de manifeste ou un booléen `independent=True` ne prouvent ni la vérité de lignée ni l'indépendance. Si provenance/custody ou estimand manquent : `UNKNOWN`, aucune revendication d'indépendance ou de transfert hors famille et aucun p-value interprété comme preuve.
- Le consommateur doit traiter `status=VETO` avant tout nombre statistique. La suppression de p côté producteur est une défense en profondeur, pas un substitut au contrôle status-first.
- Le choix d'une moyenne par tâche ou par cluster doit être gelé avant analyse ; si des tâches sont dépendantes dans une origine, l'inférence doit tenir compte de cette dépendance. Ne pas assimiler `family` au cluster statistique.
- M02 possède le contrat statistique/TI et le consommateur VETO ; M03/M04 les sources d'identité/provenance selon leurs composants ; M06 la revue consommatrice. Ces reçus ne gèlent aucun contrat et n'autorisent aucune intégration.

Aucun corpus réel/masqué, F7, holdout, solution, oracle final, modèle, runtime, réseau d'inférence, Oracle, Quant, projet réel, credential, service, coût, permission ou activation consulté/modifié. Aucun test R08 rejoué ; aucun source produit, branche R08, main, ETAT, PR, merge ou rebase modifié. C2 reste `STOP / NON_EXECUTED` ; N4/N5 restent `BLOCK`.

**Prochaine action :** M02/M03 publient le contrat propriétaire gelé couvrant les trois axes et le contrôle consommateur status-first ; M06 consommera ce seul artefact, sans rejouer les quatre expériences R08.