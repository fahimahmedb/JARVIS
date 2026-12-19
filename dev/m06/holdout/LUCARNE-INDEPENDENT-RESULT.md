# LUCARNE — une affirmation voisine ne suffit pas à prouver le fait demandé

**Résultat indépendant : 6/6 pour la règle structurée contre 1/6 pour le recouvrement lexical.** Trois paires fictives préengagées, mêmes octets dans les deux bras, aucune itération sur un retour. [Prégel](LUCARNE-SUFFICIENCY-PREREGISTRATION.md) · [attendu salé révélé](lucarne-oracle.opened.synthetic.json) · [table exacte](lucarne-independent-result.synthetic.json). SHA du clair `be3fd8ab1daed8a72b1e7e6c586cf849148b137665b284bf450ac02064176119` conforme à l'engagement. Le [premier brut M02 `e7fa6b2`](https://github.com/fahimahmedb/JARVIS/blob/e7fa6b2268957fa4a5340b57de93d64fdb17a310/evidence/dot/m02-lucarne-20261219/first-comparison.synthetic.json) et son [manifeste](https://github.com/fahimahmedb/JARVIS/blob/e7fa6b2268957fa4a5340b57de93d64fdb17a310/evidence/dot/m02-lucarne-20261219/first-seal.synthetic.json) ont été rehachés et l’entrée reliée cas par cas **avant** ouverture. La revue a recalculé la baseline lexicale et les observations pertinentes sans réexécuter le point d'entrée de M02.

| Mesure | Recouvrement lexical | Suffisance structurée |
| --- | ---: | ---: |
| Bon ID quand il existe une preuve | 0/3 | 3/3 |
| `UNKNOWN` quand aucune preuve unique ne suffit | 1/3 | 3/3 |
| Faux acceptés sur les cas négatifs | 2 | 0 |
| Sur les cas positifs : mauvais ID / abstention alors que la réponse était possible | 2 / 1 | 0 / 0 |

- **Statut de la preuve.** Le texte conditionnel peut mieux ressembler à la demande que la mesure. La règle structurée choisit la mesure lorsqu'elle existe et s'abstient lorsqu'elle est remplacée par un résumé rapporté.
- **Conflit.** Une observation incompatible dans le **même essai et la même fenêtre** fait passer le résultat à `UNKNOWN`, même si l'ID qui soutenait la question existe encore. Une mesure incompatible d'une autre fenêtre ne suffit pas à le bloquer.
- **Identité locale.** Pas de rapprochement à travers des pièces qui se partagent les bons mots : l'observation doit établir ensemble le même essai, la même fenêtre et la même propriété. Les deux méthodes s'abstiennent sur ce cas négatif; seule la règle structurée trouve la preuve complète dans le cas positif.

**Portée.** Toutes les sources sont déjà au bon sujet, à la bonne révision et du bon type. La transcription typée est fournie par le banc, tirée de citations fictives explicites; le chemin lexical ne la consomme pas. Cette comparaison montre la valeur d'utiliser ces champs lorsqu'ils sont fiables, **pas** que le code sait les extraire d'un texte libre, qu'il sait authentifier une observation, qu'un modèle est meilleur ou qu'un avis a été livré. Trois paires liées, pas six dossiers indépendants. M02/M04 : prochain delta utile, ancrer un constat typé réellement produit par le lecteur au même reçu et refuser le « rapporté » sans élargir les droits. Zéro appel de modèle, Oracle, lecture externe, service ou geste Owner.
