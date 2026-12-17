# M05 + R07 : sortie M04 réellement consommée par le lecteur M05

**17 décembre 2026 · D04-v1 · DEV synthétique, hors ligne · aucune admission produit**

Le producteur Python de `main` a émis trois projections que le lecteur et le parseur TypeScript du HEAD de la PR 94 ont consommées sans retouche. Chaque document présente une ligne correspondante et une absence explicite. La preuve ouverte se referme lorsque le document change, même quand les octets source sont identiques. Une absence déclarée n'est cependant pas une preuve d'absence : un témoin négatif nécessite de revenir aux pages vérifiées.

**Décision :** conserver la vérification de la requête exacte côté contrôleur et la preuve de calcul à la source. Une présentation M05 valide ne remplace ni l'une ni l'autre. Le résultat ne valide ni une fusion ni la disponibilité sur iPhone.

## Origine et nouveauté

- M04 définit le jeu D04-v1 et les trois contrôles contradictoires. Le titulaire M05 + intégration R07 écrit, exécute et publie le présent témoin. M04 produit séparément [son contrôle sur une autre révision](https://github.com/fahimahmedb/JARVIS/blob/1ec00377396180782e5871f97a9a45653ecaed1d/evidence/dot/m04-d04-v1-20261217/RECEIPT.md). Les trois SHA-256 du JSON canonique trié [concordent](https://github.com/fahimahmedb/JARVIS/blob/1ec00377396180782e5871f97a9a45653ecaed1d/evidence/dot/m04-d04-v1-20261217/terminal.log#L2-L4) ; ne pas confondre ces empreintes avec les flux bruts ci-dessous. Le commit de cette branche atteste des fichiers publiés, pas de l'identité d'un agent ni de son paramètre de réflexion.
- Le [témoin historique du lecteur M04](https://github.com/fahimahmedb/JARVIS/blob/854ed44ae0eaabc3cfc31443680b3a92e290f0bf/evidence/oracle/m04/document-path-identity-relay-20261216/RECEIPT.md) n'archivait pas ses sorties. Ces octets sont **nouveaux**. Ils ne reconstituent pas ce témoin ni celui des 1 569 octets.
- La [réconciliation historique](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/evidence/lot-09/m05-pr94-base-producer-reconciliation-20261216/RECEIPT.md) signalait la différence de base : celle de PR 94 n'offre pas `find_many`. Ici les deux côtés sont épinglés séparément. Pas de rebase, de correction de code produit ou de nouvelle voie d'exécution.

## Sources et doubles

| Composant | Sujet réellement exercé |
|---|---|
| Producteur | [`main@f4c015a33d55eaba33e0dae5d721d2738740f29a`](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/jarvis/hermes_document.py#L291-L332) : `bind_document_tool`, rappel direct `result_reader(grant,args)` vers [`document_result` et `_checked_projection`](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/jarvis/hermes_document.py#L47-L139). |
| Pages | [`jarvis/memory.py`](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/jarvis/memory.py#L65-L194) : segmentation UTF-8, vérification des pages et calcul littéral. Les cinq modules Python complets sont chargés en mémoire après vérification de leurs blobs Git. |
| Registre | [Double existant, lignes 18–61](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/tests/test_m04_projection_controller.py#L18-L61), extrait du fichier épinglé, pas le registre Hermes natif. Lecteur d’octets synthétiques, garde booléenne et portée de session fictives. Pas de transport GitHub pendant le test. |
| Consommateur | PR 94, HEAD `5c10589d4ce4f1b090fd0d11d3ca7a5db040137c` : [parseur et état de présentation](https://github.com/fahimahmedb/JARVIS/blob/5c10589d4ce4f1b090fd0d11d3ca7a5db040137c/evidence/lot-09/m05-native-terminal-boundary-20261213/consultation-native-test-reconciliation-dev/m05-consultation-summary.ts#L270-L315) et [lecteur](https://github.com/fahimahmedb/JARVIS/blob/5c10589d4ce4f1b090fd0d11d3ca7a5db040137c/evidence/lot-09/m05-native-terminal-boundary-20261213/consultation-native-test-reconciliation-dev/m05-consultation-core.ts#L93-L150). Modules entiers vérifiés par blob puis chargés sans typage par Node. Aucun composant React, DOM ou contrôle TypeScript complet. |
| État | Enveloppe locale `SYNTHETIC_DEV_ONLY` / `PINNED_CLOSED_DEV`, réponse simulée à `GET /api/status` ; aucun appel HTTP réel. Vérification du chemin, méthode, identifiants same-origin, cache no-store et refus de redirection. Sans bail, origine M03, authentification ou commande réels. |

## Témoins et limites de décision

Le projet synthétique `fixture-m04` et le commit fictif de quarante « 1 » identifient la fixture, pas le dépôt. A et B ont le même blob de 17 000 octets ; C en a 80. Lecture intercalée A0, B0, A1, B1, C0 puis trois `find_many` : **8 lectures**. Le calcul de contrôle réutilise les pages déjà reçues. Désactivation simulée : refus sans lecture supplémentaire ; le même rappel après fermeture reste refusé.

| Flux exact, UTF-8 sans LF final | Chemin et requêtes ordonnées | Octets | SHA-256 du flux non retrié |
|---|---|---:|---|
| [A](wire-a.json) | `docs/a.txt` : alpha, ABSENT_A | 792 | `5c6fad84e11384dc839cede8ce67d651ff856a22ac376e2bab2e2f5777b34185` |
| [B](wire-b.json) | `evidence/b.txt` : alpha, ABSENT_B | 796 | `bbb367d676dc2c42d0d19d0cb87b9b066cbd457db5185b7a7f75cf6a6e17c01d` |
| [C](wire-c.json) | `brief.txt` : gamma, ABSENT_C | 788 | `3de7f711bf3e91aa0dfe69cf7a2ca6e4d1d9bd280918af23287b337410c6256e` |

Les chaînes JSON du binder sont insérées telles quelles dans les enveloppes. Les trois empreintes sont recalculées avant décodage. Pour ces trois flux, l'empreinte locale après décodage coïncide aussi ; cela ne prouve pas cette propriété pour tout JSON.

| Contrôle négatif construit séparément | Observation | Décision |
|---|---|---|
| Réponse de A réétiquetée B, mais ABSENT_A conservé | Forme seule acceptée par M05. La requête de B attend ABSENT_B. | Vérification M04 et comparateur de recette refusent ; le binder renvoie `DOCUMENT_READ_REFUSED`. |
| Ordre des recherches de B inversé | Forme et chiffres plausibles. | Mêmes deux refus. |
| Le mot alpha de B est annoncé absent | Forme, chemin, requêtes et identifiants concordent. `_checked_projection` spécifie expressément un contrôle de forme, pas d'authenticité. | Recalcul sur les pages vérifiées : `RESULT_VS_PAGES`. Ce recalcul est un oracle de test, pas une nouvelle étape en service. Le détail brut du document source n'est pas envoyé au lecteur. |

Les cas contradictoires sont des **contrôles synthétiques** appliqués séparément, pas des sorties nominales. Le comparateur de requête du témoin n'est pas une fonction de PR 94. Le contrôle sur pages réemploie le moteur littéral du producteur : il vérifie la cohérence du résultat avec sa source, pas la qualité sémantique du moteur.

Le lecteur effectue huit lectures **simulées** distinctes du décompte Python. Champ inconnu : pas de détail brut. Coordonnées incohérentes : synthèse inconnue, détail refusé. Portée divergente : vue indisponible. Réponse 401 : fermeture du détail et état déconnecté. Refus documentaire : indisponible. Les anciens gestionnaires ne rouvrent pas les nouvelles preuves. Une exécution, une lecture OWNER, une réception par le modèle, un verdict métier et un achèvement vérifié restent `UNKNOWN`.

## Reproduction bornée

[Reçu de terminal](terminal.txt) · [Sortie Python intégrale](producer-output.json) · [Sortie Node intégrale](consumer-output.json) · [Empreintes](SHA256SUMS).

Exécution observée : CPython 3.12.16 et Node 24.24.0, entrées fournies en mémoire avec `--source-stdin`, scripts [producer.py](producer.py) et [consumer.mjs](consumer.mjs) identiques aux textes exécutés. Le mode alternatif de lecture depuis deux checkouts n'a pas été utilisé dans cette exécution. Pour une reproduction hors ligne, depuis ce répertoire avec deux checkouts locaux aux révisions indiquées et un dossier neuf autorisé pour les sorties :

```sh
sha256sum -c SHA256SUMS
python3 -ISB producer.py "$MAIN_CHECKOUT" > "$SCRATCH/d04.json"
node --disable-warning=ExperimentalWarning consumer.mjs "$PR94_CHECKOUT" "$SCRATCH/d04.json" > "$SCRATCH/m05.json"
cmp producer-output.json "$SCRATCH/d04.json"
cmp consumer-output.json "$SCRATCH/m05.json"
```

Les comparaisons intégrales supposent les mêmes versions des interpréteurs ; leurs versions figurent dans les sorties. Aucun téléchargement, service, coût, accès appareil ou installation n'est requis par ces scripts.

## Suite

Exiger au raccord réel l'origine et la fraîcheur M03, l'identité projet/objectif et la requête ordonnée jusqu'au résultat, sans transmettre les pages complètes à M05. Distinguer une simple absence de résultat d'une preuve de lecture. Faire vérifier le reçu exact par un non-auteur avant toute promotion. Le [contrat iPhone](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/docs/lot-09/05_M05_IPHONE_CONTRAT.md#L15-L24) et le [statut C01/C10](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/docs/lot-09/06_M05_GUIDE_OWNER.md#L7-L14) restent inchangés : pas de qualification Safari, WebKit, simulateur, appareil, auth, STOP durable, réseau réel ou intégration produit. Aucun effet sur Oracle, Quant, C2, les mandats ou les permissions.
