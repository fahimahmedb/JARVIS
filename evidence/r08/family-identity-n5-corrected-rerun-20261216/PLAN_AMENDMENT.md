# R08 — amendement pré-run : intégrité du harnais de test

Date : 2026-12-16  
Statut : gelé avant exécution ; ne change ni la matrice ni les critères.

La lecture byte-exacte du runner historique révèle un défaut du harnais dans `test_casefold_can_merge_distinct_case_sensitive_ids` : la boucle parcourt N1–N5 mais l'assertion appelle N1 à chaque itération. Le test ne vérifie donc pas réellement N2–N5 pour ce cas.

Correction de test autorisée dans le nouveau témoin :
- utiliser la variable de boucle `m` dans l'assertion ;
- ajouter une assertion que N5 est exactement N3 appliqué au libellé puis associé au namespace ;
- ajouter une assertion qui compare le score N5 du runner historique épinglé (N4+namespace, 2 FN / 1 FP) au score corrigé attendu (N3+namespace, 3 FN / 1 FP).

Cette correction renforce le harnais sans modifier les neuf paires, leur vérité terrain, les six méthodes, les critères zéro-FN/zéro-FP, ni l'hypothèse pré-enregistrée. Le score N5 corrigé reste un échec du critère de compatibilité ; aucune normalisation textuelle n'est promue comme identité familiale.

Les hashes des fichiers historiques sont vérifiés dans le témoin et le terminal. Le runner historique, son pré-enregistrement et ses reçus restent inchangés.
