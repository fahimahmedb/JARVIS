# M04 | Remise profilée et sélection d'un seul document

**17 décembre 2026 · DEV Git/SQLite local · 10 groupes de tests réussis, aucune clôture.** [Remise](profiled-handoff.json) · [Consommateur](profiled_m04.py) · [Témoin](profiled-witness.py) · [Terminal](profiled-terminal.log)

Le producteur M03 [a désormais lié le profil M04 au bail de son prototype](https://github.com/fahimahmedb/JARVIS/blob/058f2b344857be9ded57d5059ff4d437d421a847/evidence/dot/m03-preclaim-profile-20261217/RECEIPT.md). Le consommateur proposé exige cette liaison à son tour. Il vérifie le plan et son empreinte contre l'événement détenu par le contrôleur, **avant** d'accepter un lecteur ; il rapproche ensuite chaque opération réellement effectuée du plan exact et recontrôle l'autorité avant la sélection. Aucun ajout de droit par le consommateur.

| Identité observée | Valeur |
| --- | --- |
| HEAD du Git local synthétique | `98c75a6fc237ce70d589f29ca2c8e6904d03697b` |
| Liaison M03 historique | `fc683269fad550af86926cef2e3f63e074e87a75eb7500cc91a9f8937352cc78` |
| Liaison au profil | `cbfe8e47bdb56f287ef7da466ebc39cc5fc985bf08a2855c51466bb6405d456a` |
| Compatibilité | `c1497dbd9f6fb30014313336bfa8af8d898f923de2120140304b69c7d35ba6ee` |
| Profil M04 canonique | `6e726098a3e71ac40bb0a0cc117217aba70b5b34b7675a9142e007915764c415` |

## Résultats qui changent la recette

- **Nominal** : 8 lectures locales, 5 pages intégrales avant les 3 recherches, une seule sélection remise. Le flux brut de chaque document reste identique au résultat de [la première composition](https://github.com/fahimahmedb/JARVIS/blob/f7ae5ba0f42e71eab64ea64b388653f554099910/evidence/dot/m04-provenance-continuation-20261217/RECEIPT.md). Les trois fichiers ne sont pas redistribués dans ce lot ; la sortie du témoin énumère leurs empreintes exactes.
- **Contre-épreuve** : le chemin historique sans profil produit les mêmes trois flux. La voie profilée le refuse avant même de demander le premier lecteur. L'ancien identifiant de bail ne remplace pas l'identifiant profilé. Un plan qui se recalcule et compte toujours huit opérations mais transfère une page de A à B est refusé si son empreinte diffère de l'événement distinct du contrôleur.
- **Traçabilité d'observation** : une neuvième lecture est écartée avant la source ; une liste de huit opérations dont le dernier littéral diffère est écartée avant remise. Compter n'est pas vérifier l'ordre ni la demande.
- **Sortie pour M05** : une sélection explicite d'un chemin seul donne son flux JSON inchangé. Présenter A sous B est refusé même si leurs octets source sont identiques et que les champs d'empreinte du paquet sont remplacés. Un tableau de chemins est refusé ; pour C sans recherche, le contrôleur retourne `NOT_REQUESTED` et aucune projection. Le statut de tâche et les citations restent hors document. Aucun changement dans le lecteur R3.
- **Fraîcheur** : changer le profil ou la demande avant la vue renvoie un refus, même si le paquet vient d'être calculé. Ce contrôle aux frontières n'est pas une transaction distribuée atomique.

Le [reçu M06 précédent](https://github.com/fahimahmedb/JARVIS/blob/387a4de54424ca1cec9cd5f0ea11c5597bfb1bc4/evidence/dot/m06-assurance-continuation-20261217/proof.json) corrobore les octets du flux mais ne contient pas la liaison profilée. Il ne valide pas cette nouvelle remise. Le résultat conserve `NEW_REVIEW_OF_THIS_PROFILED_HANDOFF_REQUIRED` et `task_finish=NOT_EXECUTED`. En outre, le HEAD ci-dessus n'est pas un commit GitHub, mais la réinstanciation exacte du Git de fixture. Pas de service, de donnée réelle, de source Oracle, d'activation, de navigateur ni d'usage natif.

## Reproduction bornée

Dix nouveaux groupes ; aucun groupe historique réexécuté. Matérialisation de la postimage M03 `62c05be7aafcfe07a97480ef10742a36feac77d8` par application stricte des diff sur les octets épinglés, vérification avant/après, puis import en mémoire. Réutilisation des helpers historiques de fixture, côté Git et SQLite uniquement : hooks et protocoles Git désactivés, audit Python refusant les sockets, propre dossier privé nettoyé, CPython 3.12.16 sortie 0. Une acquisition par fixture opérée par M03, aucune acquisition supplémentaire, renouvellement ou clôture par M04. État de la file et compteur d'événements inchangés après liaison. Le mode CLI peut lire les mêmes octets sous les noms suivants :

| Nom local | Pièce épinglée | Blob Git |
| --- | --- | --- |
| `jarvis/__init__.py` | [octets source](https://github.com/fahimahmedb/JARVIS/blob/072b166c1936a3065cd025dfa57a66f8c18a09a9/evidence/m03/catalog-consumer-regression-relay1714-20261216/source/jarvis/__init__.py) | `0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51` |
| `jarvis/core.py` | [octets source](https://github.com/fahimahmedb/JARVIS/blob/072b166c1936a3065cd025dfa57a66f8c18a09a9/evidence/m03/catalog-consumer-regression-relay1714-20261216/source/jarvis/core.py) | `b9b480dbcf5847aefcf73803223a67473f65b57d` |
| `jarvis/model.py` | [octets source](https://github.com/fahimahmedb/JARVIS/blob/072b166c1936a3065cd025dfa57a66f8c18a09a9/evidence/m03/catalog-consumer-regression-relay1714-20261216/source/jarvis/model.py) | `7bb5dae15b35432b3efdf552f57cdeb5cb0722b4` |
| `jarvis/memory.py` | [octets source](https://github.com/fahimahmedb/JARVIS/blob/072b166c1936a3065cd025dfa57a66f8c18a09a9/evidence/m03/catalog-consumer-regression-relay1714-20261216/source/jarvis/memory.py) | `74fe8113f3512d58450d3342d33ed8cdaebd8d56` |
| `jarvis/supervisor.py` | [octets source](https://github.com/fahimahmedb/JARVIS/blob/072b166c1936a3065cd025dfa57a66f8c18a09a9/evidence/m03/catalog-consumer-regression-relay1714-20261216/source/jarvis/supervisor.py) | `4be0ec9cee0976e6d5ea779a7c73b6a48155864f` |
| `jarvis/hermes_document.py` | [octets source](https://github.com/fahimahmedb/JARVIS/blob/0368c7cc2661c09f43cd033e37a2e78dff332b5b/jarvis/hermes_document.py) | `0fb21b03a364f84774ef4c25f3697fefb11547b9` |
| `test_supervisor.py` | [octets source](https://github.com/fahimahmedb/JARVIS/blob/072b166c1936a3065cd025dfa57a66f8c18a09a9/evidence/m03/catalog-consumer-regression-relay1714-20261216/source/tests/test_supervisor.py) | `5113c36aaec67afd23169413f7a253ce60b92566` |
| `test_document_bundle_fixture.py` | [octets source](https://github.com/fahimahmedb/JARVIS/blob/b058db6d56f4720603cd9c9644e546b3abef36d2/evidence/dot/m03-multisource-20261217/test_document_bundle_fixture.py.txt) | `f07424feb1f1db98993995208dfc891149003010` |
| `fixture_vector.json` | [octets source](https://github.com/fahimahmedb/JARVIS/blob/b058db6d56f4720603cd9c9644e546b3abef36d2/evidence/dot/m03-multisource-20261217/fixture_vector.json) | `e805e5053e23449496055b76e8de6807c90b38ff` |
| `bundle-v1.patch` | [octets source](https://github.com/fahimahmedb/JARVIS/blob/b058db6d56f4720603cd9c9644e546b3abef36d2/evidence/dot/m03-multisource-20261217/proposal.patch) | `3ad729ac64014e6ce5cc158c59b49d07a873794e` |
| `supervisor-resume.patch` | [octets source](https://github.com/fahimahmedb/JARVIS/blob/b3b07a9e1bde0644f757bebd2bb97a83f095bc26/evidence/dot/m03-admit-next-20261217/supervisor.patch) | `7c742dc3f43e8aacb8c3e735d7272e9c5ea1e324` |
| `closure-expiration.patch` | [octets source](https://github.com/fahimahmedb/JARVIS/blob/9711cb5231d4299b879235555a1df4853d6ce921/evidence/dot/m03-bundle-fence-20261217/proposal.patch) | `7ffaeccea0196a6cbf5f758a79c28c7f6f6e0874` |
| `partial-restoration.patch` | [octets source](https://github.com/fahimahmedb/JARVIS/blob/9a801ee4256701f521ef79b9a8762d2a653f6c40/evidence/dot/m03-partial-snapshot-20261217/proposal.patch) | `957880d5ba0cbde6b8ff9d1475cdc802cad401ef` |
| `profile-proposal.patch` | [octets source](https://github.com/fahimahmedb/JARVIS/blob/058f2b344857be9ded57d5059ff4d437d421a847/evidence/dot/m03-preclaim-profile-20261217/proposal.patch) | `7f4cea9278b85afc79b4ae41262c37eecac8c634` |
| `consumer_m04.py` | [octets source](https://github.com/fahimahmedb/JARVIS/blob/f7ae5ba0f42e71eab64ea64b388653f554099910/evidence/dot/m04-provenance-continuation-20261217/consumer_m04.py) | `aacb6c05b2c581988a15d2b218b828246a1f51b5` |
| `preflight_m04.py` | [octets source](https://github.com/fahimahmedb/JARVIS/blob/bb614fbc3b041d1034d9143368124e86331a16ae/evidence/dot/m04-provenance-continuation-20261217/preflight_m04.py) | `1529e16d8b26785590626b78113cf9d97335b133` |
| `profile.json` | [octets source](https://github.com/fahimahmedb/JARVIS/blob/bb614fbc3b041d1034d9143368124e86331a16ae/evidence/dot/m04-provenance-continuation-20261217/profile.json) | `3dc109c60b23243b169597583009a7438f082003` |
| `m06-legacy-proof.json` | [octets source](https://github.com/fahimahmedb/JARVIS/blob/387a4de54424ca1cec9cd5f0ea11c5597bfb1bc4/evidence/dot/m06-assurance-continuation-20261217/proof.json) | `a6067e01cdc4959e4afbf6f784b1040941d05fd7` |

Ajouter `profiled_m04.py` dans le dossier d'entrée. Exécuter uniquement sur un dossier de travail DEV autorisé à créer sa fixture temporaire : `python3 -I -S -B profiled-witness.py --input-dir /copie/des/pieces --scratch-parent /scratch/prive`.

| Fichier publié | Octets | SHA-256 |
| --- | ---: | --- |
| `profiled_m04.py` | 7293 | `c52a8f3cd49a81ee3f1989613d105e91f52d9c2cc6d49e2d7ae6964704d342ab` |
| `profiled-witness.py` | 20201 | `39116f9efa5bffd0137b1731eff8eda9ec1b0f27139411a6f8141a5042abb960` |
| `profiled-terminal.log` | 3527 | `81fc71e6dc0930d990145e39c8fd9566428648ec3f8699cbedcb0ca80978f21f` |
| `profiled-handoff.json` | 2529 | `22bcf0dc5b624a5272486cfdf2a1e4b68b0d0bbfa5fd08b0992f474ddf1d5e76` |

**Suite :** relier la décision M06 à cette liaison exacte, conserver la revue indépendante et les preuves durables, et n'utiliser le résultat que dans un cycle ayant une autorité authentifiée et un rendu admis. Cette branche d'évidence ne modifie ni code produit, ni contrôle d'accès, ni `main`.
