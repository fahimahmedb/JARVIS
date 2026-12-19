# M05 — Premier geste opérateur vérifiable, sans ouvrir l’accès

[Accord du propriétaire déjà pris en compte](IPHONE-PRIVATE-RECEIPT-TRIAL.md).
> **Mis à jour après essai sur Oracle ARM :** le stock ordinaire suffit et le backend exact a réussi en loopback. [Le reçu sur l’hôte cible et le seul geste restant](ORACLE-ARM-SINGLE-RESULT-LOOPBACK.md) remplacent l’inventaire du stock protégé ci-dessous en tant que préalable.

Aucune nouvelle autorisation identique n’est demandée, aucun décompte public
n’est commencé. À 18:12 UTC le compte du connecteur Oracle utilisait Python
3.12 ; Python 3.14, Uvicorn et l’outillage de l’environnement natif n’étaient
pas trouvés dans son PATH. Le répertoire parent du stock Hermes historique
reste visible mais ce compte ne peut pas y entrer. Ceci **ne prouve pas** que
l’environnement protégé a été supprimé. Le Mac déjà connecté à Dot ne
présentait pas d’application ou de CLI Tailscale dans les emplacements
standards vérifiés ; pas d’installation ou de nouveau tunnel.

**Premier geste opérateur, si on doit réutiliser ce stock :** dans la session
**Oracle déjà autorisée** à la lecture de ces chemins (pas sur le Mac/iPhone,
pas avec le compte ordinaire de Dot), exécuter le [contrôle épinglé](inspect_operator_stock.py)
enregistré à l’emplacement choisi par l’opérateur :

```sh
python3 -B inspect_operator_stock.py
```

Les chemins par défaut désignent uniquement le stock, l’environnement et le
cache montés pendant l’ancien essai ; ce contrôle **ne rejoue pas son lanceur**.
Il lit les quatre objets de code natif essentiels et les métadonnées Python
et ne lance pas l’interpréteur cible. Ne pas modifier les droits si la lecture
est refusée. Une seule ligne JSON à relayer, pas de mot de passe, URL ni clé.

- `candidate_for_readonly_import_check=true` : origines et métadonnées
  cohérentes. L’équipe doit encore éprouver le démarrage du candidat courant
  dans le bon environnement, en boucle locale et vérifier le reçu exact.
- `false` : la ligne dit précisément quelle condition manque. Aucune
  ouverture ; ne pas démarrer un service approximatif ou réactiver 02.
- Une fois le backend exact vérifié sur l’hôte, le seul geste d’activation
  est l’attachement **par un opérateur déjà habilité**, limité à ce backend
  en lecture seule et au destinataire privé autorisé, avec une fermeture
  au plus tard au terme initial de quinze minutes. Pas de modification
  générale des droits ou d’ouverture publique. **Aucune commande live n’est
  validée à ce stade.** M05 vérifie l’URL, l’horodatage de fin et l’absence de
  remise sans session avant de demander d’ouvrir Safari.

Ce contrôleur a été testé en DEV sur le vrai checkout et le venv du banc
Hermes, puis contre les chemins absents du cloud : correspondance et refus
corrects. Rien n’a été exécuté dans la session opérateur. Le [reçu exact et
le retour au même lien](single-result-loopback-receipt.json) sont déjà
vérifiés en HTTPS local.
