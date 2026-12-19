# M05 — Le reçu convenu circule sur l’hôte Oracle ARM, en boucle locale

Le stock ordinaire préexistant du canari M02 se charge sous le compte non administrateur. Les trois dépendances Web et les fonctions natives Hermes de serveur/authentification ont été importées sans charger de profil propriétaire. **L’inventaire opérateur du vieux stock protégé n’est plus un préalable.**

Le programme [exact](https://github.com/fahimahmedb/JARVIS/blob/91151350b37b713eacd14fbbbcde68ae4c848123/dev/m05/lease-readback/test_single_result_live_loopback.py) est passé sur l’instance Oracle ARM, exit 0. Il n’accepte que le loopback. L’archive de transfert comprenait uniquement des sources Python de recette, aucune base, profil, clé ni pièce du propriétaire. Le vrai worker M03 a fait une tentative, avec un bail et les sept pièces fictives requises. La source a été retirée avant la lecture. Le reçu retenu est (7290a188…), le corps de décision exact (596b00f4…).

Le client a réellement vérifié le certificat TLS de fixture sur `127.0.0.1`, suivi la connexion Basic native et retrouvé **le même lien**, la bonne décision et les renvois. Autres routes et écritures refusées. Pas de nouvelle tâche lors de la lecture ; SQLite est restée identique. Le socket a été fermé à l’échéance **simulée** et le scratch du test a été constaté absent après sortie. Voir [reçu expurgé](oracle-arm-single-result-loopback-receipt.json).

## Seul geste restant du côté opérateur

Le service privé n’a pas été ouvert. L’hôte n’accepte pas d’entrées Tailscale (Shields Up) et le compte ordinaire n’est pas opérateur. Il ne faut ni baisser ce réglage global, ni réutiliser l’ancien lanceur consommé, ni rendre le service public. L’opérateur existant doit confirmer **un accès déjà habilité et circonscrit à cet appareil/destinataire, à ce seul backend en lecture seule et à sa fermeture au terme convenu**, ou indiquer qu’un tel attachement n’existe pas. L’équipe ne remettra un lien qu’après une validation du bon résultat et du refus hors session sur le vrai trajet privé. La voie n’est pas active : ni URL ni heure d’expiration réelle, et rien à faire sur l’iPhone à ce stade.

Le test prouve la boucle locale sur **l’hôte cible** et non un déploiement, un verdict du modèle ou le fonctionnement du canal réel. Le reçu indépendant [paquet 0.0.5 → même loopback en DEV](https://github.com/fahimahmedb/JARVIS/blob/fadd707238bf269a12eecafb22dc9d4299fa57a1/dev/m06/L06-PACKAGED-LOOPBACK-IDENTITY.md) reste distinct.
