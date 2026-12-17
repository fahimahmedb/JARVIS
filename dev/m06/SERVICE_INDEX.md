# M06 · Parcours utilisables en DEV et limite de mise en service

**Pour voir le résultat sans assembler les composants :** deux commandes hors ligne depuis un clone privé qui contient déjà les objets épinglés. Elles ne récupèrent rien et ne touchent pas aux branches existantes.

| Besoin | Commande depuis la racine | Ce que montre réellement le résultat |
| --- | --- | --- |
| Relire un rapport perdu avec son dépôt et cache d’essai | [`python3 -I -S -B dev/m06/verify_offline.py`](OFFLINE.md) | Sept pièces conservées ailleurs, 4 / 3 / 0 / 7 constats. Si une pièce manque, aucun résultat ancien n’est présenté comme vérifié. |
| Comprendre pourquoi une autre tâche a démarré, attendu ou été refusée | [`python3 -I -S -B dev/m06/verify_history_offline.py`](HISTORY_OFFLINE.md) | Prérequis fixes et branche conditionnelle. Seuil insuffisant, inconnu, plafond et ordre erroné restent distincts. |

`--check` ajoute les contrôles détaillés des mêmes compositions, sans qualifier une production. Les deux commandes figent leur sélection de fichiers ; elles n’utilisent pas les derniers fichiers d’une branche en remplacement d’un objet absent.

Autres preuves ciblées :

- [Identité distincte par projet](SAME_REQUEST.md) : chemins, requêtes et octets identiques ne rendent pas les reçus interchangeables.
- [Comparaison manuelle M04 vs copie du service](FROZEN.md) : mêmes lignes exactes, sans confondre les statuts de revue.
- [Garde indépendante des STOP](CUSTODY_EPOCH.md) : un STOP puis RESUME après la sauvegarde, ou la révocation suivie d’un nouveau droit, ne rend pas la vieille preuve actuelle.
- [Réservation avant le premier bail](PRECLAIM_CUSTODY.md) : une copie intacte mais antérieure au bail n’emprunte pas le reçu produit en DEV dans un autre passage.

**La prochaine porte est de fonctionnement, pas de documentation.** Il faut un gardien qui puisse conserver une référence hors de la copie et établir le droit réel, la période de contrôle, le STOP effectif et l’état des effets pour une demande précisément admise. Les deux lectures du banc d’essai n’authentifient pas ce gardien. Pour un premier dossier réel, figer le but et les sources approuvées, confirmer séparément la version et la voie d’accès, puis vérifier la remise et l’état réel avec un lecteur distinct. Tant que la réconciliation n’est pas établie, écart ou effet incertain reste bloqué. La qualification Hermes–Qwen relève de M01/M02 et demeure distincte. Cette branche n’a exécuté ni Oracle, ni inférence, ni bascule iPhone, ni reprise réelle.

Aucune modification de `main` ni droits ajoutés. **M06 DEV, R09 PARK, C2 STOP, N4/N5 BLOCK.**
