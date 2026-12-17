# M04 | D04-v1 : lier les réponses aux requêtes et aux pages vérifiées

**DEV synthétique, 17 décembre 2026. Décision : retenir le contrôle de réception comme proposition ; aucune admission, aucun déploiement.** [Témoin exact](d04.py) · [Sortie complète](terminal.log)

Deux documents ont les mêmes octets mais des noms distincts. A demande « alpha » et « ABSENT_A », B demande « alpha » et « ABSENT_B ». La forme d'une réponse ne prouve ni qu'elle répond à la bonne demande, ni qu'une recherche déclarée vide l'était vraiment. Il faut garder la requête initiale séparément et confronter le résultat aux pages complètes, avant de le transmettre comme preuve.

## Ce qui a changé

Le [témoin historique par chemin](https://github.com/fahimahmedb/JARVIS/blob/854ed44ae0eaabc3cfc31443680b3a92e290f0bf/evidence/oracle/m04/document-path-identity-relay-20261216/RECEIPT.md) couvrait une autre fixture ; ses réponses n'étaient pas archivées. D04-v1 est un **nouveau cas**, pas une reconstitution de ces réponses. Le [besoin multi-source](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7778721886) subsiste : le [Supervisor sélectionné](https://github.com/fahimahmedb/JARVIS/blob/072b166c1936a3065cd025dfa57a66f8c18a09a9/evidence/m03/catalog-consumer-regression-relay1714-20261216/source/jarvis/supervisor.py#L76-L104) dérive une seule source et [vérifie la première](https://github.com/fahimahmedb/JARVIS/blob/072b166c1936a3065cd025dfa57a66f8c18a09a9/evidence/m03/catalog-consumer-regression-relay1714-20261216/source/jarvis/supervisor.py#L167-L192). Ce code M03 a été lu, pas exécuté ici. Jamais d'ajout de source au bail existant.

## Observation

- Un nominal : 3 chemins, 2 blobs distincts, 5 pages intercalées A0/B0/A1/B1/C0 avant les recherches. Pour chaque chemin, un résultat positif et un zéro explicite. Sorties en couverture modèle `EXCERPTS_ONLY` ; aucun modèle utilisé.
- 23 refus attendus observés. Les 13 contrôles préalables négatifs ont ensemble déclenché zéro appel de lecture. Les 10 autres couvrent page manquante, ordre, confusion de chemins, source absente, substitution des requêtes A→B, permutation, zéro manquant, divergence du SHA, faux zéro et révocation avant remise. Il s'agit de contrôles du témoin, pas de 23 tests produit maintenus.
- Contre-exemple décisif : les requêtes B et ses métadonnées sont correctes, mais « alpha » est faussement déclaré absent. [Le validateur de forme](https://github.com/fahimahmedb/JARVIS/blob/0368c7cc2661c09f43cd033e37a2e78dff332b5b/jarvis/hermes_document.py#L88-L103) accepte ce cas, conformément à sa portée. La proposition le refuse (`RESULT_VS_PAGES`) après [vérification des pages](https://github.com/fahimahmedb/JARVIS/blob/0368c7cc2661c09f43cd033e37a2e78dff332b5b/jarvis/memory.py#L107-L154) et recalcul local de chaque recherche. Aucun accès externe additionnel.
- Un résultat « forme correcte » ou le même blob ne suffit donc pas. Les trois empreintes `ROW` et leur ordre dans `HANDOFF` servent à M05 et M06. Forme canonique : SHA-256 du JSON décodé, clés triées, séparateurs virgule/deux-points, UTF-8 sans échappement ASCII forcé ni LF terminal.

## Portée et reprise

Le témoin importe en mémoire cinq fichiers complets de [0368c7cc](https://github.com/fahimahmedb/JARVIS/tree/0368c7cc2661c09f43cd033e37a2e78dff332b5b), avec vérification des cinq identités Git avant import. Il utilise `document_result`, `_checked_projection`, `verify_document_pages` et `document_matches` du candidat. Le lecteur est synthétique. Le recalcul des recherches réutilise la même primitive, et non un deuxième moteur indépendant ; le nominal vérifie séparément les comptes et extraits attendus. Il ne s'agit pas d'une preuve d'exhaustivité générale.

L'archive, le bail, l'origine, la version, la tête Git et la disponibilité sont simulés. L'identifiant de commit constitué de quarante « 1 » est fictif. Le test ne crée ni ne clôt un bail et n'authentifie personne. Il n'exécute ni Store, ni Supervisor, ni registre natif, ni application mobile. Le statut de remise reste `FIXTURE_ONLY_PENDING_SEPARATE_CITATION_REVIEW` ; pas de décision d'adoption M04, M05 ou M06. Aucun service, droit, projet réel, STOP, code produit, main ou PR modifié.

**Suite** : M03 doit d'abord disposer d'une enveloppe authentifiée avant le claim (projet, tâche, origine et empreinte de la demande, version de l'objectif, SHA du commit, manifeste, chemins ordonnés et recherches originales, règle de citation), liée par le contrôleur à l'unique propriétaire/génération. Sans cette enveloppe, refuser le lot multi-source. Une fois la voie producteur sélectionnée, M05 pourra confronter la remise à ces empreintes ; M06 devra vérifier séparément les citations avant clôture. Ce témoin n'ajoute pas la persistance des citations au [reçu existant](https://github.com/fahimahmedb/JARVIS/blob/9a5b1348af660518a490df79357280f15c925047/evidence/r07/joint-selected-cycle-relay1710-20261216/PERSISTENCE_READBACK.md).

## Reproductibilité

Python 3.12.16 isolé (`-I -S -B`), sans installation. La première tentative de transfert des sources par here-document a échoué avant Python (système de fichiers en lecture seule). Même témoin inchangé ensuite transmis par argument `-c`, avec `--stdin` et les cinq fichiers en JSON par pipe, sortie 0. Le journal conserve la sortie du témoin fonctionnel ; aucun résultat n'est attribué à la première tentative. Pour reproduire hors ligne à partir d'une copie du candidat exact, depuis le répertoire du témoin :

```sh
python3 -I -S -B d04.py /chemin/vers/checkout-0368c7cc
```

| Fichier | Octets | SHA-256 |
| --- | ---: | --- |
| d04.py | 10373 | `c2dc73d723b41c081e9702eaa36dcb8b969c013d92611d633e995980a2635c84` |
| terminal.log | 2133 | `c1bcc86caf2d366bb36439394d4dd1ddf0a1a96adad32fe9b81bde91d3a72c05` |
