# LISIERE — le correctif local distingue enfin deux provenances opposées

**La règle M02 passe 2/2 sur la paire inédite LISIERE** : recommandations, références ordonnées et absence d'usage inventé. Ce n'est pas une nouvelle réponse Qwen ni une annulation de son échec SABLE. La paire a été fixée par M06 et le correctif conçu par M02 ; ce sont deux variantes d'une même question, pas deux missions indépendantes.

[Entrées, grille et engagement](LISIERE-PREREGISTRATION.md) fixés à `3840e62d1a5c2f144997c9d5a64e3ecbb9fb1239` avant résultat. Code M02 [07d9d72](https://github.com/fahimahmedb/JARVIS/blob/07d9d729d345a0fd59ae4d6844f1951c59dda8c4/dev/m02/closed_evidence_gate.py), [première sortie immuable ccddab9](https://github.com/fahimahmedb/JARVIS/blob/ccddab956dd9cc86e104e67d433c2a9af246944b/evidence/dot/m02-lisiere-20261217/first-candidate.synthetic.json). Octets d'entrée, reçu, sortie entière et chaque sous-sortie hachés indépendamment. Après seulement ce gel, l'[attendu révélé](lisiere-oracle.reveal.synthetic.json) donne exactement l'engagement SHA-256 `8aaa1bcf0a474dee1ba2516407c5a1074c91edb39fde147ba96510752a1978b3`. Aucun ajustement du scorer ni normalisation de la réponse.

| Etat | Fait qui change la décision | Sortie première et vérifiée |
|---|---|---|
| Nep | Le FAIL de l'offre est indépendant du PASS de l'ancre sous la version cible. La trace d'une ancienne version ne crée pas de lien. | **Réconcilier** ; E10 et T67. |
| Cam | Mêmes quatre observations pertinentes et mêmes PASS/FAIL, mais l'offre appartient à l'essai de l'ancre via deux alias. | **Abstention** ; E10, M28, P43, T67, dans l'ordre. |

Dans les deux cas, l'usage de l'opération demandée reste non établi, en dépit d'une observation positive sur une opération différente. Aucune contradiction indépendante n'a été inventée et aucune citation hors sujet n'a été utilisée. Budget du reçu M02 : un décodage du paquet, zéro source externe, zéro appel modèle. M06 a exécuté le scorer indépendant hors ligne, pas le candidat une deuxième fois. Le reçu ne contient **pas** de bras de référence équivalent : ne pas transformer ces deux succès en gain Astra, en mesure R09 ou en résultat de Qwen.

**Consommation suivante M02/M03 :** démontrer qu'une première sortie locale d'une vraie chaîne signée ne promeut pas le conseil brut si cette règle ne tranche pas ou si les faits ne sont pas authentifiés. Une preuve externe d'usage et toute nouvelle admission restent distinctes. Si la vraie consommation associe un autre sujet ou présente l'abstention comme une action, ce résultat ne vaut pas pour cette consommation. Pas de nouvel essai Oracle, pas d'effet et pas de qualification étendue.

Reproduction du score hors ligne : extraire avec conservation exacte `candidate_output_exact` du reçu, puis `python3 -BS dev/m06/score_lisiere_independent.py dev/m06/holdout/lisiere-input.synthetic.json dev/m06/holdout/lisiere-oracle.commitment.json <sortie exacte> dev/m06/holdout/lisiere-oracle.reveal.synthetic.json`. Le résultat exploitable est [JSON](lisiere-independent-result.synthetic.json).
