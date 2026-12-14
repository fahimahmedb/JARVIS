# DEV support — observation de dérive d'un snapshot SQLite (14 décembre 2026)

Accélérateur de projet, lot indépendant sans revendication de M03. Base 7d3e09d0cc6d55dd708ded8905c5054dcb63013d, trois sources identiques aux blobs locaux contrôlés par le test : projecteur 1c0370c3bc6a772138d907074b8d39b1069a402d, DDL c76b9e8ea1918f02019d02e7715610b46fcd7d5f, impact Astra ae3466fdae146e20b8045cba71dc85a8a9cdbf94. Aucune modification du projecteur.

## Preuve

Exécution locale Python/SQLite 3.46.1 : `python -B test_snapshot_drift.py`, 5/5, exit 0. Test blob 92ead3db0e1c9b4dc41f91fbc3c3d12073897c5b ; log brut a4b753d3fc3e36ab2f9d401c0c3daead63f2cbbe. Bases temporaires créées pour le test, writer et reader mode=ro distincts, commits WAL réellement effectués. Pas de modèle, d'accès à un hôte Oracle ni au board réel.

Contre-exemple observé : une première lecture ancre le snapshot ; un writer prend ensuite une tâche. Le même reader, dans sa transaction, retourne encore DEV_GRAPH_ONLY, tâche todo et aucune prise. Même PRAGMA main.data_version ne change pas dans cette transaction. Une fois ROLLBACK effectué, data_version change ; une nouvelle lecture retourne RECONCILE et recheck a,b. Le test met volontairement à l'épreuve la prémisse snapshot_current=True sur un fixture ; il ne démontre ni défaut de l'algorithme de graphe sous son contrat, ni incident runtime.

## Raccord minimal proposé au contrôleur existant

- Sur la même connexion privée, read-only, hors transaction, après admission et vérifications d'identité/scope existantes : relever data_version avant BEGIN.
- Effectuer la lecture bornée dans une seule transaction. Garder le résultat provisoire hors publication. Terminer la transaction et relever data_version de nouveau sur cette même connexion, hors transaction.
- Si différent, inconnu ou erreur : ne pas publier la projection comme actuelle ; utiliser UNKNOWN ou la réconciliation existante, sans boucle de retry ajoutée. Même une écriture dans un autre scope peut provoquer ce refus conservateur ; ne rien divulguer sur ce scope.
- Si identique : uniquement « aucune dérive observée dans cette fenêtre », pas preuve autonome de fraîcheur, d'identité, de scope, de quiescence, de STOP, d'autorité ni d'exécution. Un commit après le second contrôle reste possible et a été testé. L'attestation du contrôleur et les critères de publication restent applicables.

Ne pas comparer les valeurs entre connexions. Ne pas injecter snapshot_current=True sur le board réel à partir de ce seul contrôle ; ne pas substituer au lecteur fermé PINNED_CLOSED_DEV ni modifier ses garanties. Aucun nouveau gate d'admission, verrou, runtime, scheduler, action hôte, merge main ou qualification. Réutiliser au prochain raccord frais M03 uniquement si pertinent ; sinon PARK. Lot support libéré, pas de claim concurrent.
