# M01 · la première mission ordinaire est définie, son alimentation n’est pas admise

**Ne pas installer le paquet V0.1 pour l’instant.** Le minuteur ne reçoit aujourd’hui aucune mission native. Une installation montrerait un témoin initial, puis des réveils sans travail ; ce ne serait pas la solution demandée.

## Résultat réellement consommable sur copie

Le [témoin](verify-useful-document-copy.py) a extrait le [vrai paquet V0.1](https://github.com/fahimahmedb/JARVIS/blob/0565970f7ff9b5c66a89dc097292df7e39b33111/deploy/ordinary/dist/jarvis-ordinary_0.1.0-1_all.deb) dans un dossier jetable, sans lancer ses scripts d’installation ni unité système. Sur les **vrais** [ROADMAP.md](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/ROADMAP.md) et [MANDAT.md](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/MANDAT.md) épinglés au même commit, les processus de dépôt se terminent, deux réveils du worker produisent deux reçus SQLite distincts et le lecteur documentaire M04 intégré vérifie et recherche dans les copies. Le résultat conserve commit, chemin, blob, empreinte, tâche et génération. Le dépôt se fait depuis notre copie de recette, pas depuis Oracle.

| Recherche littérale | ROADMAP.md | MANDAT.md |
| --- | ---: | ---: |
| `M03` | 4 lignes | 0 ligne |
| `INT01` | 3 lignes | 2 lignes |

Ce sont des résultats sur le commit figé, pas l’état d’un HEAD futur. Le reçu d’un autre chemin et le contenu du blob modifié sont effectivement refusés. Aucun modèle, réseau d’exécution, accès administrateur ou écriture Oracle ; les commandes enfant sont limitées à l’extraction locale du paquet et au worker. [Résultat expurgé](real-document-results.json). Pour reproduction : copie de `f4c015a33d55eaba33e0dae5d721d2738740f29a`, paquet exact, et les deux blobs reçus du même commit via un contrôleur de copie déjà admis ; la capture reprend les métadonnées `github-real-meta.json` et les deux enveloppes `github-real-blob-<sha>.json` du [lecteur M04](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/jarvis/owner_document.py). Ne rien rafraîchir ou lancer sur Oracle pour rejouer ce test.

## Pourquoi ce n’est pas encore le service de missions

- [M03 · admission D04](https://github.com/fahimahmedb/JARVIS/blob/058f2b344857be9ded57d5059ff4d437d421a847/evidence/dot/m03-preclaim-profile-20261217/RECEIPT.md) : le plan et le barrage avant le bail fonctionnent sur capsule. La branche indique que l’autorité et la version de mission authentifiées, ainsi que l’entrée dans le cycle produit admis, restent à établir.
- [M04 · lecture propriétaire](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/docs/oracle/m04/PILOTE_OWNER.md) : la lecture hors ligne de captures/checkout choisis est utilisable. Sa voie manuelle ou ses anciennes autorisations de lecture GitHub ne sont pas un producteur autorisé à tourner en continu sous le compte de service.
- [M05 · réception](https://github.com/fahimahmedb/JARVIS/blob/9685e7946727abdf57d4bdf087a078af5ee32f42/evidence/dot/m05-render-continuation-20261217/STATUS-ONLY-RECEIPT.md) : le statut et les états d’incertitude ont été traités en DEV. Cela ne démontre ni une arrivée de tâche native ni une réception réelle. Le raccord de ce témoin produit un relevé documentaire local, pas une réception M05 active.
- [Oracle](PREDEPLOY-READINESS.md) dispose des prérequis système. Cela ne répond pas à la question de l’autorité du producteur ni de l’entrée de travail.

**Premier verrou : entrée persistante et contrôlée.** Il faut identifier un producteur local JARVIS déjà autorisé, qui, sans droit supplémentaire, remet au compte de service une demande documentaire et sa capture. Le contrat minimal à figer une fois : identité et canal du producteur ; dépôt/dossiers de copies explicitement admis ; objectif/version, opération et recherches, commit, chemin, blob et empreinte attendus ; consommateur identifié et résultat de réception. Une capture déposée par le test, un fichier reçu du modèle ou une chaîne déclarant elle-même son autorité ne remplacent pas ce canal.

Une fois cette entrée réelle décidée, le worker, l’admission bornée et le raccord du premier type de mission pourront être empaquetés en **une** installation initiale. La recette devra alors prendre une vraie demande du producteur choisi, rendre un résultat au destinataire, poursuivre après fermeture du terminal, résister au redémarrage sans doublon et respecter STOP. Aucun geste du propriétaire n’est demandé avant d’avoir ce verdict. Ni C1 ni C2 ne changent.
