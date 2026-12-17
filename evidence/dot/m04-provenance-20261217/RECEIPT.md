# M04 | Vérification de provenance D04-v1

**17 décembre 2026 · DEV synthétique · lecture seule · résultat vérifié.** [Vérificateur](verify.py) · [Archive de la demande](archive.json) · [Reçu exportable](proof.json) · [Terminal](terminal.log)

Un résultat peut correspondre à une demande réécrite, sans répondre à la demande d'origine. Le contrôle livré distingue trois éléments : les octets de la demande initiale, l'enveloppe qui fixe son périmètre et le descripteur de la tentative. Il rapproche ensuite chaque résultat et chaque référence de citation d'artefacts déjà publiés. Le reçu contient des empreintes et des liens, pas les pages ni les extraits.

## Décision de recette

- **Nominal vérifié.** Huit pièces primaires ont été relues aux blobs exacts, dont les trois réponses de M05. Les trois chemins rejoignent le terminal du producteur et l'index de citations indépendant. `docs/a.txt` et `evidence/b.txt` ont le même blob source mais des empreintes de requête différentes.
- **Contre-exemple observé.** La réponse A réétiquetée en B et une archive soi-disant originale qui demande aussi `ABSENT_A` sont cohérentes localement. Le contrôle de l'empreinte d'enveloppe indépendante les refuse ; ni le chemin ni une preuve de citation ne suffisent à reconstituer la demande. L'original de B attend `ABSENT_B`.
- **Dix refus observés**, dont une demande ayant la même valeur JSON mais des octets différents, un objectif différent malgré la compatibilité des résultats, une autre génération ou un autre commit, un flux M05 réencodé, un original absent, une clé JSON dupliquée, un reçu portant la citation du mauvais chemin et une tentative de faire passer le reçu synthétique pour un droit réel. Deux lectures du reçu aboutissent à la même empreinte ; le mode `confirm` la recalcule depuis l'archive et les pièces reçues, pas depuis une valeur déclarée par le reçu.

L'empreinte de requête par chemin porte sur `{"path":...,"commit":...,"find_many":[...]}` en JSON canonique UTF-8 (clés triées, séparateurs virgule/deux-points, pas de LF). L'empreinte de la demande d'origine porte sur **ses octets exacts** ; ceux-ci sont conservés sans transformation en base64 dans l'archive. Les empreintes du flux brut M05 et de sa valeur JSON canonique restent distinctes. Les citations sont rapprochées par identité dans deux artefacts M06 ; **ce travail ne réexécute pas la vérification des citations**, ni les anciens tests M04/M05.

## Pièces requises pour reproduction hors ligne

Déposer les octets bruts des huit fichiers ci-dessous sous leurs noms locaux dans un dossier de consultation neuf. Ne pas copier depuis une vue qui reformate le JSON. Les révisions et les hashs de blobs sont fixés dans le vérificateur, indépendamment de celui qui fournit l'archive à vérifier.

| Nom local | Pièce d'origine | Blob Git |
| --- | --- | --- |
| `m03-handoff.md` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/b3b07a9e1bde0644f757bebd2bb97a83f095bc26/evidence/dot/m03-admit-next-20261217/HANDOFF.md) | `589d97294577997869d48fefdd2c89f15f1f2db0` |
| `m04-terminal.log` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/1ec00377396180782e5871f97a9a45653ecaed1d/evidence/dot/m04-d04-v1-20261217/terminal.log) | `ca5c0c921bfe3cc71205859d109988354cbc507e` |
| `wire-a.json` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/b6a33d4d5fc91cf1e0dcc6d74e8557db50f3efd7/evidence/dot/m04-m05-consumer-20261217/wire-a.json) | `077f238ac1772e3e01c20982914a3ee54a64b377` |
| `wire-b.json` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/b6a33d4d5fc91cf1e0dcc6d74e8557db50f3efd7/evidence/dot/m04-m05-consumer-20261217/wire-b.json) | `8b44490b4409dae40e108c97d3b7b4174611d2c6` |
| `wire-c.json` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/b6a33d4d5fc91cf1e0dcc6d74e8557db50f3efd7/evidence/dot/m04-m05-consumer-20261217/wire-c.json) | `84ef64368dbf81dac03f081d5e19be7fb2fbedab` |
| `m06-handoff.json` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/3ad0fbc16aa7adbd8e2c6de3f46d0deeb09ff298/evidence/dot/m06-routing-20261217/d04-handoff.json) | `c457fcb2e7e950a86ff6b869ee840b17a1d91c93` |
| `m06-citation.log` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/3ad0fbc16aa7adbd8e2c6de3f46d0deeb09ff298/evidence/dot/m06-routing-20261217/d04.log) | `fbe2777ab9b8647a1c51c88f36a938149d6847d0` |
| `m04-fixture.py` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/1ec00377396180782e5871f97a9a45653ecaed1d/evidence/dot/m04-d04-v1-20261217/d04.py) | `a26b168292ea70ccce2fac61a57bb4193c1401fe` |

Depuis le dossier contenant le vérificateur et les trois fichiers d'archive, interpréteur Python standard, sans réseau ni dépendance :

```sh
python3 -I -S -B verify.py confirm archive.json /chemin/vers/pieces proof.json
python3 -I -S -B verify.py test archive.json /chemin/vers/pieces proof.json
```

L'exécution observée a utilisé CPython 3.12.16 avec les mêmes octets passés en mémoire par `--stdin` (fixture construite une seule fois depuis la définition de première vague, pas dérivée des flux). Le [terminal](terminal.log) contient la sortie du test et la confirmation séparée. Tableau d'intégrité :

| Fichier | Octets | SHA-256 |
| --- | ---: | --- |
| `verify.py` | 19639 | `10514667baab573584a992bfaa2930b3e6cc6c3ef2c5eed43081e2f54f9aa6ca` |
| `archive.json` | 2135 | `2553a484f1b5fee3f6835921d1e33d5843ee3b6f80e7636018edcc3b8c81092b` |
| `proof.json` | 4215 | `f00651a8d2ffad9b0883e479e019f7b095f9978a5bffa5259f4b5aa75da4e7e8` |
| `terminal.log` | 1274 | `15db0dc192bc6b413c13d9fb258a6fd2fdb479d5b56152a0c7719fab65b7a55a` |

## Limite et raccord

La référence de commit à quarante « 1 » reste fictive. Les empreintes nomment ce jeu exact : elles ne constituent ni une signature d'autorité, ni une lecture d'un bail vivant, ni une preuve d'exécution ou de clôture. Un prochain témoin ayant un vrai HEAD Git synthétique ou une génération différente est **un nouveau sujet** : ne pas lui attribuer ces résultats. Il devra fournir ses propres entrées, requêtes figées, preuves de lecture et références M06 avant toute décision d'adoption. Une vérification réelle devrait obtenir l'archive authentifiée par un canal indépendant, lier sa version à l'unique bail et vérifier l'autorité au moment de la clôture. En particulier, ne pas archiver en clair une demande réelle sensible sur le modèle de cette fixture.

Aucun modèle, accès réel, pipeline, Store, Oracle ou iPhone lancé. Aucun changement de code produit, de droits, de PR ou de branche principale.
