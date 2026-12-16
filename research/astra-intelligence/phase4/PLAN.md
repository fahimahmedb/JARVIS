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

## C02/C03/C07/C08, B02 et A · M03 avec M02, M04, M01

Hypothèse. Un signal futur peut lever une interdiction de calendrier dans une seule branche. La réutilisation de [S08](https://github.com/fahimahmedb/JARVIS/blob/c40178fcf47db9aa1344ee78046975927d12654a/evidence/oracle/reuse/m03-native-restore-20261213/strategic-run-boundary/s08-keyed-recourse-dev/m03_keyed_recourse.py) par observation et d’un certificat commun d’ordre peut conserver une option utile qu’interdit le filtrage global de [la limite S08/S10 documentée](https://github.com/fahimahmedb/JARVIS/commit/8a209c78). Une échéance dure ne vaut jamais une pénalité. Le résultat ne connaît que le signal, jamais le monde caché. Le maintien de l’engagement initial est toujours admis dans ce domaine.

- Témoin A=(5,0), B=(9,10), transition A vers B uniquement si signal favorable. Valeur attendue sous engagement A de 5, contre 0 pour l’interdiction globale et 9 pour l’autorisation erronée. Ajouter deux mondes sans observation discriminante, admissibles séparément mais sans ordre commun, et un coût de délai corrélé où l’enveloppe pessimiste écarte à tort l’option.
- Énumérer tous les ordres sur 800 graphes de 1 à 6 travaux obligatoires et 1 à 4 scénarios, graine 161203. Comparer à S10 séparé et à une enveloppe conservatrice. Énumérer sur 300 tables les choix par branche compatibles, y compris les signaux incertains. Ne pas introduire d’ordonnanceur. Mesurer les coûts en local.
- Contre-épreuves sur engagement périmé, STOP, scénarios manquants, coûts, durée, réserve, acquis et prérequis. Une seule unité d’utilité explicite. Pas d’intervention si un acte ou un calendrier est inconnu.

## B02/C02/H/F01 · M03 et M02 avec R09 et M01

Hypothèse. L’indexation par plans de bits [Rinfret, O’Neil et O’Neil, SIGMOD 2001](https://doi.org/10.1145/375663.375669) pourrait accélérer le contrat complet du portefeuille sériel à quatorze cartes. Une position représente un sous-ensemble. Les opérations portent sur des entiers exacts et doivent conserver l’ordre témoin de II, les obligations, les dépendances, les acquis, les échéances absolues, les termes conjoints signés, les exclusions, les pertes marginales et le nombre d’états. Aucun élargissement de domaine ni substitution de la seule valeur.

1. Comparer les dictionnaires complets avec le portefeuille d’origine et la meilleure référence candidate de III (réducteur R09 et partage d’états), sous les mêmes coûts et données. 4 000 graphes de 1 à 10 lignes et 128 de 14, graine 161204. Contrôle indépendant par énumération d’ordres sur 200 petits cas. Toute divergence empêche la recommandation. Conserver les contre-exemples minimaux.
2. Sur les cinq profils du banc M03/Hermes de III, mesurer après huit rotations les médianes de temps et deux pics Python séparés. Aucune hypothèse de bénéfice sur chaîne ou petit graphe. Première règle prospective, utiliser le candidat si au moins huit lignes éligibles. Toute révision ultérieure est exploratoire et doit être confrontée à de nouveaux profils. Conserver l’implémentation de référence hors domaine. Aucun usage de modèle ou changement des seuils.

### Extension exploratoire après le lot B02

La règle « huit éligibles » a régressé sur la chaîne du lecteur M03. Conserver cette première comparaison. Vérifier deux risques nouveaux avant de recommander un raccord.

- Une égalité massive à la plus petite durée peut rendre la reconstruction répétée plus coûteuse que la référence R09. Témoin de 14 tâches de durée et valeur unitaires sous budget 7. Essayer de partager la recherche du témoin en remontant l’arbre des prédécesseurs si nécessaire. Même résultat complet exigé.
- Variante exploratoire de sélection fondée sur le nombre de tâches immédiatement disponibles et sur le temps restant, sans regarder le résultat. Essais distincts sur huit profils nouveaux au minimum, dont éventail, deux chaînes, forte concentration d’égalités, échéances, grands entiers signés et budget étroit. Comparer réponse et temps appariés avec la référence R09 de III. Conserver les régressions et mesurer séparément l’usage dans le chemin D01 de M02 en copie, avant toute recommandation.

## B02/D01/F01/H · M02 avec M03, M06 et R08

Le calcul indépendant de la référence a dominé le coût local du témoin D01. Tester la réutilisation de la méthode exacte de III sur une relaxation d’un graphe sériel, puis la vérification d’un témoin réalisable de même valeur sur l’instance d’origine. Ce chemin ne peut pas appeler le calcul général qu’il doit contrôler. À défaut de preuve, conserver la référence indépendante existante ou UNKNOWN. Aucune proposition ou information de la réponse du modèle ne sert à construire cette référence. Ni changement d’acceptation, ni extension au contrat avec échéances, ni changement de la transaction ou du transport.

- Comparer à l’énumérateur indépendant de II sur 1 200 instances de 1 à 9 tâches, graine 161205, dont coûts et valeurs signées, acquis et conditions manquantes. Toute valeur certifiée fausse invalide le mécanisme. Tester les débordements de capacité, les ex æquo et les dépendances négatives. Garder les refus, même sur les cas où une autre preuve aurait été possible.
- Sur le cas D01 dense déjà connu, conserver les cinq verdicts, la garde de désaccord et le coût de référence mesuré séparément. Comparer au calcul exhaustif, au raccourci direct de III sur le seul sous-domaine qu’il accepte et à un témoin avec dépendances. Aucun remplacement de l’oracle gelé ni prétention d’indépendance d’évaluateurs humains.
