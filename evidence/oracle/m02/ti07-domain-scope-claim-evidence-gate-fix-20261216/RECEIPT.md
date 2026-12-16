# M02 — candidat de correction du garde TI07

Date : 16 décembre 2026  
Statut : PASS_SCOPE_TI07_HUMAN_REFERENCE_CORRECTION_CANDIDATE / PARK_ADOPTION_PENDING_DISTINCT_REVIEW

## Sujet et base

- Branche source inchangée : `m02/ti07-domain-scope-claim-evidence-gate-20261216` @ `380e310eaf4b98c0ed91dac7ad642176bcb8e3a3`, script original blob `079714c2f8ec08310618782478ffa3f857bc25f4`.
- Findings reproduits dans `m02/ti06-ti07-gate-negative-challenge-20261216` @ `047a0866bf0aa4a03545375329f6494073f478f8`.
- Cette branche est un candidat de correction autonome basé sur le HEAD TI07 original ; elle ne modifie ni la branche originale ni le code produit.

## Corrections minimales

- Horizon humain : valeur exacte de type int ou float, strictement positive et finie ; les booléens, NaN, Infinity, zéro, négatifs et chaînes sont refusés.
- Évaluateurs : deux identités distinctes, humaines, qualifiées, indépendantes et aveugles ; identité et ordre des variantes cachés ; reçu de qualification SHA-256 exigé.
- Arbitre tiers en cas de désaccord : identité distincte, humain, qualifié, indépendant et aveugle ; identité et ordre cachés ; reçu de qualification SHA-256 exigé.

## Vérification réellement exécutée

Commande : `python3 -I /tmp/ti07_corrected_predicates.py`  
Environnement : CPython 3.13.5, Linux-6.18.64-x86_64-with-glibc2.41.  
Script `corrected_predicates.py` SHA-256 `d310a190ad3bbca9413e4f68915654e9a371d706878eecdf95eef0cbf8521d8d`.  
Journal `run.log` SHA-256 `193cb90a79d733c60d60d201b4ca790401c3f99aadbc3d4721da70a4057748be`.  
Résultat : 26/26 dispositions attendues ; témoins humains qualifiés et aveugles acceptés ; horizon booléen/non fini/non positif, évaluateurs non humains/non qualifiés/non aveugles et arbitre tiers insuffisamment aveugle/qualifié rejetés.

## Limites / décision

Prédicats synthétiques seulement : aucun évaluateur humain réel, aucune référence senior/expert réelle, aucun final/holdout, aucun modèle ou niveau N1–N5 qualifié. Les reçus SHA ne prouvent pas à eux seuls la réalité des qualifications ; l'admission réelle et la séparation effective des personnes restent UNKNOWN. Aucun seuil, corpus final, runtime, permission, service, coût, Oracle, Quant, C2 ou code produit touché. C2 reste STOP/NON_EXECUTED. Aucune adoption, merge ou revue indépendante revendiquée ; PARK jusqu'à revue distincte.
