# Addendum — réconciliation après les deux commits M01 sur main

Date : 2026-12-16
Statut : NO_CHANGE_REQUIRED_FOR_PR102_SOURCE_SCOPE / PARK_REBASE_AND_INTEGRATION_TO_M01.

## Canon actuel

- Main HEAD : 40e30385722cf87f1d5d80b4bc4a641e8c1c4145.
- ETAT blob : caae329250d662916eb2529219a193ce82b3f90d.
- MANDAT : 7e70cc8ad2c11bf31135ba49f27c8f24862b2224.
- AGENTS : 60aacdfab4617ce65fbb07360c2ab221e604d411.
- roles/README : 49f7fc0bedcaae8897dc6a59f411e9ae8a0521a0.

Depuis f6d7affe7d3cd1f692cb5e986c0f2e6763b5a4cb, main a deux commits M01 : dépôt du reçu systemd policy counterexample et mise à jour ETAT. Le delta main est limité à ETAT.md et evidence/m01/systemd-requisite-guard-policy-counterexample-20261216/RECEIPT.md ; ce lot M01 reste sous la responsabilité de M01 et n'est pas repris ici.

## PR #102

- HEAD : 75aaaad9798a11973b64c6e0f7c33611549e4fb8.
- Base PR : 750e573d2d42a0fa229253eb722f3e03333820ee.
- État : OPEN/DRAFT.
- Compare main courant → PR : diverged, 2 commits ahead / 8 behind, merge-base 750e573d2d42a0fa229253eb722f3e03333820ee.
- Les sept chemins du delta PR sont le source M01, le test et les preuves de stabilité de préambule.
- Les chemins main depuis la merge-base sont ETAT.md et le reçu systemd M01 ; intersection vide.

## Publication accidentelle déjà restaurée

L'ajout accidentel MAIN-RECONCILIATION-2.md au commit 3231e31af76c923776bbcd07558db102c2752cb0 a été supprimé au commit 5cabed6c0972b4b65df2cc43efb8ac13c8be9f82. Le chemin reste 404/absent sur main. L'historique conserve les deux commits ; ETAT et code n'ont pas été modifiés par cet incident. Aucun autre write Transverse sur main.

Décision : aucun rebase, merge ou modification de PR #102 par Transverse. Le retard et l'intégration restent sous responsabilité M01.
