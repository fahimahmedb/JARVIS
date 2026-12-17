# D04 DEV : une absence littérale vérifiée, sans clôturer la tâche

La file peut désormais distinguer **« aucune occurrence dans la sélection entièrement relue »** de **« résultat inconnu ou refusé »**. Le résultat est réservé au cas où **toutes les pièces et toutes les recherches de l’ordre ont été couvertes** sans occurrence. La révision indépendante de M06 doit correspondre à la tentative originale et au manifeste D04 ; le service contrôle aussi les octets du retour, le périmètre et les compteurs d’occurrences. Un document non demandé, un résultat partiel ou une fausse décision négative face à un retour positif ne passent pas.

Le [résultat expurgé effectivement produit](evidence/literal-absence.synthetic.json) contient trois recherches sur trois pièces fictives, zéro occurrence et zéro citation. Il est lié par empreintes au vrai ordre D04 de DEV, à sa réservation dans SQLite, à sa provenance Git et à sa tentative. Le résultat ne contient ni noms de fichiers, ni chaînes recherchées, ni extraits. **Ce n’est ni une conclusion sur le sens des textes, ni la preuve que l'information n'existe nulle part ailleurs.**

- Observation : `DEV_REQUESTED_LITERALS_ABSENT`.
- État du worker : `BLOCK / D04_LITERAL_ABSENCE_REVIEWED_NO_FINISH`. Cet état interdit le rejeu sans créer de reçu de succès. Le parcours des citations positives et son critère `all_cited` restent inchangés.
- Si un STOP arrive avant la remise, le client reçoit `DEV_NEGATIVE_WITHHELD`, sans contenu de rapport courant.
- `read_negative_observation(store, task_id, expected_report_sha256=pin)` relit uniquement une preuve historique déjà enregistrée. Une base copiée avec origine ou réservation différente est refusée. Ce n'est pas une nouvelle lecture, un bail ou une autorisation ; la preuve doit être attendue sous une empreinte retenue hors de la base.

```sh
python3 -B -m unittest -v tests.test_m03_covered_absence tests.test_document_service
```

**45 tests verts**, dont la réservation réelle de la file DEV, le résultat expurgé complet et sa relecture après fermeture, une origine modifiée malgré une empreinte interne recalculée, l’absence fausse devant un retour positif, le STOP avant remise et la non-régression des citations. Aucun modèle, corpus réel, changement de production ou accès Oracle.
