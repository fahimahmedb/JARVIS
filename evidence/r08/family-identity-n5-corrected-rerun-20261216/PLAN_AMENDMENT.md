# R08 — correction du plan amendé (retrait d'une fausse alerte)

Date : 2026-12-16  
Statut : RETRACTED / correction factuelle post-run ; ne change ni protocole, ni matrice, ni résultats.

La version précédente de ce fichier affirmait que le test historique `test_casefold_can_merge_distinct_case_sensitive_ids` réutilisait N1 à chaque itération. Cette affirmation était erronée : elle provenait d'une première transcription locale manuelle fautive du runner.

Vérification de la source canonique exacte :
- runner historique : Git blob `a404cfec44a17f29ac5d61eeca6e2fcecdd86a5f`, SHA-256 `bdbe476d7c7df769db065dee6d8cdee552d1585e2cf1a417391e8703382de897` ;
- dans ce blob, la boucle utilise bien la variable `m` dans l'assertion ; le test historique n'avait pas ce défaut ;
- le témoin corrigé conserve ce test sans modification. Aucun correctif de cette boucle n'a été exécuté.

La correction réelle du témoin reste uniquement :
`norm(value, "N4" if method == "N5" else method)`
vers
`norm(value, "N3" if method == "N5" else method)`
dans le chemin N5, avec deux tests additionnels portant sur N5 pré-enregistré et la comparaison au score historique. Le diff exact est conservé dans `DIFF.patch`.

La version précédente de cet amendement reste visible dans l'historique Git ; ce fichier la rétracte explicitement. Le pré-enregistrement historique, les neuf paires, les vérités terrain, les six méthodes et les critères n'ont pas changé.
