# L06 représentatif : dépôt signé, file native et remise hors session

Ce candidat prolonge le [premier essai signé et détaché](https://github.com/fahimahmedb/JARVIS/blob/9e2f85ecac982e4dcc702b8a1df032a89f3ff78f/dev/m03/evidence/authorized-queue-detached.synthetic.json) (sept fichiers et 14 recherches). Il conserve le même Store SQLite, le superviseur, le worker, les clés séparées, le bail unique et la remise vérifiée. Le lecteur M04 et son inspecteur Git sont repris octet pour octet de [e5f0f2bb](https://github.com/fahimahmedb/JARVIS/blob/e5f0f2bb9603a8084b2667a52bc5abf2e9759dde/dev/m04/L06-REPRESENTATIVE-READER.md).

## Ce qui a changé

- Le candidat calque la forme du plan L06 sans ouvrir les pièces réelles. Au commit du plan, le Git Tree associe chaque chemin à son blob et indique les tailles `9306, 9702, 661023, 13688, 1219, 559, 565` : **696 062 octets**, dont un fichier de **661 023 octets** ; le plan fixe les cardinalités `2, 2, 2, 2, 4, 3, 4`, soit **19 recherches**. Le nominal utilise le générateur M04 exact : il conserve les chemins et les 19 questions de la politique épinglée, mais crée de nouveaux octets, de nouveaux blobs et un nouveau commit entièrement fictifs, tous distincts des sources réelles. Le calcul de référence M04 compte directement la fixture ; il ne lit pas le reçu de M03.
- Avant inscription, un contrôle configuré côté service vérifie la taille à partir de la relation commit/chemin/blob sur le miroir Git en lecture seule. La politique stricte de 524 288 octets refuse explicitement le gros fichier, sans créer de tâche ni de bail. Si la limite change entre l'admission et le redémarrage, la tâche devenue incompatible est bloquée avant revendication. Le candidat 661 023 n'élargit que la configuration du test représentatif : le défaut reste 524 288 et le plafond cumulé reste 2 Mio. M04 contrôle à nouveau le type, la taille et les empreintes des octets sous bail ; une métadonnée n'est pas une preuve d'exécution.
- Après la sortie du processus demandeur et le retrait des clés privées et du fichier éphémère de dépôt, le vrai daemon détaché rouvre la base. Il lit un miroir nu épinglé, puis M04 revérifie indépendamment le même couple sujet/bail. La clé publique du destinataire sert à autoriser la relecture; ni le mandat persistant ni la remise ne contiennent la clé privée. La resoumission identique reste sans nouvel effet.

## Reproduire sur Linux, sans réseau ni corpus réel

    python3 -B -m unittest -v tests.test_m03_authorized_documents

Nominal ciblé : `test_l06_representative_signed_detached_19_queries`. Résultat attendu sur les octets fictifs : **7 pièces, 19 recherches, 2 termes trouvés, 2 lignes et 2 occurrences**, une seule tentative, génération 1 et un reçu remis après authentification. Le générateur nominal M04 et la politique fixent le matériel et le comptage de référence. Les contre-tests disposent séparément d’une copie générée de forme équivalente, pour éviter de dépendre d'un contenu témoin. Le reçu expurgé est `dev/m03/evidence/l06-representative-queue.synthetic.json`.

## Ce que dit le bail

Sur horloge contrôlée, le bail réellement créé dure 30 s. À 29,999 s la remise reste possible ; à 30 s et à 147 s le résultat non publié est bloqué (approbation signée encore valable dans ces deux cas). STOP puis RESUME pendant la tentative produit le même effet de non-rejeu, sans supprimer une preuve antérieure. La file continue alors une tâche indépendante déjà admise. Une inférence ayant pris environ 147 s sur Oracle ailleurs ne tient pas dans ce bail. Aucun délai n'a été changé et aucun appel au modèle n'a été intégré.

**Frontière de preuve** : le processus demandeur est terminé et le daemon Linux de recette travaille indépendamment ; ni continuité après redémarrage de l'hôte Oracle, ni disponibilité d'un canal privé réel, ni accès au corpus réel, ni efficacité métier / génération du modèle ne sont établis. La prochaine consommation est la relecture du même reçu par M05 et la revue indépendante par M06 ; l'essai réel reste à admettre sur un hôte identifié.
