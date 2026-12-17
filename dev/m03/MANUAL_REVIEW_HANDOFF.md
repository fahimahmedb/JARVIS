# Remise documentaire manuelle : M04 → M03 → M06

Ce raccord DEV consomme deux **artefacts déjà produits**, sans lire le dossier documentaire ni ouvrir la file JARVIS. Il n'admet aucune mission de service. Il émet un JSON rattaché à un plan épinglé et à un reçu source précis ; le contrôle des observations contre les octets reste réservé à M06.

```sh
python3 -B -m jarvis.m03_manual_handoff --plan plan.json --expected-plan-sha256 "$PLAN_SHA256" --receipt m04.json > remise.json
python3 -B -m unittest -v dev.m03.test_manual_handoff
```

Le SHA-256 du plan doit venir d'une source indépendante, pas d'un champ du reçu. Si le reçu exact attendu a déjà été épinglé, ajouter `--expected-result-sha256 "$RESULT_SHA256"`. Une sortie normale (code 0) atteste **le lien** entre les artefacts, pas le contenu des documents. Un refus (code 2) ne produit pas de bordereau. Ne jamais utiliser un fichier redirigé vide comme résultat.

### Si l'opérateur dispose déjà de la capture autorisée : une seule commande

La branche contient désormais les trois implémentations et le [plan publié par M04](https://github.com/fahimahmedb/JARVIS/blob/5f953e26f722d2854ed2941d94d8da0bd5adde87/dev/m04/plans/L06-capture-f4c015a.json), recopié sans modification. **Le plan n'est pas une autorisation ; la capture réelle n'est pas fournie.** Depuis cette branche, après autorisation de la lecture des sept pièces et avec le répertoire de capture déjà disponible :

```sh
python3 -B -m jarvis.m03_manual_review_chain --plan dev/m04/plans/L06-capture-f4c015a.json --expected-plan-sha256 81b6542546b6537788abda0eed4bea2649184db25ea0e5428b5a41814cb413b5 --capture "$CAPTURE_AUTORISEE"
```

Cette commande lit les pièces dans la capture, fabrique le reçu M04, crée la remise M03, puis fait **recalculer les observations par M06 sur les octets**. Elle n'écrit pas de fichier et ne contacte aucun serveur. Le rapport final rend les identités, les empreintes et les comptes, pas les textes, les noms de fichier ou les termes recherchés. Aucune conclusion métier et aucune permission ne dérivent d'une correspondance. Pour un *autre* plan dont le mode est `LOCAL_MAIN_ONLY`, utiliser `--repo-root` plutôt que `--capture`.

Le bordereau préserve chaque terme, son chemin contrôlé, les deux empreintes Git et SHA-256, le nombre de correspondances et les dernières coordonnées LF conservées. Il sépare « non demandé » de « demandé mais absent » et recalcule les bornes par contenus distincts. Il ne contient pas les extraits, l'objectif en texte libre ni la synthèse. Son propre `handoff_sha256` est calculé sur le JSON canonique sans ce dernier champ.

## Recette réalisée

Onze tests de bout en bout et de validation sont passés (sept de remise, trois de commande et un d’archive M06) sur le **producteur M04 réel** `17f57653833ea6c188ed310a94b1ecb98a251c2b` et ses pièces synthétiques. Le test CLI vérifie aussi le refus d'un reçu dont l’empreinte attendue ne correspond pas. Aucune pièce métier ni donnée personnelle n’a servi.

Contrôle croisé supplémentaire : le même reçu a été remis à cet adaptateur et au [vérificateur M06 épinglé](https://github.com/fahimahmedb/JARVIS/blob/89356067f4f4350b761f28c20a0feac663b038ee/jarvis/m06_literal_review.py), dans un répertoire temporaire, hors service. **7 fichiers fictifs, 696 062 octets, 5 termes, 7 références, 7 coordonnées.** M06 a rendu `LITERAL_FIELDS_RECOMPUTED` et exactement les mêmes empreintes de plan et de reçu que M03. Le reçu source reproduit est `92743f9a66fae4a67b27f6384e581f88d933d97e97cc649b3fa1a3876e940643` ; le bordereau est `76808ef44c07e6876ab947960a5f301ee2272d4dbf375d42947359fb56036752`.

L'outil M06 a été publié indépendamment et repris **octet pour octet dans cette branche**, avec son test d'archive. Utilisé seul, il doit recevoir le reçu M04 original (pas le bordereau M03) et les documents déjà autorisés. Faire coïncider `result_sha256` du bordereau et `source_receipt_sha256` de la revue, ainsi que `plan_sha256`, rattache ces résultats au même calcul. Cela ne transforme pas une lecture littérale en conclusion métier ni en autorisation d'exécution.

Le test en capture historique synthétique a reproduit indépendamment les empreintes de M06 : reçu `2c9d8605f86cdf1cf234ce338732a0c25f82c966f63556efa096057916613406`, remise `203a965ee6c732abd5e2b9c25bbea7e8ce9919d35dae696e4d505f6e4cfac244`. La recette CLI couvre aussi le changement de mention sur un document synthétique (7 → 8 références), le mauvais SHA du plan et le mauvais mode (refus sans rapport).

```sh
python3 -B -m unittest -v dev.m03.test_manual_handoff dev.m03.test_manual_review_chain tests.test_m06_literal_archive
```

Pas de lecture du dossier réel, de bail, de lancement de modèle, d'intégration au contrôleur, de fusion ou de déploiement.
