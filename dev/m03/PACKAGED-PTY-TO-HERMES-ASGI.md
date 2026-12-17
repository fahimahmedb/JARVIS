# M03 DEV : la réponse revient après fermeture du terminal, sans relancer le dossier

**Mandat** : priorité M03 du commit `eec852a9579c343bd26b391ebfaa1d9864e9fd73` (18 h 05 Paris). Les tests du traitement détaché et du login natif prouvaient chacun leur propre portion. Ce raccord exerce **une seule mission et un seul reçu** de bout en bout, sans recoder la file, le wake ou l’authentification.

1. L’ordonnanceur M01 est installé **dans le banc local** et préarmé avant soumission, sans installation de service. Le producteur signe avec un terminal contrôlant. Fermer ce vrai PTY envoie SIGHUP au producteur ; personne ne commande le réveil ensuite.
2. L’image DEV 0.0.4 extraite fonctionne sous une autre session, avec le code M03 exact `1fe5bfb2565cbfcf324809ba4a162f9e3ed77a5b`. Une demande fictive, sept documents et 19 recherches ; une seule tentative et un seul bail, sans autorisation destinataire dans le processus de travail. Le travail puis les sources ont disparu avant la lecture.
3. Le destinataire de test passe ensuite par le **vrai login et middleware Hermes** (application appelée en mémoire côté ASGI). Sans login : 302, sans appel au lecteur. Après login : 200 et la citation **E04:1 TEST/FAIL** explique l’abstention. Même empreinte du reçu signé, même SQLite et mêmes octets HTML que la référence M05. La consultation n’entraîne ni écriture de la file ni nouvelle tentative.

## Reproduction bornée

Dans un répertoire privé `stage`, créer `harness`, `package-source`, `browser-source` et un `runtime` vide. N’utiliser que des sources et fichiers de recette, aucun état, corpus, profil, clé ou sauvegarde réelle.

- Dans `harness`, copier `service-pins-latest.json`, `test_real_tty_loss.py`, `test_packaged_service.py` et `service_fixture.py` de [M01](https://github.com/fahimahmedb/JARVIS/tree/92aa4066097564974b1e420a3b23df1db88ebba7/dev/m01/document-worker-closure/packaged-service). Dans `package-source`, asseoir les 37 fichiers de `files` au blob exact du manifeste, y compris les aides de test qui ne sont pas dans l’image. Ce manifeste fixe le worker M03 et la version embarquée du premier consommateur.
- Pour `browser-source`, reprendre les sources de l’assemblage ASGI M05 [`736e66d`](https://github.com/fahimahmedb/JARVIS/tree/736e66d2300281a179407638920c09e64953544b/dev/m05/lease-readback) et les dépendances M03/M04 du manifeste M01, notamment la relecture M03 `0bfb3200…`. Le pilote refuse tout blob décisif différent, y compris l’ancien socle du worker. Cette recette n’active pas l’option M02.
- Utiliser le checkout Hermes propre et exact `750c82d8c6ea29fe0d431cd71d4baef86692eb64`, avec son environnement existant (FastAPI `0.133.1`, HTTPX `0.28.1`). Pas de téléchargement, installation ni service.

```sh
venv-hermes/bin/python -IBS dev/m03/join_packaged_pty_to_hermes.py /chemin/stage /chemin/hermes-exact
```

[Reçu expurgé](evidence/packaged-pty-to-hermes-asgi.synthetic.json), exit 0. L’adaptation change exclusivement le point de consommation dans le banc : au lieu de sa remise directe, le même SQLite et le même reçu passent par l’application native M05. Le cadre et ses citations sont vérifiés dans la requête ; les fichiers temporaires du banc sont nettoyés. Aucun vrai ingress, TLS, réseau, Safari, iPhone, gestionnaire système, inférence ou Oracle. La première frontière non prouvée côté continuité reste **le gestionnaire déjà disponible de l’hôte admissible**, pas un troisième réveil synthétique. Le premier accès privé réel demeure un lot d’autorisation séparé M01/M05.
