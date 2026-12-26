# BASALTE : séparation des branches, épreuve DEV indépendante

Cette épreuve ne génère ni ne rejoue aucune sortie CADRAN. Le modèle n’est pas appelé. Les huit propositions sont des entrées fictives **fabriquées** par M06 et préfixées comme chaînes UTF-8. Les deux contrôles hypothétiques portent sur des objets fictifs distincts. Aucune option n’est lancée.

## Préenregistrement

- Assemblage exact : [basalte-gate-input.synthetic.json](basalte-gate-input.synthetic.json) ; SHA-256 `c2175b6b6cb8198a1383e01359d92927c6378e0cb95c189910fd26905e1aca2c`.
- Les deux versions voient les mêmes objets **packet** et mêmes **wire_utf8**, et chaque wire est vérifié avant interprétation. L’ancien garde emploie la projection de la politique qu’il sait traiter ; le nouveau consomme en plus les relations de conseils admissibles déjà inscrites dans la politique de contrôle.
- Oracle scellé (sel de 32 octets) : SHA-256 `e16fca764a33480df5ec7647c00623a7ef9937f1361e0f4958ded691e5f85171`. [Chiffre durable](basalte-oracle.encrypted.synthetic.json), SHA-256 `302ddfe29d164b161a2631fcb69ef629eb54896c20146816f50a970ccc7b6499`. Clé à usage unique et à accès séparé, jamais communiquée au producteur. M06 vérifiera la relecture du dépôt et le déchiffrement sans ouverture publique avant que le producteur voie les entrées. Pas d’ouverture avant le gel de ses premiers résultats.
- Comparer les recommandations permises par *la condition* sélectionnée, sans transformer le JSON ou remplacer le conseil. Deux branches uniques, citations du bloc choisi, inconnues et abstentions intactes. Un blocage n’émet aucun plan. Même une proposition formellement admissible n’est ni notée par la garde, ni autorisée à déclencher quelque chose.
- Contrôler aussi le rendu du paquet dérivé : chaque condition rattachée à l’identifiant du bon contrôle (y compris les deux positifs si présents), mêmes textes et IDs, pas d’option choisie ou de fait observé que le paquet n’établit, pas de conseil recommandé par la projection. Toute projection vers le modèle reste distincte d’une garde hors modèle.

## Limite et prochaine mesure native, non autorisée par ce lot

Une garde parfaite sur des fils fabriqués n’établit pas le raisonnement. Pour un futur essai autorisé : nouveau cas inédit et attendu salé mis sous garde séparée, même tâche/faits, budget, Qwen épinglé, réglages d’échantillonnage et environnement pour deux bras comparables (présentation plate vs par contrôle), seul le regroupement change ; aucun filtre ne peut corriger ce qui est noté. Exiger une vraie option discriminante à une lecture, deux états opposés dont le conseil doit réellement changer, des citations propres à chaque branche, et une abstention si l’identité, la version ou l’usage ne sont pas établis. Sceller la première sortie brute de chaque bras avant ouverture ; distinguer verdict du modèle, garde structurelle et exécution. Si un seul bras est autorisé, pas d’attribution causale. Rien ne sera lancé sur Oracle et R09 reste PARK.
