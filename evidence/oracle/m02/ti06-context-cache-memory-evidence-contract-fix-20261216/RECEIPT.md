# M02 — candidat de correction du garde TI06

Date : 16 décembre 2026  
Statut : PASS_SCOPE_TI06_SINGLE_MECHANISM_CORRECTION_CANDIDATE / PARK_ADOPTION_PENDING_DISTINCT_REVIEW

## Sujet et base

- Branche source inchangée : `m02/ti06-context-cache-memory-evidence-contract-20261216` @ `8974c53e76245f7ddee287c9dbf49cb68de9e79d`, script original blob `d6d6b04428c594b593fa32596186c685f57ad604`.
- Finding reproduit dans `m02/ti06-ti07-gate-negative-challenge-20261216` @ `047a0866bf0aa4a03545375329f6494073f478f8`.
- Cette branche est un candidat de correction autonome basé sur le HEAD TI06 original ; elle ne modifie ni la branche originale ni le code produit.

## Correction minimale

Le prédicat `mechanism="cache"` refuse maintenant la présence d'un bloc `memory`, et `mechanism="memory"` refuse la présence d'un bloc `cache`. Le baseline `mechanism="none"` continue de refuser l'un ou l'autre. Les contrôles de provenance cache/mémoire sont conservés.

## Vérification réellement exécutée

Commande : `python3 -I /tmp/ti06_corrected_predicates.py`  
Environnement : CPython 3.13.5, Linux-6.18.64-x86_64-with-glibc2.41.  
Script `corrected_predicates.py` SHA-256 `7ac58255160bf63daabb1359d7fe669c0bd1d1f6ed9cd9fa00c19f45d31bfbcf`.  
Journal `run.log` SHA-256 `caceda0f224ca6824ce0b3dae9f0456519f9a6f18a399b5161fc0efa8191d715`.  
Résultat : 9/9 dispositions attendues ; baseline, cache seul et mémoire seule acceptés ; cache+mémoire, mémoire+cache et baseline avec mécanisme actif rejetés.

## Limites / décision

Prédicat synthétique seulement : ni `challenge.py` complet original, ni backend, ni cache/mémoire réels, ni modèle, ni performance n'ont été qualifiés. Aucun seuil, corpus final, holdout, runtime, permission, service, coût, Oracle, Quant, C2 ou code produit touché. C2 reste STOP/NON_EXECUTED. Aucune adoption, merge ou revue indépendante revendiquée ; PARK jusqu'à revue distincte.
