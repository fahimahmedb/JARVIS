# M06 I7.c — note d'exécution oracle v1.4

Tentative initiale : commande combinée `experiment.py` puis `oracle_check.py`, fenêtre outil 120 s. Le calcul principal a émis son terminal `PASS_SCOPE_M06_I7C_SYNTHETIC_RESEARCH_PROTOCOL_ONLY`, mais la commande combinée a atteint le timeout avant que l'oracle initial ne produise un terminal. Aucun PASS d'oracle n'est revendiqué pour cette tentative.

Cause ensuite vérifiée dans le code épinglé : deux boucles internes répétaient inutilement `math.fsum` sur les mêmes fenêtres. Le correctif minimal est consigné dans `ORACLE_CORRECTION_V1_4.md`, commit `922c7ed2836568e8201a652e5d5fe3464e2b37e1`. L'oracle corrigé a été exécuté séparément, a terminé avec exit 0 et a fait correspondre 7/7 métriques.
