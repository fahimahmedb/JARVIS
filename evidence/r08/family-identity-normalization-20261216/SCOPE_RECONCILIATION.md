# R08 — réconciliation de périmètre après découverte d'un lot préexistant

Date de découverte : 2026-12-16, après publication du pré-enregistrement et du premier témoin de normalisation.

## Preuve découverte

Le commentaire #7758199297 signale le lot `support/r08-independence-unit-contract-20261216` @ `e5d69639a030129280beca837977889dd651397c`. Relecture read-only de ses quatre fichiers :

- reçu blob `35e6b87c479cdcbb4773d87de0ea899d38e7cf52` ;
- témoin `independence_unit_counterexample.py`, blob `7c0b0a308fa77d6611fb241f4fb5b3bcf70570cd` ;
- terminal blob `0af33333dd26e273b4cf92b72caf04ab372204f1` ;
- SHA256SUMS blob `c9b699f18b34639cb87c2915aa17d5f76312b405`.

Ce lot préexistant exécute un contre-exemple mathématique sur la dépendance de cluster malgré des origins et familles étiquetés distinctement ; il distingue `origin` (candidat unité d'échantillonnage) et `family` (groupe de transfert). Ses quatre tests ne testent pas les normalisations de libellés Unicode/casse/namespace.

## Décision de non-chevauchement

Le présent lot est conservé comme **complément étroit** : il falsifie l'utilisation d'une normalisation textuelle comme identité canonique de `family_ref` pour un claim de transfert hors famille. Il ne re-décide pas `origin` vs `family` comme unité statistique, ne rejoue pas les quatre tests du lot préexistant et ne modifie pas sa branche.

Le résultat est utile uniquement si M02 maintient une exigence de disjonction des familles pour l'estimand de transfert. Si M02 choisit un estimand qui ne requiert pas de séparation par famille, cette proposition devient `PARK` sans effet sur le contrat statistique déjà proposé.

## Limites

L'existence et le HEAD Git de la branche précédente sont prouvés ; l'activité physique du chat auteur reste `UNKNOWN`. Aucun arrêt/quiescence n'est revendiqué. Aucun merge, rebase, modification de la branche préexistante, de `main` ou de `ETAT.md`.
