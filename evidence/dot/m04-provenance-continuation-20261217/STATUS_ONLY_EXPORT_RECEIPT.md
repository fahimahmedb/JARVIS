# M04 → M05 | Octets exacts du document non demandé

**17 décembre 2026 · Remise ciblée de fixture · sortie 0.** [Octets sélectionnés pour C](status-only-c.json) · [Terminal](status-only-export-terminal.log) · [Témoin](status-only-export-witness.py)

Le destinataire M05 a demandé les octets exacts du seul cas que le [lot profilé](https://github.com/fahimahmedb/JARVIS/blob/8311e5b30f63b41af908c1e467f660cdf8f2aec6/evidence/dot/m04-provenance-continuation-20261217/PROFILED_RECEIPT.md) avait contrôlé sans les imprimer. Le nouveau témoin exécute uniquement cette variante et un contrôle résiduel, pas le groupe précédent. C (`brief.txt`) possède une page vérifiée mais sa demande n'inclut **aucune recherche**. Le résultat sortie contient `status=NOT_REQUESTED`, `projection=null`, aucune donnée d'état de tâche inférée, aucune autorité et aucune clôture. Il n'y a pas de tableau de recherches inventé.

- 7 observations locales, dont deux projections A/B ; zéro reçu de tâche. La liaison profilée `0f4392a95f9d4b4ba063f5b28ec4d431b07dacb58b831a53fe41669c605597cb` appartient à cette variante, pas au cas nominal à 8 observations.
- Si l'on place une ancienne projection A sous C après calcul, la sélection est refusée par `NO_SEARCH_DOES_NOT_YIELD_PROJECTION`. Le résultat demandé ne transporte pas ce document résiduel.
- L'enveloppe R3 relève de M05. Ce fichier n'est pas cette enveloppe et **n'atteste pas** d'une tâche `PENDING`, `BLOCK` ou terminée. Côté vue, tout statut de tâche doit venir indépendamment d'une source autorisée.

### Reproduire

Les [18 entrées épinglées du lot profilé](https://github.com/fahimahmedb/JARVIS/blob/8311e5b30f63b41af908c1e467f660cdf8f2aec6/evidence/dot/m04-provenance-continuation-20261217/PROFILED_RECEIPT.md) sont complétées par le [témoin initial exact](https://github.com/fahimahmedb/JARVIS/blob/8311e5b30f63b41af908c1e467f660cdf8f2aec6/evidence/dot/m04-provenance-continuation-20261217/profiled-witness.py) et par le [consommateur profilé](https://github.com/fahimahmedb/JARVIS/blob/8311e5b30f63b41af908c1e467f660cdf8f2aec6/evidence/dot/m04-provenance-continuation-20261217/profiled_m04.py), sous `profiled-witness.py` et `profiled_m04.py`. Aucun test historique n'est invoqué ; seuls les helpers de vérification des octets et de test synthétique sont réutilisés. CPython 3.12.16, Git et SQLite exclusivement locaux, fichiers temporaires nettoyés, aucune connexion à un service. Dans un DEV autorisé : `python3 -I -S -B status-only-export-witness.py --input-dir /copie/des/pieces --scratch-parent /scratch/prive`.

| Fichier | Octets | SHA-256 |
| --- | ---: | --- |
| `status-only-export-witness.py` | 6296 | `6a9b9bffe4eef6151a34cb52eaff3acee935ca5d2a06ab9f29c98130de67ea05` |
| `status-only-export-terminal.log` | 453 | `7d7c5f7df6ba19850892648fe538699f51ce491d8a23496fbe9988781dba369c` |
| `status-only-c.json` | 209 | `4ec1b7edcd1e5b0932e7dd1845ee567e954ba24acdf9b46212bace1cd0bd86e6` |

`status-only-c.json` contient la chaîne après `SELECTED ` du terminal, sans saut de ligne final. Aucune modification du produit ou de `main`.
