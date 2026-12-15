# M06 I7.c — correction technique de l'oracle v1.4

La première implémentation d'oracle, hash SHA-256 `8ebd20f52daa56cfcd10b067c5509238e090646ab5321376a16b1e58e1eef86d`, a été lancée après le calcul principal mais n'a pas terminé dans la fenêtre d'exécution : deux boucles internes répétaient inutilement `math.fsum` sur la même fenêtre. Aucun résultat ni verdict de cet oracle n'est retenu.

Correction minimale : supprimer ces deux boucles redondantes et calculer une seule fois les mêmes fenêtres avec `math.fsum`. Les indices, données, graines, métriques, comparaisons, tolérance `1e-15` et critères restent strictement identiques. Aucun code du générateur ou de l'expérience principale n'est modifié.

Nouveau hash SHA-256 engagé avant l'exécution de l'oracle corrigé : `3aaf41b39f159c55d157914f0af1ebbb3e0dddcda88daf466a49f628e349671d`.

Cette correction porte uniquement sur le temps de calcul de la vérification indépendante ; elle ne transforme pas le timeout précédent en réussite et ne change aucun seuil ni résultat expérimental.
