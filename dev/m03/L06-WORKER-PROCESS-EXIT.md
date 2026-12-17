# L06 DEV : mort du worker de part et d’autre du commit

Prolongement du [nominal signé, détaché et représentatif](L06-REPRESENTATIVE-QUEUE.md), contrôleur inchangé. Le banc utilise le **vrai daemon**, le Store SQLite existant, le sujet synthétique M04 de sept pièces / 696 062 octets / 19 recherches, et une seconde tâche déjà admise hors de ce projet. Aucun effet de production, aucun outil/modèle natif et aucune lecture réelle.

## Reproduire

    python3 -B -m unittest -v tests.test_m03_authorized_worker_process_exit

Le test prend environ 30 secondes : le premier cas attend **la vraie expiration** du bail sur l’horloge du processus. Ni délai raccourci, ni horloge injectée, ni horodatage modifié dans la base.

| Coupure | Premier état après réouverture SQLite | Après redémarrage du worker distinct |
|---|---|---|
| SIGKILL après l’insertion SQL du reçu mais **avant commit** | SQLite annule l’écriture ; rien de vérifiable pour le destinataire, et le bail originel est encore actif. | Le worker exécute la demande indépendante puis laisse expirer le bail originel. Bloqué `DOCUMENT_LEASE_EXPIRED_NO_REPLAY`, génération 2, **une tentative et aucun reçu**. |
| SIGKILL **après commit** mais avant le retour de la fonction au daemon | Le reçu est durable ; le statut publié du daemon n’avait pas encore comptabilisé de succès. | Pas de second bail. Le destinataire authentifié relit exactement le résultat préservé ; génération 1 et **une tentative**. La demande indépendante termine aussi. |

Dans les deux cas, on tue seulement le processus éphémère que le banc vient de lancer et on confirme sa sortie `-9` **avant** de lancer le nouveau processus. Le SQLite et son identité de fichier d’origine sont inchangés ; aucune copie n’est promue, aucun approbateur ne ressigne, aucun droit n’est ajouté. Le reçu déjà vérifié d’une autre demande est identique après les deux coupures. La soumission identique reste sans nouvel effet.

Les deux points de pause sont des interceptions **uniquement dans les tests** : l’une après le SQL du reçu dans la transaction, l’autre après le retour de `Store.tx` sans fenêtre de sortie applicative. Le redémarrage exécute le code normal sans interception. Le [reçu expurgé du test](evidence/l06-worker-process-exit.synthetic.json) ne contient ni clé, ni assertion de transport privé, ni sortie d’un vrai dossier. Ce n’est pas une preuve de reboot d’hôte ou de supervision Oracle.
