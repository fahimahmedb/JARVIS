# Maillon documentaire M04 d’une tâche DEV déjà admise

`jarvis.authorized_document_reader.make_adapter(load_exact, is_running)` donne un lecteur et un vérificateur de **sept pièces explicitement déclarées**. Le producteur M03 autorise la demande et émet le bail ; M04 ne crée ni autorité ni deuxième bail. Références, commit, requêtes littérales et destinataire sont couverts par l’empreinte canonique de la demande contrôlée. Le reçu privé doit en plus correspondre à la génération, au numéro de tentative et à l’identité de bail retenus par le contrôleur.

```python
reader = make_adapter(load_exact, is_running)
observation = reader.read(bound_request, lease_binding)
projection = reader.verify(bound_request, lease_binding, observation)
```

Le lecteur appelle le garde avant/après les lectures. Le vérificateur relit les sept octets indépendamment du reçu fourni, recalcule les empreintes des objets Git, effectue les recherches, et compare son résultat intégral au reçu. Il fournit uniquement un résumé de comptage `JARVIS-M04-LEASE-DOCUMENT-CHECK/1` / `LITERAL_FIELDS_RECOMPUTED` : documents, requêtes, termes trouvés, lignes et occurrences (non chevauchantes au sein d’un terme). La projection ne comporte ni chemin, texte source, destinataire, jeton, empreinte ou n° de bail. Le test exige qu’un reçu gonflé puis re-haché ne suffise pas, même s’il reste bien formé.

## Démarche Git pour la fixture

`dev.m04.git_document_fixture.make_local_git_adapter` reste un outil de banc : confier un dépôt isolé préalimenté, un identifiant de dépôt et son commit plein. Pour chaque chemin, le chargeur résout d’abord **l’arbre de ce commit**, vérifie qu’il s’agit d’un blob de fichier ordinaire déclaré, puis lit cet objet exact et confirme le hash des octets. Il ne consulte pas HEAD, ne lance pas un fetch, ne cherche pas des fichiers et ne parcourt pas le dossier de travail. Un autre blob présent dans le même dépôt sous le HEAD n’est pas une preuve du commit ciblé.

```sh
python3 -B -m unittest -v dev.m04.test_authorized_document_reader dev.m04.test_git_document_fixture
```

Périmètre : fixture DEV, pas de dossier réel, Oracle, Qwen, client réseau, promotion, route mobile ou contrôle d’identité de production. Le garde et l’autorisation effective doivent venir du contrôleur ; l’épreuve indépendante de fin de tâche appartient au raccord M03. Un comptage littéral vérifié ne prouve pas une réponse sémantique ou une livraison en production.
