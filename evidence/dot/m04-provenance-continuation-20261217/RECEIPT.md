# M04 | Raccord local du nouveau bail synthétique M03

**17 décembre 2026 · DEV synthétique exécuté : 8/8. Aucune clôture.** [Consommateur](consumer_m04.py) · [Test](witness.py) · [Terminal et remise](terminal.log) · Flux [A](wire-a.json), [B](wire-b.json), [C](wire-c.json)

Le [nouveau vecteur M03](https://github.com/fahimahmedb/JARVIS/blob/b058db6d56f4720603cd9c9644e546b3abef36d2/evidence/dot/m03-multisource-20261217/fixture_vector.json) a été recréé dans une fixture Git et SQLite locale : projet `alpha`, HEAD Git local `98c75a6fc237ce70d589f29ca2c8e6904d03697b`, propriétaire `supervisor-worker`, génération 1. L'enveloppe et la liaison concordent avec ce témoin déjà publié, mais il s'agit d'une **nouvelle instance** du bail synthétique. Le commit local n'est pas le placeholder historique à quarante « 1 » ni une référence GitHub. Les anciennes projections et citations ne sont pas réutilisées.

## Cas exécutés

| Cas | Observation |
| --- | --- |
| Trois chemins du vecteur exact sous un bail | M03 acquiert le bail une seule fois dans la fixture. M04 utilise le `Bound` proposé, lit 5 pages intégrales avant 3 projections et conserve 2 chemins distincts partageant un blob. Les trois recherches absentes sont des zéros explicites. Aucun renouvellement, second claim, `finish` ni reçu terminal du Store. |
| Cinq et six recherches sur un même chemin | M03 accepte ces entrées dans le témoin ; le consommateur refuse avant d'émettre l'interface d'observation et avant toute lecture M04. Aucun résultat tronqué. Cette garde arrive **après** le claim construit dans le témoin ; faire échouer le contrôle de compatibilité en amont évitera aussi un bail inutile. |
| Aucune recherche demandée sur C | Les pages de C restent obligatoires ; pas d'appel de recherche sur C, statut `NOT_REQUESTED`, différent d'un résultat explicitement vide. |
| Contrôle A/B sur la garde d'autorisation | Le seul `LeaseScope.is_running` reste vrai lorsque la version de l'objectif change et le producteur peut calculer un flux plausible. `Bound.assert_current` refuse l'autorisation modifiée, même si le bail n'a pas expiré. |
| Changement d'objectif pendant la lecture | Arrêt à la première observation, aucune projection remise. Restaurer l'origine ne réactive pas un `Bound` dont la révocation a été observée. |
| Changement après la dernière projection calculée | Remise entièrement refusée lors du dernier contrôle ; les résultats calculés en mémoire ne sont pas envoyés au destinataire. |
| Enveloppe au placeholder historique | Refus avant lecture même si les octets sources et la demande de base sont identiques. |

Le consommateur conserve deux contrôles différents : l'identité du `LeaseScope` reçu et la fraîcheur de l'enveloppe originale, du HEAD et de l'événement. Il ne substitue pas un lambda au callback qu'attend l'adaptateur natif. Ici les fonctions M04 exactes `document_result`, `_checked_projection` et la vérification des pages sont exécutées avec le lecteur `GitMemory.read_document` du dépôt local impliqué, **sans** démarrer le registre natif, un transport GitHub ou Hermes. Les protections sont observées aux points d'appel ; aucune garantie atomique d'un effet réel, d'un changement invisible entre deux contrôles ou d'une clôture n'en découle.

## Remise à M06

Les trois fichiers sont les chaînes JSON observées exactement, sans LF. Ils sont extraits du champ `wires` de la ligne `OUTPUT` de la trace (pas régénérés après coup). Le même résultat donne SHA‑256 de la forme canonique (JSON trié compact UTF-8) et de la forme brute ; les deux valeurs ne sont pas interchangeables. Statut `LOCAL_SYNTHETIC_PROJECTION_READY_NOT_CITED_NOT_FINISHED`, avec revue M06 distincte encore nécessaire. Le fait que le lecteur local ait vérifié ces données fictives ne démontre ni origine authentifiée, ni acceptation par le modèle, ni usage iPhone.

## Reproduction bornée

Le témoin lit les fichiers suivants sous leurs noms d'entrée, rehash avant et après, reconstruit le fichier M03 depuis la postimage exacte du patch et **n'exécute aucune méthode de test historique**. Il réutilise seulement les helpers de fixture déjà publiés. Dossiers temporaires propres, Git local sans hooks ni protocoles, audit Python refusant les sockets, CPython 3.12.16, sortie 0. Le dossier extérieur privé, vide après nettoyage automatique du témoin, a aussi été retiré.

| Nom d'entrée | Source épinglée | Blob Git |
| --- | --- | --- |
| `jarvis/__init__.py` | [octets source](https://github.com/fahimahmedb/JARVIS/blob/072b166c1936a3065cd025dfa57a66f8c18a09a9/evidence/m03/catalog-consumer-regression-relay1714-20261216/source/jarvis/__init__.py) | `0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51` |
| `jarvis/core.py` | [octets source](https://github.com/fahimahmedb/JARVIS/blob/072b166c1936a3065cd025dfa57a66f8c18a09a9/evidence/m03/catalog-consumer-regression-relay1714-20261216/source/jarvis/core.py) | `b9b480dbcf5847aefcf73803223a67473f65b57d` |
| `jarvis/model.py` | [octets source](https://github.com/fahimahmedb/JARVIS/blob/072b166c1936a3065cd025dfa57a66f8c18a09a9/evidence/m03/catalog-consumer-regression-relay1714-20261216/source/jarvis/model.py) | `7bb5dae15b35432b3efdf552f57cdeb5cb0722b4` |
| `jarvis/memory.py` | [octets source](https://github.com/fahimahmedb/JARVIS/blob/072b166c1936a3065cd025dfa57a66f8c18a09a9/evidence/m03/catalog-consumer-regression-relay1714-20261216/source/jarvis/memory.py) | `74fe8113f3512d58450d3342d33ed8cdaebd8d56` |
| `jarvis/supervisor.py` | [octets source](https://github.com/fahimahmedb/JARVIS/blob/072b166c1936a3065cd025dfa57a66f8c18a09a9/evidence/m03/catalog-consumer-regression-relay1714-20261216/source/jarvis/supervisor.py) | `4be0ec9cee0976e6d5ea779a7c73b6a48155864f` |
| `jarvis/hermes_document.py` | [octets source](https://github.com/fahimahmedb/JARVIS/blob/0368c7cc2661c09f43cd033e37a2e78dff332b5b/jarvis/hermes_document.py) | `0fb21b03a364f84774ef4c25f3697fefb11547b9` |
| `test_supervisor.py` | [octets source](https://github.com/fahimahmedb/JARVIS/blob/072b166c1936a3065cd025dfa57a66f8c18a09a9/evidence/m03/catalog-consumer-regression-relay1714-20261216/source/tests/test_supervisor.py) | `5113c36aaec67afd23169413f7a253ce60b92566` |
| `test_document_bundle_fixture.py` | [octets source](https://github.com/fahimahmedb/JARVIS/blob/b058db6d56f4720603cd9c9644e546b3abef36d2/evidence/dot/m03-multisource-20261217/test_document_bundle_fixture.py.txt) | `f07424feb1f1db98993995208dfc891149003010` |
| `proposal.patch` | [octets source](https://github.com/fahimahmedb/JARVIS/blob/b058db6d56f4720603cd9c9644e546b3abef36d2/evidence/dot/m03-multisource-20261217/proposal.patch) | `3ad729ac64014e6ce5cc158c59b49d07a873794e` |
| `fixture_vector.json` | [octets source](https://github.com/fahimahmedb/JARVIS/blob/b058db6d56f4720603cd9c9644e546b3abef36d2/evidence/dot/m03-multisource-20261217/fixture_vector.json) | `e805e5053e23449496055b76e8de6807c90b38ff` |
| `jarvis/document_bundle_fixture.py` | Postimage vérifiée du patch M03, aucune installation | `5ab66c564fd71b944480cef04347ce8340cb8736` |

Ajouter `consumer_m04.py` au même dossier d'entrée. Depuis un environnement DEV autorisé à créer son unique dossier temporaire privé :

```sh
python3 -I -S -B witness.py --input-dir /copie/des/pieces --scratch-parent /scratch/prive
```

| Fichier | Octets | SHA-256 |
| --- | ---: | --- |
| `consumer_m04.py` | 5284 | `3ec88cc24bfcc619d5d96ecf957dd4a4bbbbd19710d76de591ef88b4c197f6a3` |
| `witness.py` | 16078 | `951a5a16168af6ef1dc57550a400fc281173098b04aeed3bb7ab045795f908fd` |
| `terminal.log` | 6124 | `9928254a074df47f0767a0d4247dd721b840cc02a98fc3f1a1eb99585f63ded1` |
| `wire-a.json` | 792 | `6ff0bc4815c3f92a77d275642a56782139b22f12a1eab902704f3bb7d3b2834d` |
| `wire-b.json` | 796 | `93504577de83f8e8da32b854be6745b55b733280460a31242b759dc838005802` |
| `wire-c.json` | 788 | `850218001220e1d1eda9582e81e93d2d69238a0d668e1a15fed7e0f5b510def0` |

**Conclusion limitée.** Preuve de composition DEV uniquement ; les conditions d'autorisation, la validation indépendante des citations et le vrai producteur d'objectif restent nécessaires. Rien dans le code produit, la PR, les droits ou `main` n'a changé.
