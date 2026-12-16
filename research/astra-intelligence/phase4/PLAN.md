# Contrastes prévus avant exécution

## G01 · M03 avec M06, R08 et M01

Hypothèse. À qualité et coûts identiques, garder toutes les affectations non dominées de la primitive Astra II élimine le choix par ordre d’arrivée qui peut survivre au contrôle statistique de III et au lien de provenance R08. [Diagnostic exact](https://github.com/fahimahmedb/JARVIS/commit/ddc9d9e2) et [stress sur extrait](https://github.com/fahimahmedb/JARVIS/commit/8c10e1f9) déjà établis. Nouveau contraste sur les modules entiers avec preuves favorables DEV et le véritable `bound_choose` du [lot #7732717775](https://github.com/fahimahmedb/JARVIS/commit/ae7f6f68). Ne pas modifier le propriétaire, la préférence, la capacité ou la garde statistique. Pas d’autorisation émise.

- Référence et candidat sur les mêmes offres. Exiger une préférence en présence de plusieurs affectations fortes à vecteur égal, préserver la décision en cas de choix unique, refuser une preuve de périmètre distinct. Vérifier inversion, pertes de capacité, liens entre tâches, origine partagée, absence de solo, veto et STOP.
- Énumérer indépendamment sur 1 000 tableaux de graine 161201 et confronter les options complètes aux capacités, coûts, graphe et dominance. Aucune option absente, invalide ou dupliquée. Conserver UNKNOWN au-delà de 256 vecteurs. Comparer ordre direct/inversé. Vérifier l’extrémité de 4 096 affectations, sans exiger une accélération.
- Mesurer médiane locale et pic Python séparé sur petite décision, trois paires et extrême. Rapporter le surcoût même si le candidat perd. Un échec est conservé. Aucune généralisation sur la qualité de vrais agents.

## E03/D04/H · M06 avec M02, R08 et M01

Après [#7754027346](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7754027346), aucun changement de `learning.validate` et du test fixe à 5 %. Hypothèse opérationnelle DEV. Un ordre, une règle, des identités et des caractéristiques connus avant les résultats permettent d’interrompre uniquement pour impossibilité de succès ou veto constaté. Aucun signal positif avant la fin. Prouver l’identité de l’événement final favorable sur toute suite de Bernoulli, sans prétendre identifier les veto futurs, ni produire une estimation sur échantillon tronqué.

1. Reprendre 256 épisodes évités, quatre inspections proposées par R08 à 64/128/192/256. Comparer le plafond à 256 avec la référence forte du test fixe assorti d’un arrêt par impossibilité aux quatre bornes, puis un arrêt après chaque parent. Même seuil, même horizon, critères inchangés. Pour p = 0, 1, 2, 5, 10, 20 %, fournir probabilités exactes et nombre moyen de parents consommés sous indépendance. Confronter la récurrence à une expression combinatoire indépendante. Régression sur tous les ordres d’erreurs d’un petit horizon.
2. Comparaison méthodologique séparée et sans promotion. Évaluer si répartir linéairement un risque de 5 % sur les quatre lectures avec calcul exact des masses encore actives donne autant de puissance que le test à une lecture. Comparer aussi Bonferroni et les lectures naïves. Ne jamais faire passer une frontière positive prospective pour la réussite de la validation complète.
3. Contre-épreuves du raccord réel. Critique au dernier rang, pertes sur les cas traités, saturation tardive, parents hors ordre ou redondants, dérive du contrat, données humaines ou exposées, interruption et plan périmé. Aucun saut exécuté, pas de registre. Mesurer aussi le coût de vérification des préfixes.

## A02/H/I · M02 et M06 avec R08, M01

Hypothèse. Pour des évaluations de même coût et une moyenne finie pondérée par origine fixée à l’avance, une allocation entière par réduction marginale de variance peut améliorer la précision sur le témoin R08. Comparaison à sa référence forte stratifiée 450/50, budget 500, A=540, B=60. Les taux de 10 et 50 % sont publics. L’allocation qui les utilise est une sensibilité rétrospective, jamais un pronostic. Contrastes complémentaires avec le majorant indépendant des étiquettes et une dérive défavorable à 50 % pour A et 0 % pour B. Aucune hypothèse de coût variable ou d’impact sur la qualité du modèle.

- Vérifier l’optimalité par énumération indépendante sur 500 petits problèmes de graine 161202. Conserver la réserve et le minimum par origine. Vérifier l’ordre des entrées, la couverture et le rejet d’un échantillon incomplet. Exercer le routeur entier avec le contrat R08 et le budget du consommateur en copie.
- Utiliser des rangs de tirage sans remise fixés en DEV. Énumérer tous les tirages sur deux petites strates, confronter espérance, variance et coût de calcul à la formule générique de R08 sur les mêmes observations. Comparer à 500 si techniquement possible. Une identité arithmétique ne prouve ni hasard effectif, ni indépendance, ni origine réelle.
