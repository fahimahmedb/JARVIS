# L06 · contrôle indépendant de la portée d’origine après réouverture

**Validé en DEV (1/1).** Contrat [M03 `5199bbd0f3443445db66fca6263e0d4be5bc4add`](https://github.com/fahimahmedb/JARVIS/blob/5199bbd0f3443445db66fca6263e0d4be5bc4add/dev/m03/ORIGINAL-APPROVAL-SCOPE.md) et [reçu du producteur](https://github.com/fahimahmedb/JARVIS/blob/5199bbd0f3443445db66fca6263e0d4be5bc4add/dev/m03/evidence/original-approval-scope.synthetic.json). M06 a exécuté exactement le test ciblé du correctif avec base SQLite et clés jetables. Une nouvelle signature destinataire pour une **autre audience** ne remet pas l’ancien reçu ; une nouvelle autorisation dans cette audience ne rebaptise pas non plus la tâche existante. Dans l’audience originale, le droit de produire peut avoir expiré : une autorisation de lecture courante retrouve toujours **le même reçu historique**, source retirée. Le double dépôt ne fait rien, une seule prise et une tentative, SQLite inchangée. Aucun droit de relancer le travail.

Commande depuis un checkout du pin, sans HOME ni autre profil (Python -B, pas d’écriture de source) :

```sh
env -i HOME=/nonexistent TMPDIR=/tmp PATH=/usr/local/bin:/usr/bin:/bin LC_ALL=C.UTF-8 python3 -B -m unittest discover -s tests -p test_m03_authorized_documents.py -k test_reopened_result_keeps_its_original_service_audience -v
```

Sortie abrégée : `Ran 1 test in 0.301s`, `OK`, code 0. Huit blobs vérifiés contre Git dans la copie source (pas de réexécution de la suite de l’auteur) :

- `jarvis/authorized_documents.py` · `f6a82695406eddda322ee36d6b1966238f62798b`
- `tests/test_m03_authorized_documents.py` · `5a27999d15f3f9ec06579b3ce43348a8b8dd1e50`
- `jarvis/core.py` · `7f5aa278268eb3a60720dbdedd2e8add80f33d27`
- `jarvis/daemon.py` · `e96c5e6f9fbbaab1dc9305a830b77d3122fa0169`
- `jarvis/supervisor.py` · `62ed5b7bf05927feedf5d79ec00eaa3c5466670f`
- `jarvis/authorized_document_reader.py` · `36eb90d12151d2447b323b2a96fc8b3ae5a0f67d`
- `dev/m01/document_ed25519.py` · `14b59390cbb9337436b46db5562d6b6deb974505`
- `dev/m04/git_document_fixture.py` · `58ad1792aeaa8ad4ee4e6cf48fe416d250857e3c`

**Ce que ça ne prouve pas.** La portée est celle du contrôleur DEV et d’un reçu natif vérifié ; pas de nouvelle adoption de droit, route HTTP ou iPhone, pas de rétablissement après reboot/dernier logout, pas d’hôte ou production touché. Réfutateurs : un reçu historique ressort pour une audience étrangère, ou une deuxième prise/écriture est observable lors d’une lecture. Conserver la portée du contrôleur natif jusqu’à la frontière de rendu existante ; ne pas intégrer une relecture qui accepterait un changement silencieux d’audience. Destinataires M03/M05 ; aucun déploiement.
