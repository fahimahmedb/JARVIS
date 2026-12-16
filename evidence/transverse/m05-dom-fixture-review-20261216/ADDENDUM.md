# Addendum — réconciliation M05 après le pin canonique du chemin natif

Date : 2026-12-16
Statut : NO_CHANGE_REQUIRED_FOR_STATIC_FIXTURE_REVIEW / PARK_NATIVE_DOM_EXECUTION.

## Main et ETAT actuels

- Main observé : 9b11db30c6cdfad5f8019d34d11f77419d1a3be0.
- ETAT blob : 9523070959141fa030c5b9c36a78e3c83e09fdd6.
- MANDAT : 7e70cc8ad2c11bf31135ba49f27c8f24862b2224.
- AGENTS : 60aacdfab4617ce65fbb07360c2ab221e604d411.
- roles/README : 49f7fc0bedcaae8897dc6a59f411e9ae8a0521a0.

## Évolution de la branche M05

ETAT épingle désormais la branche dev/m05-dom-disclosure-fixture-20261216 à eec33891c45940cd40788aa853702975f872c0a2 au lieu de 11dd6aa350ed88bdbb0da9036c455ca447c7fabb.

Le commit eec33891c45940cd40788aa853702975f872c0a2 ajoute uniquement une section documentaire Native test path boundary au reçu M05. Les blobs relus restent inchangés :
- reçu M05 46e0697bb45c477fb34a31ba3bf9a15bda3a75a9 ;
- test 695dd7bd7ddb41c9d0736a730ef0abca48adbdd0 ;
- parser 52728b0d74aa43760636970346a125f04741cfd2 ;
- vue 79d24a044cc6791640375236f1c10d30be5fd625 ;
- core 3199bb1029367c2a2d446aaf3c827e304f358c06 ;
- fixture 979100eaf07db4b9183ea510e83e01c0e26cbf1e.

## Effet sur le challenge Transverse

Le challenge statique reste valide. La frontière de chemin est maintenant explicitement documentée par M05 : le fichier .tsx sous evidence/ importe m05-consultation-projection.fixture.json, tandis que le blob d'évidence est fixture.json. Le handoff natif doit matérialiser le même blob sous le nom importé ; ne pas exécuter directement le dossier evidence et ne pas renommer artificiellement pour obtenir un succès.

React/Vitest, WebKit/Safari, simulateur et iPhone restent NON_EXECUTED / UNKNOWN ; l'admission native/mobile reste BLOCK. Aucun test n'a été exécuté par Transverse. Aucun changement de code, branche M05, PR94, main, ETAT, permission, endpoint, service, auth, Oracle, Quant, STOP, coût, runtime, déploiement ou activation.
