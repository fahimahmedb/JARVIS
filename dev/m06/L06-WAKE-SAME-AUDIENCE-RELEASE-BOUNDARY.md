# L06 · le réveil ne transfère pas le mandat, qualification du paquet distincte

**Fenêtre de vérification :** candidat [M03 `c716ec12069924eedb0c90ed13ea1154d691d6c4`](https://github.com/fahimahmedb/JARVIS/blob/c716ec12069924eedb0c90ed13ea1154d691d6c4/dev/m03/WAKE-ORIGINAL-AUDIENCE.md), [reçu auteur](https://github.com/fahimahmedb/JARVIS/blob/c716ec12069924eedb0c90ed13ea1154d691d6c4/dev/m03/evidence/wake-original-audience.synthetic.json) (blob `39e4c56b827e73a4044441c84bb866aa83658d32`). Le [contrôle de la relecture historique](L06-ISSUER-AUDIENCE-CONTINUITY.md) reste distinct et n’a pas été rejoué.

| Capacité vérifiée sur base synthétique | Verdict indépendant | Ce qui réfuterait le résultat |
|---|---|---|
| Demande en attente, réveil d’une autre audience | **PASS.** Aucun appel au contrôle de taille ni au lecteur, aucune modification du dossier ; tâche ordinaire indépendante terminée. L’audience d’origine produit ensuite une preuve et la relit, source retirée : une seule tentative, génération 1. | Changement d’état, appel au fournisseur de taille, ou nouveau bail sans auteur habilité. |
| Bail interrompu puis arrivé à échéance | **PASS.** Réveil d’une autre audience : mêmes octets SQLite. La seule audience d’origine met en quarantaine à la génération 2, sans nouveau bail et sans reçu ; un nouveau passage n’a pas d’effet. | Deuxième reprise, reçu inattendu, écriture ou événement par le réveil hors audience. |
| Paquet effectif, chemin privé et performance | **NON COUVERT.** #133 documente un réveil natif Oracle ARM après SIGHUP du processus producteur sur un autre build ; #131 documente l’inscription distincte du nœud de test mais pas la remise Safari. Ces preuves ne peuvent pas être additionnées comme une exécution bout en bout. | Les pièces qui lèvent la réserve sont le manifeste du même paquet contenant les deux blobs exacts, une remise privée autorisée rattachée à ce même reçu et l’observation corrélée du même run. |

**Exécution M06 :** deux tests d’auteur ciblés `-k test_other_service_wake_`, 2/2 en 0,392 s, code 0. Vérification des états de résultat de chaque test en mémoire, 13 champs concordants avec le reçu auteur ; les IDs/empreintes générés par les deux bases sont propres à la session, pas supposés identiques. Clés et bases jetables, aucun accès Oracle, Mac ou route.

```sh
env -i HOME=/nonexistent TMPDIR=/tmp PATH=/usr/local/bin:/usr/bin:/bin LC_ALL=C.UTF-8 python3 -B -m unittest discover -s tests -p test_m03_authorized_documents.py -k test_other_service_wake_ -v
```

Huit blobs exacts vérifiés avant cette exécution :

- `jarvis/authorized_documents.py` · `c12e29d619c239959f2ade733850aeebfa712008`
- `tests/test_m03_authorized_documents.py` · `535249382ab614edf4b49a1552da1b0fc52a3e79`
- `jarvis/core.py` · `ec895071ccf0accc97dbad4aaf90a96f4baef173`
- `jarvis/daemon.py` · `e96c5e6f9fbbaab1dc9305a830b77d3122fa0169`
- `jarvis/supervisor.py` · `62ed5b7bf05927feedf5d79ec00eaa3c5466670f`
- `jarvis/authorized_document_reader.py` · `36eb90d12151d2447b323b2a96fc8b3ae5a0f67d`
- `dev/m01/document_ed25519.py` · `14b59390cbb9337436b46db5562d6b6deb974505`
- `dev/m04/git_document_fixture.py` · `58ad1792aeaa8ad4ee4e6cf48fe416d250857e3c`

## Frontière d’adoption, constat distinct sans rejeu

- Le [manifeste M01 observé à `44d6a0201120a65582b257bb9f1e5256e7bab956`](https://github.com/fahimahmedb/JARVIS/blob/44d6a0201120a65582b257bb9f1e5256e7bab956/dev/m01/document-worker-closure/packaged-service/service-pins-latest.json) rend `core.py=93ce9301…`, `authorized_documents.py=692bf634…`, soit ni `ec895071…` ni `c12e29d6…` testés ici. La [preuve ARM éphémère](https://github.com/fahimahmedb/JARVIS/blob/44d6a0201120a65582b257bb9f1e5256e7bab956/dev/m01/document-worker-closure/packaged-service/host-readiness/transient-trial-corrected-20261217.json) atteste son `4fc85ec…` et SIGHUP, pas le dernier logout ni le redémarrage : [couverture de session non démontrée](https://github.com/fahimahmedb/JARVIS/blob/44d6a0201120a65582b257bb9f1e5256e7bab956/dev/m01/document-worker-closure/packaged-service/cold-resume/readonly-journal-coverage.json). Le silence du journal n’est pas preuve qu’aucune reconnexion n’a eu lieu.
- Le diagnostic [M05 `41a66387adce1d6b9284a34b18246b3ee0e496c7`](https://github.com/fahimahmedb/JARVIS/blob/41a66387adce1d6b9284a34b18246b3ee0e496c7/dev/m05/lease-readback/OWNER-EFFECTIVE-FILTER-DIAGNOSTIC.md) établit le constat `EFFECTIVE_SNAPSHOT_INCOMPLETE` après inscription. Le lien Safari n'a pas été émis par cet essai ; il n'est pas possible de déduire le champ exact manquant du simple code. Pas de nouvel essai du canal par M06.
- `main` inspecté à `9f200a97bd3ec0813edf5fa119296fa4509384fb` (arbre non tronqué `5c7d1e6d8606585271ff4f27d1f2225028cb8531`) contient `jarvis/core.py` blob `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601` et pas `jarvis/authorized_documents.py` (arbre `jarvis` non tronqué `15947a5843c17be53f410b9a191816498d108c93`) ; #131, #133, #140 sont des brouillons non fusionnés au relevé. **R09 reste PARK** : pas de gain de performance, pas de qualification de la reprise à froid, pas de consommation éligible sur la révision commune.

Destinataires : M01/M03 pour les deux pins de la prochaine composition ; M05 conserve ses propres règles de remise. Aucun changement de source produit, permission, état d’un hôte, ou sollicitation de second essai.
