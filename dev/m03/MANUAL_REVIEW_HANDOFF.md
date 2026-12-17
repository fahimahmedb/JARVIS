# Remise documentaire manuelle : M04 → M03 → M06

Ce raccord DEV consomme deux **artefacts déjà produits**, sans lire le dossier documentaire ni ouvrir la file JARVIS. Il n'admet aucune mission de service. Il émet un JSON rattaché à un plan épinglé et à un reçu source précis ; le contrôle des observations contre les octets reste réservé à M06.

```sh
python3 -B -m jarvis.m03_manual_handoff --plan plan.json --expected-plan-sha256 "$PLAN_SHA256" --receipt m04.json > remise.json
python3 -B -m unittest -v dev.m03.test_manual_handoff
```

Le SHA-256 du plan doit venir d'une source indépendante, pas d'un champ du reçu. Si le reçu exact attendu a déjà été épinglé, ajouter `--expected-result-sha256 "$RESULT_SHA256"`. Une sortie normale (code 0) atteste **le lien** entre les artefacts, pas le contenu des documents. Un refus (code 2) ne produit pas de bordereau. Ne jamais utiliser un fichier redirigé vide comme résultat.

Le bordereau préserve chaque terme, son chemin contrôlé, les deux empreintes Git et SHA-256, le nombre de correspondances et les dernières coordonnées LF conservées. Il sépare « non demandé » de « demandé mais absent » et recalcule les bornes par contenus distincts. Il ne contient pas les extraits, l'objectif en texte libre ni la synthèse. Son propre `handoff_sha256` est calculé sur le JSON canonique sans ce dernier champ.

## Recette réalisée

Les sept tests de cette branche sont passés sur le **producteur M04 réel** `17f57653833ea6c188ed310a94b1ecb98a251c2b` et ses pièces synthétiques. Le test CLI vérifie aussi le refus d'un reçu dont l’empreinte attendue ne correspond pas. Aucune pièce métier ni donnée personnelle n’a servi.

Contrôle croisé supplémentaire : le même reçu a été remis à cet adaptateur et au [vérificateur M06 épinglé](https://github.com/fahimahmedb/JARVIS/blob/89356067f4f4350b761f28c20a0feac663b038ee/jarvis/m06_literal_review.py), dans un répertoire temporaire, hors service. **7 fichiers fictifs, 696 062 octets, 5 termes, 7 références, 7 coordonnées.** M06 a rendu `LITERAL_FIELDS_RECOMPUTED` et exactement les mêmes empreintes de plan et de reçu que M03. Le reçu source reproduit est `92743f9a66fae4a67b27f6384e581f88d933d97e97cc649b3fa1a3876e940643` ; le bordereau est `76808ef44c07e6876ab947960a5f301ee2272d4dbf375d42947359fb56036752`.

L'outil M06 est publié sur **une branche distincte**. Il doit recevoir le reçu M04 original (pas le bordereau M03) et les documents déjà autorisés. Faire coïncider `result_sha256` du bordereau et `source_receipt_sha256` de la revue, ainsi que `plan_sha256`, rattache ces résultats au même calcul. Cela ne transforme pas une lecture littérale en conclusion métier ni en autorisation d'exécution.

Pas de lecture du dossier réel, de bail, de lancement de modèle, d'intégration au contrôleur, de fusion ou de déploiement.
