# M04 | Vérifier qu’une réponse a utilisé sa pièce documentaire

Le [canari Oracle ARM](https://github.com/fahimahmedb/JARVIS/blob/6d2a08df3c0e3a35c9cb7cff09901c79462a8520/dev/hermes-user-kit/oracle-arm-text-canary-20261217.json) a prouvé un aller-retour texte Hermes–Qwen (67,28 s, un appel, zéro outil). Ce nouvel essai DEV vérifie séparément le passage **demande → une lecture bornée → résultat de l’outil → réponse avec référence**. Il n’exécute pas Hermes, Qwen ou une tâche sur Oracle et ne cherche pas à rouvrir C2.

```sh
python3 -B -m dev.m04.document_canary
python3 -B -m unittest -v dev.m04.test_document_canary
```

Le double voit une fiche fictive de trois lignes. La deuxième annonce 6 vérifications prévues. La troisième consigne d’abord 3 résultats observés, puis 8 dans une deuxième fiche, avec un témoin aléatoire différent dans chaque fiche. Le témoin n’est pas dans la question. Le double doit retourner le résultat **observé**, le témoin, le chemin, la ligne LF et le SHA-256 de la bonne pièce. La référence et les octets transmis sont vérifiés par le même format de page que la lecture documentaire JARVIS.

**Résultat observé en DEV :** deux parcours synthétiques complets, chacun avec deux tours observés, un appel à la lecture locale et une référence exacte. **11/11 tests** : contrôle de la distinction prévu/observé, refus du texte seul, deuxième appel refusé, chemin/projet/commit/index incorrects refusés, refus si le résultat n’est pas repassé à la réponse, mauvais identifiant de l’appel, réponse rejouée, mauvaise ligne/SHA, réponse réécrite côté client ou témoin injecté dans la question. Le rapport ne publie ni la fiche, ni le témoin.

**Pour interpréter ce résultat :** le vérificateur établit la cohérence du transcript connu, pas sa provenance ni l’exhaustivité d’une trace fournie de l’extérieur. Un futur essai réel aurait besoin d’un témoin de transport de confiance qui compte tous les tours, associe lecture et réponse dans la même tentative, et prouve que le moteur réel a produit ces sorties. Le scénario contient son propre double ; la recette ne qualifie ni l’appel d’outil sur Oracle, ni les permissions natives, ni une véritable mission, ni le service. Aucun accès au corpus réel, à un modèle, au réseau ou à la file.
