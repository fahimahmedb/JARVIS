# Erratum — préenregistrement R08 origin-calibration

Date : 2026-12-16  
Référence : `PRE_REGISTERED.md`, section « Données synthétiques gelées ».

La formulation « chaque cas porte un `origin_id` et un `case_id` uniques ; les identifiants sont disjoints entre fenêtres » était imprécise.

Clarification exacte, conforme au générateur exécuté :
- `origin_id` est une étiquette de provenance catégorielle (`A` ou `B`), stable et réutilisée dans les trois fenêtres ;
- `case_id` est unique pour chaque observation et inclut la fenêtre ; aucun `case_id` n'est réutilisé entre fenêtres ;
- chaque fenêtre contient deux origines distinctes A et B, avec 900 et 100 observations respectivement.

C'est une correction de formulation uniquement. Les données, proportions, nombres de succès, seeds, seuils, politique de routage, budget, métriques, critères de décision et code exécuté ne changent pas. Le préenregistrement original reste conservé sans réécriture.
