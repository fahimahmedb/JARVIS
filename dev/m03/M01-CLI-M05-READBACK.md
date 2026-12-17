# Chaîne DEV : entrée autonome M01 → file native M03 → remise signée M05

Test de composition des interfaces déjà livrées, sans nouvelle file, nouveau
login ni changement d'un composant. Trois processus non interactifs et
distincts : dépôt signé, entrée autonome M01 détachée, puis garde M05 de
remise locale lisant le reçu vérifié dans **la même base native**.

## Reproduire sur Linux, en scratch privé

Mettre à disposition des copies des trois sources aux commits privés suivants :

- M03/M04 : 7354bf88426ca349b01f10253039593ff5230131
- M01 : 69c563b24d2f38fb39428df4cdb7d8fe842b4a8f
- M05 : 0b41f41ca79d740bf32ba8cd4c7739b84816dafa

    python3 -IBS dev/m03/m03_m01_cli_m05_readback.py <copie-M03> <copie-M01> <copie-M05>

Le script vérifie les blobs de l'image M03 et des composants M01/M05. Le
profil est le **jeu fictif figé** attendu par l'entrée de test M01 :
7 pièces, 19 recherches, 696 062 octets, 14 occurrences. Le stock exact M04
à 2 occurrences est une autre preuve, ainsi que tout futur dossier réel.

Le [reçu expurgé](evidence/m01-cli-m05-readback.synthetic.json) lie un
projet, une tâche, une génération et un reçu. Il atteste la remise locale
attendue, le refus d'une deuxième émission du même cadre, ainsi qu'un écran
neutre en cas de mauvais destinataire, de retrait de l'autorité après
préparation ou de STOP puis RESUME. La lecture nominale n'a pas changé les
octets du Store. Un seul bail, reçu inchangé, aucun rejeu, et scratch supprimé.

L'autorité externe est une fixture serveur ; la signature du destinataire
est réellement vérifiée. Le cadre est déposé dans un **tampon mémoire
local**, pas dans un socket. Aucun système déployé, réseau, modèle, vraie
authentification applicative, iPhone, Oracle, redémarrage hôte ou corpus
réel. La preuve concerne l'image source épinglée, pas un paquet installé.
