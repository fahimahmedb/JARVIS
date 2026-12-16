# Addendum — état main après correction de publication accidentelle

Date : 2026-12-16
Statut : RECOVERY_VERIFIED / NO_CHANGE_REQUIRED_FOR_M01_SOURCE_SCOPE / PARK_REBASE_TO_M01.

## Incident de publication et restauration

Un appel de création de fichier a omis le paramètre de branche et a donc écrit par erreur le fichier MAIN-RECONCILIATION-2.md sur main au commit 3231e31af76c923776bbcd07558db102c2752cb0. Ce fichier n'était pas autorisé sur main pour le rôle Transverse.

Correction immédiate :
- commit de suppression sur main : 5cabed6c0972b4b65df2cc43efb8ac13c8be9f82 ;
- diff de correction : suppression exacte du seul fichier ajouté (27 lignes) ;
- fetch du chemin sur main : 404 NOT_FOUND, fichier absent ;
- ETAT blob avant/après correction : 9523070959141fa030c5b9c36a78e3c83e09fdd6, inchangé.

La branche main conserve les deux commits dans son historique ; aucun force-push ni réécriture d'historique n'a été tenté. Le contenu de l'arbre a été restauré pour ce chemin. Aucun code, MANDAT, AGENTS, ETAT, permission, Oracle, Quant, STOP, secret, runtime ou activation n'a été modifié par cet incident. Le fichier voulu est publié sur la branche support/transverse-m01-preamble-count-review-20261216, pas sur main.

## Canon courant après correction

- Main HEAD : 5cabed6c0972b4b65df2cc43efb8ac13c8be9f82.
- ETAT blob : 9523070959141fa030c5b9c36a78e3c83e09fdd6.
- MANDAT : 7e70cc8ad2c11bf31135ba49f27c8f24862b2224.
- AGENTS : 60aacdfab4617ce65fbb07360c2ab221e604d411.
- roles/README : 49f7fc0bedcaae8897dc6a59f411e9ae8a0521a0.

## PR #102 après correction

- HEAD : 75aaaad9798a11973b64c6e0f7c33611549e4fb8.
- Base PR : 750e573d2d42a0fa229253eb722f3e03333820ee.
- État : OPEN/DRAFT.
- Compare main courant → PR : diverged, 2 commits ahead / 4 behind, merge-base 750e573d2d42a0fa229253eb722f3e03333820ee.
- Les sept chemins du delta PR sont le source M01, le test et les artefacts de preuve ; aucun ETAT.md dans le delta PR.
- Les commits main M05 ne touchent qu'ETAT.md ; le commit accidentel puis sa suppression sont neutres dans l'arbre courant. Aucun chevauchement de chemin avec le delta M01.

## Décision et prévention

Aucun rebase, merge ou mise à jour de la branche M01 par Transverse. La réconciliation du retard et l'intégration restent sous responsabilité M01. Pour toute écriture future sur une branche support, passer explicitement le nom de branche et vérifier le commit ainsi que le fichier après création. Aucun autre write sur main par Transverse dans ce relais.
