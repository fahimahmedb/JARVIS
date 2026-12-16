# Addendum — réconciliation canonique après le reçu M03 T8

Date : 2026-12-16
Statut : NO_CHANGE_REQUIRED_FOR_M01_SOURCE_SCOPE / PARK_REBASE_AND_INTEGRATION_TO_M01.

## Canon courant

- Main HEAD observé : a4b9cdb0156979b087007538a6c0493e4bb66b03.
- ETAT blob : 5b4314f034c2180c6db21a8333557de12017fa47.
- MANDAT : 7e70cc8ad2c11bf31135ba49f27c8f24862b2224.
- AGENTS : 60aacdfab4617ce65fbb07360c2ab221e604d411.
- roles/README : 49f7fc0bedcaae8897dc6a59f411e9ae8a0521a0.

Depuis le main après restauration 5cabed6c0972b4b65df2cc43efb8ac13c8be9f82, un commit M03 documentaire a ajouté T8 request provenance dans ETAT.md uniquement. Il ne modifie aucun fichier M01 ni les règles de rôle.

## PR #102

- HEAD : 75aaaad9798a11973b64c6e0f7c33611549e4fb8.
- Base PR : 750e573d2d42a0fa229253eb722f3e03333820ee.
- État : OPEN/DRAFT.
- Compare main courant → PR : diverged, 2 commits ahead / 5 behind, merge-base 750e573d2d42a0fa229253eb722f3e03333820ee.
- Sept chemins dans le delta PR : source M01, test et reçus de preuve.
- Delta main depuis la merge-base : ETAT.md uniquement. Aucun chevauchement de chemin avec le delta PR.

## Correction de publication rappelée

Le fichier MAIN-RECONCILIATION-2.md a été ajouté accidentellement à main au commit 3231e31af76c923776bbcd07558db102c2752cb0, puis supprimé exactement au commit 5cabed6c0972b4b65df2cc43efb8ac13c8be9f82. Le chemin a été vérifié absent sur main ; ETAT est resté au même blob 9523070959141fa030c5b9c36a78e3c83e09fdd6 lors de cette restauration. L'historique conserve les deux commits. Aucun autre write Transverse sur main dans ce relais.

Décision : aucun rebase, merge ou modification de la branche M01 par Transverse. Le retard, la revue formelle distincte et l'intégration restent sous responsabilité M01.
