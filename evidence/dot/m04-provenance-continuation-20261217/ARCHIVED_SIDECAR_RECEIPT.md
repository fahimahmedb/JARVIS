# M04 → M05 · Joindre l’avis M06 sans le glisser dans le document

**17 décembre 2026 · DEV hors ligne, aucune clôture.** [Remise de preuves](archived-sidecars.json) · [Adaptateur](archived-sidecar.py) · [Terminal](archived-sidecar-terminal.log)

M06 a produit un avis **sur la même remise profilée**. Ce raccord le rend utilisable sous forme de métadonnées séparées par chemin : le flux documentaire reste octet pour octet celui du producteur ; le lecteur n'a pas à ajouter un champ de citation dans le JSON du document. La compatibilité de l'avis est vérifiée à partir de la demande d'origine, des huit observations ordonnées, du dossier M04 exact et de l'identifiant de liaison profilée. Les vérifications de citations de M06 ne sont pas rejouées.

## Observation

- A, B et C nominaux : 3 remises archivées, une par chemin, avec empreintes du flux et du texte cité distinctes. Sur A/B les octets source sont identiques, les preuves par chemin ne sont pas interchangeables. Le statut reste « texte relu dans la fixture » ; vérité métier inconnue et bail live non observé.
- C non demandé : même chemin, **autre plan et autre liaison**. La variante [capturée à la source](https://github.com/fahimahmedb/JARVIS/blob/d84fbd1135baa58ede31bb4724e436741d9b5a83/evidence/dot/m04-provenance-continuation-20261217/status-only-c.json) donne seulement `document:null, document_sha256:null, document_notice:DOCUMENT_NOT_REQUESTED`, sans citation et sans état de tâche ajouté. C nominal a un document cité ; C non demandé ne peut pas emprunter sa citation. Le [témoin M05 distinct](https://github.com/fahimahmedb/JARVIS/blob/9685e7946727abdf57d4bdf087a078af5ee32f42/evidence/dot/m05-render-continuation-20261217/STATUS-ONLY-RECEIPT.md) a consommé cette source C exacte dans sa proposition de vue sans document, non intégrée à R3.
- **Six refus** : citation nominale attachée à C non demandé, mauvaise liaison à la sélection, sélection de plusieurs chemins, avis historique non profilé, avis présenté comme donnant une autorité, empreinte de citation profilée déplacée d'un chemin à l'autre.

Aucun modèle ni Store exécuté par cet adaptateur. Aucune hypothèse que des archives Git prouvent un bail actuel, un statut de tâche, une lecture utilisateur, une autorisation, une exécution réelle ou la clôture. Le document et son statut ne sont jamais présentés ensemble pour la variante sans recherche. Le `sidecar` est une pièce de preuve séparée, pas un nouveau schéma : aucun candidat R3 ou fichier produit n'est modifié ici.

## Reproduire

CPython 3.12.16 sortie 0, dix blobs exacts, lectures en mémoire ; ni transport ni appel de citation. Fournir les fichiers suivants sous leur nom d'entrée, puis `python3 -I -S -B archived-sidecar.py /copie/des/pieces`.

| Nom d’entrée | Source | Blob Git |
| --- | --- | --- |
| `m03-vector.json` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/b058db6d56f4720603cd9c9644e546b3abef36d2/evidence/dot/m03-multisource-20261217/fixture_vector.json) | `e805e5053e23449496055b76e8de6807c90b38ff` |
| `m04-profiled.json` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/8311e5b30f63b41af908c1e467f660cdf8f2aec6/evidence/dot/m04-provenance-continuation-20261217/profiled-handoff.json) | `cfe0d168d7906445c84f1992b338e2624d3d45fb` |
| `m06-prior.json` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/387a4de54424ca1cec9cd5f0ea11c5597bfb1bc4/evidence/dot/m06-assurance-continuation-20261217/proof.json) | `a6067e01cdc4959e4afbf6f784b1040941d05fd7` |
| `wire-a.json` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/f7ae5ba0f42e71eab64ea64b388653f554099910/evidence/dot/m04-provenance-continuation-20261217/wire-a.json) | `394209d8bda65e9e4e9f60f0c2d0af9da1747eef` |
| `wire-b.json` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/f7ae5ba0f42e71eab64ea64b388653f554099910/evidence/dot/m04-provenance-continuation-20261217/wire-b.json) | `3302172287439a10ec41e829547df040cd24f32b` |
| `wire-c.json` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/f7ae5ba0f42e71eab64ea64b388653f554099910/evidence/dot/m04-provenance-continuation-20261217/wire-c.json) | `fc197c953d26d234ef43398837847c147dec731c` |
| `m06-profiled.json` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/334ee9082b4a3c734eeee2b00fe4c827a2a0ff80/evidence/dot/m06-assurance-continuation-20261217/profiled-citation-proof.json) | `afa78a118512a0292fd1053af5004e9e2416ab28` |
| `m06-profiled.log` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/334ee9082b4a3c734eeee2b00fe4c827a2a0ff80/evidence/dot/m06-assurance-continuation-20261217/profiled-citation-terminal.log) | `14cd6806d56f1e53ba94ff1e58e1bf2a5bc3442f` |
| `c-not-requested.json` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/d84fbd1135baa58ede31bb4724e436741d9b5a83/evidence/dot/m04-provenance-continuation-20261217/status-only-c.json) | `0695a5921d72eac6230b540d3b996c9fdc2c2d4f` |
| `c-not-requested.log` | [fichier épinglé](https://github.com/fahimahmedb/JARVIS/blob/d84fbd1135baa58ede31bb4724e436741d9b5a83/evidence/dot/m04-provenance-continuation-20261217/status-only-export-terminal.log) | `78ac735c274b7784ba69807004ce553c63402992` |

| Fichier publié | Octets | SHA-256 |
| --- | ---: | --- |
| `archived-sidecar.py` | 13380 | `14d9dd0ecf1f0f8ac33b0cbe1a7a553f8348d7f26dfeb6ff352587cb3c7e67dd` |
| `archived-sidecar-terminal.log` | 4112 | `e3cb13f2c42be75fe6c932ba02d06e0ed2a80bd3c37d2ed35046a23137a8c311` |
| `archived-sidecars.json` | 3380 | `f82521faca5794519f38b0d013365215c025aed15447340e7f79ba46c2cf9e84` |

**Suite honnête :** cette remise est vérifiée pour le fixture archivé. Le prochain gain réel requiert le passage contrôlé en produit (contrôleur d'autorité, preuve de lignée, cycle et rendu admis). Aucun nouveau rejeu en l'absence de cette preuve.
