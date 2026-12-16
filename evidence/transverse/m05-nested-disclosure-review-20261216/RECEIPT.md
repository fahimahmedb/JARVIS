# Transverse — challenge ciblé du test M05 nested disclosure (DEV only)

Date : 2026-12-16  
Verdict : `PASS_SCOPE_NESTED_ALLOWLIST_GUARD_STATIC` / `FINDING_SUMMARY_CONTENT_NOT_ASSERTED` / `NO_CHANGE_REQUIRED_TO_PARSER_OR_VIEW` / `PARK_NATIVE_VITEST_EXECUTION`

## Sujet exact et identité

- Base canonique relue avant création de cette branche support : `main@ba0e05b868fd31e590a2e0458db3c1aee9e4152f`.
- `ETAT.md` blob : `20385d0b832338fce137b2584a6a6d9293d71c30`.
- Branche M05 examinée : `dev/m05-nested-disclosure-guards-20261216`, HEAD `dbe365fcf97bb5cfdb3e628881709d1f4432d82f`, base `eec33891c45940cd40788aa853702975f872c0a2`.
- Commit test-only : `1ca08049a21ea390c7c03eb5b795e641fc028c6b`, test blob `b18e9cbed061e8b9dd2af21a575239427af1b141`.
- Reçu M05 relu : blob `fa02d524b9e6a870a6a5470e3351010f65321af9`.
- Compare base→branche M05 : 2 commits ahead / 0 behind ; deux chemins uniquement : un fichier test modifié (+30 lignes) et un reçu evidence-only ajouté. Aucun fichier parser, core, vue, fixture, produit ou workflow modifié.
- Pins source relus par SHA : parser `52728b0d74aa43760636970346a125f04741cfd2`, vue `79d24a044cc6791640375236f1c10d30be5fd625`, core `3199bb1029367c2a2d446aaf3c827e304f358c06`, fixture `979100eaf07db4b9183ea510e83e01c0e26cbf1e`.

## Faits vérifiés statiquement

1. `summarizeProjection` valide les champs nécessaires au résumé et calcule les compteurs à partir des valeurs connues ; il n'écarte pas, à lui seul, les propriétés supplémentaires.
2. `canDiscloseProjection` exige au contraire des ensembles exacts de propriétés au niveau racine, de chaque objet search et de chaque objet match. Un champ supplémentaire `capture` sur l'un de ces objets rend donc `rawAllowed=false` sans invalider nécessairement le résumé calculé depuis les champs connus.
3. `DocumentEvidence` affiche le résumé lorsque `summary.kind === 'reported'`. Il n'affiche le bouton de preuve brute que si `rawAllowed` est vrai ; sinon, il affiche le message de détail indisponible.
4. Le diff M05 ajoute deux cas ciblés : champ `capture` inconnu dans `document.searches[0]`, puis dans `document.searches[0].matches[0]`. Chaque cas ouvre d'abord l'ancien détail, actualise avec la projection étendue, attend le message de détail indisponible, vérifie la présence du résumé, l'absence du bouton brut et l'absence du sentinel dans le texte hôte. Le cas racine antérieur reste présent.

## Finding de couverture — non bloquant

Le helper commun `visible()` est défini comme la simple présence de `aria-label="Synthèse documentaire"`. Les deux nouveaux cas appellent `visible()`, mais ne capturent ni ne comparent le `textContent` du résumé avant et après l'actualisation. Ils démontrent donc que le conteneur de résumé reste rendu, pas que son contenu reste identique.

Contre-exemple logique : une régression qui conserverait le conteneur accessible tout en remplaçant les valeurs de synthèse par des valeurs erronées passerait encore ces deux assertions `visible()`. Ce contre-exemple concerne la force des assertions, pas un défaut observé du parser ou de la vue.

Correction de test minimale suggérée à M05 : capturer le texte du résumé après `mountReady()`, puis comparer le texte après le rafraîchissement, ou verrouiller quelques champs de résumé représentatifs (source, taille, compteurs). Aucun patch n'est appliqué à la branche M05 par Transverse.

## Exécution et limites

- Challenge effectué par lecture des blobs exacts et du diff GitHub ; aucune exécution des nouveaux tests par Transverse.
- `visible()` et les assertions de masquage ont été lues dans le fichier exact. Aucune conclusion de PASS comportemental n'est tirée de cette lecture.
- Le reçu M05 déclare lui-même `NOT_EXECUTED` pour React/Vitest, build renderer, DOM, WebKit/Safari, simulateur et iPhone physique.
- Le fichier `.tsx` reste une copie d'évidence qui importe `m05-consultation-projection.fixture.json`, tandis que le blob archivé est nommé `fixture.json`. Le handoff renderer/fixture approuvé et l'admission mobile restent requis ; aucun contournement par renommage ou exécution directe du dossier evidence.
- M05 conserve la propriété du test, de la branche, de PR94 et de toute intégration/qualification. Ce challenge n'est ni une revue GitHub formelle ni une approbation.

Aucun parser, core, vue, test M05, PR94, `ETAT.md`, branche M05, service, auth, runtime, permission, STOP, coût, déploiement, activation, Oracle ou Quant-Trade modifié. Aucun contenu refusé ou masqué consulté ou rejoué.


## Réconciliation de concurrence

Lors de la vérification finale de #21, deux commentaires Transverse supplémentaires ont été trouvés :
- #7755642005, challenge statique du même commit M05 / même test blob, publié avant le présent reçu. Son verdict est `NO_CHANGE_REQUIRED_FOR_CURRENT_TEST_DIFF`.
- #7755676409, challenge du correctif M02 / PR95. Aucun travail sur PR95 n'a été entrepris dans cette session ; ne pas le dupliquer.

Le présent reçu est donc un **complément ciblé** à #7755642005 : il ne reprend pas une seconde fois la revue de l'allowlist, mais isole la faiblesse de l'assertion de conservation du contenu du résumé. Il ne revendique ni revue indépendante formelle ni reprise exclusive du rôle.

Activité du chat prédécesseur : toujours `UNKNOWN`. Ces commentaires prouvent une activité Transverse récente dans #21, mais ne permettent pas d'identifier physiquement le fil auteur ni d'affirmer son état actuel. Aucune quiescence globale ni prise de contrôle exclusive n'est déclarée. La branche de support du présent reçu reste distincte et evidence-only ; aucune branche d'un autre titulaire n'a été modifiée.
