# Premier correctif de code proposé par Qwen

Le chat en recette acceptait `/calcul aire 9 8` et refusait la notation `/calcul aire -9,8` après apprentissage de la multiplication. Ce cas a échoué sur la version 77144df. Le test vérifie aussi la séparation par espaces, cinq saisies incorrectes et le refus d’un appel Python étranger.

Le pilote utilise le moteur Qwen d’Oracle et un emplacement précis dans learning.py. L’opérateur a sélectionné la cible et indiqué la stratégie de correction. La première proposition a été refusée. La seconde a été refusée par le même filtre syntaxique car elle utilisait la condition inverse et une conversion en chaîne. Après examen du type des arguments et de la garde de commande, l’intégrateur a ajouté cette variante exacte aux formes autorisées et repris la seconde proposition sans nouvelle inférence. Les autres expressions restent refusées. Il ne s’agit donc pas d’une réparation autonome sans intervention.

Les arguments fournis par le chat sont déjà des chaînes. Dans la branche de calcul, un seul argument est découpé sur la virgule. Les autres listes restent inchangées. Le contrôle ultérieur exige toujours deux entiers dans les limites prévues. Le code retourné par le modèle n’est jamais exécuté directement. Le script opérateur compare la structure syntaxique, reconstruit une expression autorisée et produit un patch hors du service. L’intégrateur a effectué la livraison. Aucun accès de publication ni aucun droit d’administration n’a été transmis à Qwen.

28 tests ont réussi sur le dépôt et sur la copie ARM. Le test métier vérifie le résultat −72. L’apprentissage par exemples et les limites de la [version précédente](learning.md) restent applicables. Pour reproduire la preuve de cette version précédente, utiliser sa révision 77144df.

## Résultat en recette

Le changement est actif sur Oracle. Le Mac a enseigné la fonction de recette via une première session. Une deuxième session a obtenu 110 avec les arguments `5,7`, puis retiré la fonction et vérifié que le calcul était refusé. La copie de restauration a retrouvé les 21 tours terminés. Le résultat incertain historique reste sans réémission.

Le [rapport M05](code-pilot.json) contient les deux propositions et les résultats des contrôles. Le bilan actif a pris 23 ms côté serveur. Sa relecture sur Mac a confirmé l’empreinte. Vérifier cette version avec `python3 -BS evidence/oracle/conversation-2026-12-23/ops/verify_workshop.py` depuis la racine du dépôt.

## Mesure de continuité

Le [lecteur du journal](ops/continuity.py) est installé sous le nom continuity10.py à la racine Oracle. La minuterie de santé existante le lance après le contrôle d’intégrité. Il rapproche les mesures d’une même invocation systemd et calcule la fenêtre continue la plus récente sur 31 jours de journaux disponibles. Un écart supérieur à 17 minutes, une dérive de plus de cinq secondes, une identité différente, un contrôle manquant ou un état dégradé rompent la fenêtre. Ces seuils d’observation sont locaux au pilote. Les anciens enregistrements incomplets ne prouvent aucune panne.

Le contrôle réel a distingué deux changements d’identité et isolé 51 relevés antérieurs insuffisants. Les [tests du lecteur](ops/test_continuity.py) simulent 24 h, 7 j et 30 j et vérifient les ruptures. Aucune durée réelle acquise lors de la livraison. Le calendrier du profil courant ne couvre pas la totalité des 30 jours. Une campagne de qualification exige également le flux de travail A/B, la supervision des erreurs, la revue métier et les critères de la recette M06.
