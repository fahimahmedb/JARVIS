# M05/R07 — Du vrai login Hermes à la décision signée, requêtes ASGI locales

**Acquis nouveau.** Le banc précédent appelait des extraits de fonctions et fabriquait `request.state`. Celui-ci fait entrer les requêtes dans **l’application FastAPI du checkout Hermes exact** `750c82d8c6ea29fe0d431cd71d4baef86692eb64`, avec son vrai empilement middleware et ses vrais endpoints de connexion et de déconnexion. Il obtient les cookies via le formulaire JSON natif puis fait réellement valider, par M03, un reçu et récupérer les citations M04 écrites par deux processus de test détachés. Aucun middleware, session ou résultat n’est recopié à la main. Aucun code Hermes n’est modifié ; aucune route JARVIS n’est enregistrée par défaut.

- Sans connexion, le middleware natif redirige vers le login ; il n’appelle pas le lecteur.
- Une fois connecté, le même destinataire de test voit deux décisions différentes à chiffres égaux : 7 fichiers, 19 recherches, 3 termes, lignes et occurrences. Une citation d’un test réussi est affichée dans le cas nominal ; la contradiction ajoute le fait du test non réussi et change la décision. Les corps reçus par le client HTTP **sont les mêmes octets** que les deux HTML WebKit de `7819bd0`, sans refaire un essai d’écran.
- Un ingress non admis par le banc donne la page neutre. Lors d’un autre GET, la décision avait déjà été préparée : le vrai endpoint de déconnexion est appelé en parallèle, le fournisseur de test révoque le login, puis la réponse locale revient **neutre, mêmes octets**. La visite suivante redirige au login. Aucun identifiant interne, SHA de reçu ou compte de test dans les cadres ; `private, no-store`, `Vary` inclut Cookie et Authorization. File, événements et reçus SQLite inchangés.

## Rejouer sans réseau

Utiliser le checkout Hermes ci-dessus, propre et muni de son environnement Python existant (FastAPI 0.133.1, HTTPX 0.28.1 lors de l’essai). Assembler M03/M04 par les mêmes *blobs* que dans [la recette avis](AUTHORIZED-ADVICE-VIEW.md), puis lancer **depuis la racine du checkout JARVIS isolé**, sans processus concurrent dans cette application de test :

```sh
PYTHONDONTWRITEBYTECODE=1 /chemin/venv-hermes/bin/python -B \
  dev/m05/lease-readback/test_native_browser_http.py \
  --hermes /chemin/hermes-exact --scratch /chemin/dossier-dev-isolé
```

Le runner crée et détruit son propre home de test. L’application est appelée via `httpx.ASGITransport`, sans démarrer son cycle de vie serveur ; audit bloquant résolution de noms, bind et connect dans ce processus. Le domaine `.invalid` n’est jamais résolu. Le fournisseur Basic est natif ; une sous-classe de **fixture** met ses deux écritures de révocation sous le même verrou que la remise, et aucun secret n’est inclus dans le reçu.

## Frontière du lot

`decision_response` est une adaptation de cadre : pas de serveur, pas de registre, pas d’autorité obtenue du client, pas de publication de route, pas de nouveau login, pas de retry. Si la préparation locale n’a pas donné de cadre accepté, renvoyer un 503 vide sans relancer le lecteur. Une fois le cadre accepté localement, l’envoi ASGI est distinct : on ne peut pas reprendre une donnée déjà remise, ni déduire qu’elle a été lue sur un appareil. La simulation ne prouve ni le verrou du vrai gateway sur **tous** ses chemins de révocation ni le réseau privé, TLS, Safari iOS ou iPhone. Pas de modèle, d’Oracle, de Mac ou de projet réel actionné.

**Prochain consommateur** : M01/M03 peuvent brancher la même réponse dans le gateway privé **admis** uniquement lorsque l’ingress authentifié et son autorité serveur commune existent vraiment. Instant avant remise locale, même reçu et génération. Le jour où le bon résultat est accessible sur cette route, l’iPhone n’a plus qu’à ouvrir l’URL vérifiée pour constater la réception ; ne pas répéter l’ancien test d’accès seul.

### Raccord au vrai réveil de la file M03

Pour la nouvelle preuve, assembler le paquet M03 au pin
[`1d5a19a`](https://github.com/fahimahmedb/JARVIS/tree/1d5a19acfa530162ad04e29efa6b6d20b7ace788) et les dépendances producteur M04
[`c080e55`](https://github.com/fahimahmedb/JARVIS/tree/c080e55dd670edd427ce723198617bacd53a8a69).
Le runner `--native-wake` (même commande) contrôle les sources décisives par leur blob avant
exécution ; les six contrôles d’authentification ci-dessus restent indépendants et ne sont pas
rejoués dans ce mode.

Le processus de travail utilise la vraie boucle M03 et quitte après **un réveil, un bail et
une tentative**. Il ne dispose pas de l’autorisation signée de lecture du destinataire ;
celle-ci ne quitte pas sa mémoire côté consommateur après préparation. Le banc retire ensuite
le corpus de test avant d’ouvrir l’application au seul client ASGI autorisé. Le lecteur
retrouve le reçu M03 exact et la citation déterminante du test négatif, sans nouvelle
lecture des pièces ni nouvelle soumission. Le client reçoit les mêmes octets HTML que la
contradiction déjà testée. Voir [le reçu expurgé du raccord](native-wake-browser-receipt.json).
Ce n’est ni le service systemd installé ni un passage dans le tunnel privé.
