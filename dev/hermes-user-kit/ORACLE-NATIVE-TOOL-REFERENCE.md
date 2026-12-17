# Référence M02 du canari natif Hermes–Qwen sur Oracle ARM

`verified_oracle_native_tool_reference(raw)` reconnaît les octets exacts
du [reçu Oracle](oracle-arm-pure-tool-canary-20261217.json) enregistré par
M01/M02 au commit `6bb56c221ce0989dc4b1e47ed421b1837f770f8f`. Un ancien reçu texte, celui du moteur
simulé, un rapport auto-déclaré et même une modification d'un seul octet ne
peuvent pas déclarer ce canari réel. La vérification sépare le reçu interne,
pris avant l'arrêt, du reçu superviseur et du contrôle indépendant de
fermeture. Elle n'expose aucun identifiant de processus ou chemin privé.

Cette attestation montre que le vrai Qwen a choisi **un outil déterministe en
mémoire**, que le vrai Hermes l'a exécuté et que Qwen a repris son résultat
exact lors du second échange. Elle n'ouvre aucun droit d'action et ne sert
ni de reçu de remise d'une mission, ni de preuve de production, de restauration,
de document réel ou de livraison iPhone. Aucun test Oracle n'est nécessaire
pour lire cette preuve, déjà publiée. Tests locaux : 12/12, dont refus de
toute confusion avec les anciens modes.
