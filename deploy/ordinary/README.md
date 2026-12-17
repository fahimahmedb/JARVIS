# JARVIS · service ordinaire Oracle V0.1

**Paquet préparé et testé en environnement isolé. Pas installé sur Oracle.** La mise en service est retenue : il manque un producteur ordinaire autorisé et capable d’alimenter durablement le service. Il traite les tâches locales vérifiables de JARVIS : SHA‑256 et nombre de lignes d’un fichier d’entrée admis. Il ne rend pas la boucle Hermes–Qwen opérationnelle. Il ne lance ni modèles, ni diagnostic, ni Quant, ni tunnel, ni commande arbitraire.

## Procédure conservée pour après admission du producteur

**Ne pas installer ce candidat pour l’instant.** Il ne recevrait pas encore de missions ordinaires. Voir la [recette sur de vraies copies et le verrou de mise en service](../../evidence/dot/m01-ordinary-service-20261217/REAL-DOCUMENT-BOUNDARY.md).

1. Télécharger le [paquet](dist/jarvis-ordinary_0.1.0-1_all.deb) et le déposer sur Oracle dans un dossier contrôlé par le propriétaire, non modifiable par un autre compte.
2. **Le propriétaire administrateur exécute une seule commande d’installation** dans ce dossier :

```sh
printf '%s  %s\n' 'e8e9de8cc31bd82b9f168aa2b7d7581659276d219fe4ad1f2971c3b28ca64b08' 'jarvis-ordinary_0.1.0-1_all.deb' | sha256sum --check && sudo dpkg --install ./jarvis-ordinary_0.1.0-1_all.deb
```

Le gestionnaire natif n’est pas appelé par le worker. Le paquet exige Python ≥ 3.12 et systemd ≥ 255 déjà présents ; il ne récupère aucune dépendance ni ressource réseau. Il vérifie l’origine et l’absence de surcharge des trois unités, provisionne un compte de service non administrateur et non interactif, initialise une file dédiée une seule fois, exécute un témoin local sans modèle, puis active le minuteur. Il imprime le dernier résultat ordinaire. Ne pas reconfigurer les droits en cas d’erreur ; le message exact indique le prérequis.

**Ensuite, SSH peut être fermé.** Le timer repart au démarrage puis environ toutes les 30 secondes (après inactivité). Aucun terminal humain ni Desktop Commander ne sert de moteur.

## Périmètre exact

- Code installé dans `/usr/lib/jarvis-ordinary`, non modifiable par le compte de service. État privé dans `/var/lib/jarvis-ordinary`, sous le compte `jarvis-ordinary` (non-root, aucun sudo ni groupe porté), données et exécution disjointes de Quant. Les seules écritures applicatives concernent son état privé : file SQLite et verrou. Entrées locales, noms simples exclusivement, réseau interdit par l’unité.
- Un producteur déjà autorisé **au sein de cette même identité locale** dépose son fichier dans `inputs/` (privé, régulier et borné), puis appelle `ordinary.py submit OPERATION NOM SHA256_ATTENDU RESULTAT_ATTENDU`. Aucun droit n’est attribué à un connecteur ou à un rôle distant. Le premier témoin est fourni par l’installation. Une fois ce témoin consommé, le worker reste en veille si aucun producteur local ne dépose de tâche. Aucune source du runtime général JARVIS n’a été raccordée par ce paquet.
- L’identifiant d’une tâche est stable (projet/opération/entrée/empreinte), le bail expire et porte une génération, le reçu est enregistré dans la même transaction que le résultat. Une lecture idempotente peut reprendre après expiration ; une action à effet externe ou inconnu n’est pas admise. `ordinary.py receipt ID` renvoie un reçu JSON au consommateur local autorisé. Le journal système indique résultat, tâche, génération, UTC et code, sans contenu des entrées.
- `ordinary.py stop` enregistre un STOP durable et révoque les baux en cours ; seule une action explicite `resume` au même périmètre le lève. Après redémarrage, la file est relue ; si elle ou le marqueur manque, aucune recréation automatique. Le worker n’effectue aucune vérification métier pendant STOP. Budget de service : 25 % d’un cœur, 128 Mio, 20 s par cycle, un bail à la fois, fichiers ≤ 1 Mio, base ≤ 8 Mio et 2 048 tâches conservées au plus. Le worker bloque si l’enveloppe locale ne suffit pas, plutôt que d’acheter ou d’effacer.
- `deploy/systemd/jarvis-oracle.service` est le canari historique lié à Quant ; il n’appartient pas à ce paquet. Ne pas l’activer pour cette mise en service. C1 n’a pas été exécuté ; C2 reste gelé.

Si un retour arrière est nécessaire, **le propriétaire peut retirer ce seul paquet** (`sudo dpkg --remove jarvis-ordinary`). Le retrait désactive le timer, arrête cette unité et conserve la file, les reçus et STOP. Il ne modifie aucun autre service. Le paquet n’effectue pas de migration ou de mise à jour automatique.

[Recette du paquet](../../evidence/dot/m01-ordinary-service-20261217/RECEIPT.md) · [Prérequis Oracle](../../evidence/dot/m01-ordinary-service-20261217/PREDEPLOY-READINESS.md) · [Parcours documentaire vérifié et verrou d’entrée](../../evidence/dot/m01-ordinary-service-20261217/REAL-DOCUMENT-BOUNDARY.md)
