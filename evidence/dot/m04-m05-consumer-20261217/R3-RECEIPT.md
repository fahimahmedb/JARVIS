# M05 + R07 : variation bornée sur le lecteur R3 sélectionné

**17 décembre 2026 à 10 h 23 UTC · DEV synthétique hors ligne.** Les trois sorties réellement produites par M04 et archivées dans le [premier témoin PR 94](https://github.com/fahimahmedb/JARVIS/blob/b6a33d4d5fc91cf1e0dcc6d74e8557db50f3efd7/evidence/dot/m04-m05-consumer-20261217/RECEIPT.md) sont aussi acceptées par les modules complets du lecteur et du parseur R3 sélectionnés. Sur le document B, **trois signaux de reprise pendant une lecture en cours n'ont entraîné qu'une seule lecture simulée**. La réponse 401 simulée suivante, après C, a annulé la lecture sans lire son contenu, effacé le détail ouvert et produit l'état déconnecté.

## Ce qui est nouveau

- Le [témoin antérieur de présentation](https://github.com/fahimahmedb/JARVIS/blob/f0f8ccaf1a19209b385806075e62f8924456baa4/evidence/lot-09/m05-document-path-identity-relay1810-20261216/RECEIPT.md) employait des données créées séparément et n'exécutait pas le lecteur complet. Le présent essai exerce `createConsultationReader`, `parseConsultation`, le calcul d'empreinte, la synthèse et l'état de présentation des **deux modules R3 entiers**. Ce ne sont pas les modules du HEAD de PR 94.
- Entrée : [`producer-output.json` au premier commit](https://github.com/fahimahmedb/JARVIS/blob/b6a33d4d5fc91cf1e0dcc6d74e8557db50f3efd7/evidence/dot/m04-m05-consumer-20261217/producer-output.json), SHA-256 `72bcbbd641f82dde6f9735da55ce3357a3c4c7d93ff92746deb33d7232e60e37`. Sorties A, B, C inchangées ; aucune réexécution de Python. Les blocs de preuve du premier commit sont conservés sans modification.
- Source : [overlay d'entrée](https://github.com/fahimahmedb/JARVIS/blob/5e52ea2e7686931e79387cba057901ba9ac86a31/evidence/lot-09/m05-r3-selected-overlay-inputs-20261216/overlay-input.patch), Git blob `59778c3d3cb49ac29ff8e44cc5d911c836a53ea0`. Extraction en mémoire des deux seuls fichiers ajoutés, sans appliquer le patch : core 165 lignes `b98e569f635597d8f5cf5a63660de4f85ee58592`, summary 334 lignes `920e255b6fe025a6c6880050775bdf6d9957e330`. Identités Git recalculées avant chargement par Node, conformes à [la transition sélectionnée](https://github.com/fahimahmedb/JARVIS/blob/5e52ea2e7686931e79387cba057901ba9ac86a31/evidence/lot-09/m05-r3-selected-overlay-inputs-20261216/PIN_TRANSITION.json).
- La maquette de réponse réemploie le statut synthétique du premier essai. Pour chaque changement A → B → C, la préférence de lecture de détail est effacée, un gestionnaire périmé ne peut pas la rouvrir ; chaque ouverture est une action de test explicite. Pour chaque document : une correspondance, un zéro explicite, l'empreinte exacte et les états de lecture, de réception, de résultat métier, d'exécution et d'achèvement vérifié à `UNKNOWN`.

## Exécution et vérification

- [Script intégral](r3-reader.mjs), SHA-256 `8f5cda0cc1356e04f6651d8d1ab439bd27c21dc51b439c0f040a9be4dfd9f444` ; [sortie intégrale](r3-output.json), SHA-256 `8b570c923e3edc6b5b865da8d19d6a51d2e5ff1254ca270120bb34fa2156eb6e`.
- Node v24.24.0, exit 0. Script exécuté sous forme de texte exact, `node --disable-warning=ExperimentalWarning --input-type=module -e <texte> -- --source-stdin`, entrée JSON en mémoire avec les champs `patch` et `archive` (chaînes UTF-8 d'origine). Quatre lectures simulées, trois corps lus, zéro requête réseau. Aucune attente réelle du délai de 8 s.
- Reproduction alternative avec fichiers déjà disponibles, dans ce répertoire, sans installation :

```sh
sha256sum -c SHA256SUMS
sha256sum -c R3-SHA256SUMS
node --disable-warning=ExperimentalWarning r3-reader.mjs "$R3_CHECKOUT/evidence/lot-09/m05-r3-selected-overlay-inputs-20261216/overlay-input.patch" producer-output.json
```

Le mode fichier est fourni pour reproduction ; le témoin observé utilise l'entrée standard. M05 est l'auteur du témoin. Une éventuelle revue du premier lot ne s'étend pas à cette variation.

## Limites

Il s'agit du lecteur et de fonctions de présentation avec réponse simulée, pas de l'application ou d'une authentification réellement révoquée. Aucune exécution de serveur, React, DOM, WebKit, Safari ou iPhone ; aucun writer, build, accès hôte, déploiement, rebase ni changement de permission. [Le contrat de remise M03](https://github.com/fahimahmedb/JARVIS/blob/b3b07a9e1bde0644f757bebd2bb97a83f095bc26/evidence/dot/m03-admit-next-20261217/HANDOFF.md) reste proposé, sans extension du bail. La correction des requêtes et la vérification des résultats sur les pages sources restent distinctes de la présentation ; les trois contrôles contradictoires du premier lot ne sont pas revendiqués comme rejoués sur R3. Aucune modification du verdict mobile.
