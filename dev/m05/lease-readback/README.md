# M05 · Résultat exact du travail documentaire DEV

Ce raccord complète la réception DEV hors réseau. Il lit seulement la projection publique d'une réponse valide de `AuthorizedDocuments.read_result`, à partir du candidat M03 épinglé `d9d57a2b7a1a86dd0b8b6b1ede50b096cd18331e`. Le navigateur ne voit que cinq compteurs agrégés : ni identité de demande, ni empreinte du reçu, ni clé, nom de fichier ou terme recherché.

- Vue positive : sept documents fictifs ; recomptage littéral vérifié pour ce périmètre, pas une analyse métier.
- Après refus/révocation/STOP, reçu d'une autre demande, contenu historique ou écarts de format : une seule vue neutre, sans compteur ni restitution de l'ancien résultat. Un résultat effectivement vérifié à zéro occurrence reste une vue positive avec 0.
- L'appelant fournit séparément l'identité de la demande et le SHA du reçu attendus, et n'appelle le rendu qu'au sein d'une lecture déjà autorisée. Un booléen dans un objet reçu ne vaut jamais permission. Le dernier contrôle d'autorité avant l'émission appartient au runtime propriétaire ; ni HTML ni WebKit ne porte cette autorité.
- Aucun serveur n'est démarré par le code. Le test WebKit, quand effectué, est une vue non persistante sur macOS avec données fictives et ne valide ni route ni Safari iOS.

Exécuter hors réseau : `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -v`. Le test de réponse réellement lue se déclenche si `m03-live-worker-public-readback.synthetic.json` est à côté des tests. La recette sera raccordée au serveur candidat seulement lorsque le worker, la route privée actuelle et le lecteur autorisé auront été vérifiés ensemble. La preuve historique d'accès Safari (14 décembre) est acquise et n'est pas à refaire ; ce qui change est le résultat affiché.

Recette du DOM WebKit : `python3 -B make_lease_readback_webkit_input.py | /usr/bin/osascript -l JavaScript webkit_lease_document_check.js` sur macOS. Les vues de la même fenêtre passent de l'issue nominale exacte à l'indisponible sans conserver les précédents compteurs. Voir `webkit-lease-readback-receipt.json` pour les 6 combinaisons effectivement testées et les SHA-256. Des tests côté M01/M03 et une route en exploitation restent des preuves séparées.
