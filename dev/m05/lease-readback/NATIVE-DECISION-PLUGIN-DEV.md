# M05/R07 — Chargement avec consentement de profil, pas une route ouverte

Le précédent banc enregistrait sa route de test directement sur l’application Hermes.
Cette preuve utilise à la place **le véritable chargeur de plugins du profil de test**,
dans le checkout Hermes `750c82d8c6ea29fe0d431cd71d4baef86692eb64`. Aucun manifeste
n’est installé ni activé par ce lot.

- Absent de la liste d’autorisation du profil, le plugin n’est pas chargé ; le
  navigateur connecté n’obtient aucun résultat. Il n'est découvert et chargé dans
  l'application de test qu'une fois le consentement inscrit dans sa configuration
  temporaire. Ce consentement n’accorde à lui seul **ni accès privé ni droit de lecture**.
- Sans connexion, le middleware natif refuse l’accès. Sans décision d’ingress,
  le lecteur renvoie le neutre. Lorsque toutes les conditions de la fixture sont
  satisfaites, il renvoie exactement les octets déjà vérifiés, sans muter le Store.
- Quand le consentement disparaît **après préparation**, la réponse déjà préparée
  n’est pas publiée : seul le neutre ressort. La visite suivante est refusée par le
  middleware des plugins, sans appel au lecteur après le retrait.

`native_decision_router` propose un seul GET en réutilisant la garde M05. Il ne crée ni
identité, ni clé, ni admission, ni registre de session. Le chargeur Hermes applique ses
règles existantes. L’intégrateur doit fournir une garde d’autorité commune et une
décision d’ingress courante, sur le **vrai** gateway déjà admis ; ces deux capacités sont
fournies par le banc de test ici. Si le déploiement est en mode d’isolation `host`, la
traversée de cette frontière n’a pas été vérifiée : **ne pas changer le mode d’isolation
en guise de contournement**.

Depuis la copie isolée utilisée pour [le vrai middleware](NATIVE-BROWSER-HTTP-DEV.md) :

```sh
PYTHONDONTWRITEBYTECODE=1 /chemin/venv-hermes/bin/python -B \
  dev/m05/lease-readback/test_native_decision_plugin.py \
  --hermes /chemin/hermes-exact --scratch /chemin/dossier-dev-isolé
```

[Reçu](native-decision-plugin-receipt.json). Les appels s’arrêtent à l’interface ASGI :
pas de listener, de port, de résolution réseau, de départ du serveur, de Safari/iPhone
ni de changement de configuration extérieure. L’API protégée donne un refus natif
quand la session manque ; ce reçu ne prouve pas une page d’arrivée iPhone avec login
ou une URL prête à ouvrir.
