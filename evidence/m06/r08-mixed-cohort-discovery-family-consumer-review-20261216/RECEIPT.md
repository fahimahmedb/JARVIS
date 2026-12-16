# M06 — revue consommatrice R08 mixed-cohort combined : unité de famille en découverte

Date : 2026-12-16

**Disposition :** \`PASS_SCOPE_M06_R08_COMBINED_ARTIFACT_AND_SOURCE_PINS\` / \`FINDING_DISCOVERY_FAMILY_UNIQUENESS_NOT_ENFORCED\` / \`BLOCK_CANONICAL_FAMILY_IDENTITY_AND_TRUE_INDEPENDENCE\` / \`BLOCK_CONSUMER_STATUS_FIRST_INTEGRATION\` / \`PARK_SOURCE_INTEGRATION_AND_ADOPTION\` / \`NO_PROMOTION\`.

## Sujet, canon et non-chevauchement

- Main JARVIS au départ du lot : \`02f760c83c50a233fc1bc28d3834181e04f21f9d\`; \`ETAT.md\` blob \`34ade4164c8fcf334b68569cce63738964906c9f\`; \`MANDAT.md\` blob \`7e70cc8ad2c11bf31135ba49f27c8f24862b2224\`; \`AGENTS.md\` blob \`cc8adf9ab5ba620f242f64898aee50464778d1fc\`.
- Le dernier delta M06 déjà présent sur ce main est la consommation I7.f du profil synthétique (commit \`02f760c...\`). Ce lot R08 est disjoint ; aucun artefact I7.f n'a été modifié.
- Recherche de branche avant création : aucun \`m06/r08-mixed-cohort-discovery-family-consumer-review-20261216\` existant.
- Source R08 : \`support/r08-mixed-cohort-combined-composition-20261216\` HEAD \`3decad81644b7a81b84af14bbef7fe82922a19c1\`. Comparaison à main : 11 commits ahead / 4 behind, merge-base \`bff1548da6ca7d36b0fc1b0aaa97364b38924ea7\`; les neuf chemins divergents sont tous sous \`evidence/r08/mixed-cohort-combined-20261216/\`. Aucun changement de source produit, main, ETAT, PR, rebase ou merge.
- Le présent reçu et son témoin sont publiés dans une branche M06 evidence-only créée depuis le main ci-dessus. Aucun changement de \`ETAT.md\` ou de main dans ce lot.

## Artefacts R08 relus

- Reçu R08 : blob \`11ad50f321d828ed145747cf87531bb5846b1445\`.
- \`combined_regression.py\` : blob \`ee260230590870b1ba6f9e0706615378f02e3c8e\`.
- \`terminal.log\` : blob \`24085a9ee0a61aef28e0ae6f0e4a35002c87486a\`.
- \`SHA256SUMS\` : blob \`7e0975046cec44100e887f31fd007fb3f3d07345\`.
- Fragments source : baseline \`learning.pyfrag\` \`b309c414a7574c3353586c3f979a07d4dd4b4063\`, \`evidence.pyfrag\` \`2017400e576fdba875828985c008c2f082e07ab8\`, \`strategy.pyfrag\` \`b87b73c18389157c0b8dd3d2f1ace903921c953e\`; candidats \`candidate_learning.pyfrag\` \`381a81fa8eada5d6c38cd30c004152b84f529ff2\`, \`candidate_evidence.pyfrag\` \`84131a1a887c6a8a907b7507bde96bb96c4a60a0\`.
- Le terminal producteur rapporte CPython 3.13.5, commande \`python3 -I -B -S combined_regression.py\`, exit 0, 8/8 PASS. M06 n'a pas rejoué les huit tests.

## Challenge M06 exécuté sur source exacte

Témoin distinct, limité au chemin de découverte :

- Script publié : \`discovery_family_counterexample.py\`, blob Git \`2c70865696cc62fb48fbc8e271eca9982e755c67\`, SHA-256 local \`a94f0e662a7dc856c11fcad683dd993bc8dea6a08824ca24f34bc333d8343b6e\`.
- Terminal publié : \`terminal.log\`, blob Git \`4035221c136280367054d3551447d475c0076a67\`, SHA-256 local \`4998d6a5bcb2c4abf3abcb038b725041eaedd7d4e132338bb6c39e1a3125247f\`.
- CPython 3.13.5 ; commande \`python3 -I -B -S /tmp/m06_r08_discovery_family_counterexample.py\` ; exit 0.
- Les Git blob SHA des fragments exécutés ont été recalculés dans le témoin et correspondent exactement à \`strategy.pyfrag\` \`b87b73c18389157c0b8dd3d2f1ace903921c953e\` et \`candidate_evidence.pyfrag\` \`84131a1a887c6a8a907b7507bde96bb96c4a60a0\`.
- Le témoin utilise la fixture de quatre épisodes de la fonction \`train()\` du \`combined_regression.py\` épinglé : quatre origines distinctes, toutes de famille \`train-family\`, dont deux succès avec le feature \`slack\`.
- Résultat réellement exécuté : \`derive()\` retourne \`when=('slack',)\`, \`wins=['train-0','train-1']\`, \`support=2\`, alors que les quatre lignes ne contiennent qu'une famille distincte. \`usable=4\` et le prédicat d'éligibilité lu dans le fragment candidat \`candidate_learning.pyfrag\` (\`2 * support <= usable\`) est vrai. Le témoin exécute les fragments exacts \`strategy.pyfrag\` et \`candidate_evidence.pyfrag\` ; la fonction \`learn()\` et le fragment \`candidate_learning.pyfrag\` ont été contrôlés statiquement, pas exécutés par ce témoin.

## Finding et portée

1. Dans le candidat \`candidate_evidence.pyfrag\`, \`derive()\` refuse les origines dupliquées via \`parents\`, mais ne refuse pas les familles dupliquées dans les épisodes de découverte. Le compteur \`wins\` compte les origines, pas les familles.
2. Le témoin R08 lui-même fournit deux origines gagnantes de la même famille. Le prédicat \`learn()\` vérifie le support contre le nombre de lignes utilisables, pas contre le nombre de familles distinctes. La règle peut donc être qualifiée \`HYPOTHESIS_ONLY\` avec une seule famille d'apprentissage.
3. Le nouveau \`holdout_families\` protège seulement les lignes du transfert et compare des chaînes exactes. Le test producteur \`test_case_alias_limitation\` accepte encore \`holdout-family\` et \`HOLDOUT-FAMILY\` comme deux familles. Identité canonique et provenance des familles restent inconnues.
4. Correction positive confirmée au niveau source candidat : \`candidate_learning.validate()\` exclut désormais \`metrics["losses"]\` de l'éligibilité à une p-value et renvoie \`status="VETO"\` pour une perte ou un cas critique. Les 8 tests producteur le rapportent PASS ; M06 ne les a pas rejoués.
5. Le candidat ne démontre pas de régression consommateur qui impose de traiter \`status="VETO"\` avant toute lecture de \`conditional_p\`. L'intégration consommateur reste BLOCK.

## Correction minimale attendue — propriétaires R08/M02/M03

- Définir une identité de famille fiable, stable et traçable, distincte d'un simple libellé libre fourni par l'épisode.
- Appliquer l'unicité de cette unité dès la découverte, avant de compter les succès, puis la conserver au transfert. Ajouter un témoin négatif : deux origines d'une même famille ne peuvent pas produire deux succès indépendants ; conserver un contrôle positif avec deux familles distinctes. Tester aussi les alias/canonicalisations sans prétendre qu'une normalisation seule prouve la provenance.
- Le consommateur M02/M03 doit faire primer le statut VETO sur toute p-value ; ajouter une régression consommateur dédiée avant intégration.
- M06 ne modifie ni le producteur R08, ni le consommateur M02/M03, ni le corpus, ni les critères.

## Limites, décision et suite

- Source-slice synthétique seulement ; aucun package Astra complet, modèle, inférence, réseau de fournisseur, corpus/holdout réel ou masqué, oracle indépendant, runtime, intégration, adoption, gain F29, expertise transférée, R8, N4/N5 ou qualification de production démontré.
- Aucun credential, projet réel, service, Oracle, Quant, permission, coût, STOP, activation, source produit, skill actif, main ou ETAT modifié. C2 reste \`STOP/NON_EXECUTED\` ; N4/N5 restent \`BLOCK\` ; aucune promotion.
- Décision : accepter la correction étroite de suppression de p-value sous VETO et le contrôle des doublons exacts du holdout ; conserver le finding de familles dupliquées en découverte et l'UNKNOWN sur identité/provenance canonique. \`BLOCK_CANONICAL_FAMILY_IDENTITY_AND_TRUE_INDEPENDENCE\`, \`BLOCK_CONSUMER_STATUS_FIRST_INTEGRATION\`, \`PARK_SOURCE_INTEGRATION_AND_ADOPTION\`.
- Prochaine action : R08/M02 publie le contrat d'unité familiale et son garde de découverte ; M02/M03 publient la régression consommateur status-first. M06 consommera les nouveaux blobs sans rejouer les huit tests déjà exécutés.
