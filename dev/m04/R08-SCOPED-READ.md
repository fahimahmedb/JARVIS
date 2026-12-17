# M04/R08 — Le journal le plus récent ne répond pas toujours à la question

**Décision DEV :** si la demande porte sur une livraison et une période déterminées, choisir d’abord une observation de cette portée. Ne pas augmenter le budget ni poursuivre faute d’un élément admissible. Cela n’autorise ni promotion ni déploiement.

**Cas et critères gelés avant exécution** : [regression auteur](decision_read_scope_lock.py), SHA-256 `2f0a015f14557d904ad6206e3e02a91589bca707e5d1978e462bfcdc268fd55e`. Deux stratégies disposent du même index épinglé, des mêmes sources, de la même garde et d'une seule lecture au maximum. L’index fournit la version, l’environnement et la date, jamais le contenu PASS/FAIL. Les valeurs sont contrôlées seulement après la lecture du document exact. Aucun statut actuel n’est déduit.

| Cas | Lire le plus récent | Lire pour la version et la période demandées |
|---|---|---|
| Autre livraison plus récente, cible en échec | Manque de preuve pour la cible, 1 lecture | L’échec de la cible justifie de suspendre la reprise, 1 lecture |
| Autre livraison plus récente, cible positive | Manque de preuve pour la cible, 1 lecture | Critère daté attesté pour la cible, pas de feu vert global, 1 lecture |
| Seul document de la cible hors fenêtre | Manque de preuve, 1 lecture | Même réponse sans lire |
| Deux pièces éligibles, budget de 1 insuffisant | Abstention, 0 lecture | Même abstention : aucune lecture ne rendrait la conclusion fiable |
| Le journal le plus récent traite déjà la cible | Critère daté attesté, 1 lecture | Contrôle d’équivalence, 1 lecture |

**Mesure** : quatre lectures contre trois au total ; meilleure décision pour deux cas construits où le journal le plus neuf hors périmètre détourne le seul droit de lecture. Six tests, dont pin ou portée incohérente, arrêt pendant lecture et garde indisponible. [Reçu](evidence/r08-scoped-read.synthetic.json), [sources et empreintes](evidence/r08-scoped-read-pins.json). Le cas V1 Atlas/NOVA des autres rôles reste distinct ; aucune preuve de gain Astra, de coût modèle, de classement global, d’état de service ou de performance en production. Pas de modèle, d’Oracle, de corpus réel ni d’exécution d’une recommandation. Les tests sont des régressions de l’auteur, pas un holdout. M02 peut réutiliser ce cas s’il change sa décision ; M06 choisit et scelle ses propres exemples pour toute éventuelle validation indépendante.

`python3 -B -m unittest -q dev.m04.test_decision_read_scope && python3 -B -m dev.m04.decision_read_scope`
