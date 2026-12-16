# M02 — TI07/TI02, test de marge pour paires indépendantes non identiquement distribuées
16 décembre 2026. PASS_SCOPE_M02_HETEROGENEOUS_PAIRED_MARGIN_REFERENCE_13_OF_13 / CANDIDATE_FIXED_PRODUCT_TEST_WITHOUT_IID / PARK_TEST_SELECTION / UNKNOWN_REAL_SAMPLING_DESIGN_AND_POWER.

## Reprise
Main c40178fcf47db9aa1344ee78046975927d12654a; ETAT b90ba54543e43a473ffb9950f8fc3514ed8bbd03; stratégie TI c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0; PR5 OPEN/DRAFT, HEAD bff2ee0cd8ada57276f949162111e1b838d908d3, annexe candidate 4ae4234fcc89dfae7b25ed1ebfc33a3e98b25f10. Réutilisation du finding exact 447cd874728cd19066115190c0bd3db4ee3d5d83 (marges CP non garanties sous hétérogénéité), de l'enveloppe IID 14fa8276aa749ac49e9908097bf9be1dfcb73160 et de la puissance IID 4f67bd54188c28d1b372e6fa1055412ca2aa0525, sans rejeu. Recherche de branches de test hétérogène/borne/zero-discordance sans équivalent identifié ; ancien fil physique UNKNOWN, pas d'effet partagé. GitHub pull/push déclarés true, aucune permission runtime déduite.

## Preuve mathématique et domaine
Pour X_i dans {-1,0,1}, paires mutuellement indépendantes, lois possiblement distinctes, poids égaux et n fixé, tester H0 : moyenne des espérances <= -m, avec 0<m<1. Pour lambda fixé dans [0,1/(1-m)], produit E_lambda=produit_i(1+lambda*(X_i+m)) non négatif. Par indépendance, son espérance est le produit des facteurs moyens, dont la moyenne est <=1 sous H0 ; AM-GM implique espérance <=1. Markov implique P(E_lambda>=1/alpha)<=alpha. Toute combinaison convexe de tels produits avec poids et lambdas fixés avant observation conserve cette garantie. Ce résultat porte sur le test unilatéral d'une marge spécifiée ; ce n'est pas le CP historique, ni un intervalle complet, ni une preuve de couverture du CP combiné. La preuve ne s'applique pas en cas de dépendance entre missions, poids inégaux pour la cible, sélection adaptative du test, labels manquants ou population non définie. Les deux sorties de test ne peuvent être sélectionnées post-hoc au niveau nominal sans correction. Aucune hypothèse d'indépendance réelle démontrée.

## Exécution et preuves
Plan et témoin prépubliés ensemble : 6b5a095521a9630aa041bc165796130a4fbbc6cf, blob 74e32779836ce40aa194c4503d31cf5bfb6f6796. Texte relu au commit exact puis exécuté avec new Function(source + return witness()) dans un scratch V8 Chat classique. Retour normal, sans processus OS ni réseau pendant le calcul. RESULT.json 4041e68e0d7b5056a5f4b7358ebb9ac9c68906c1, blob df12adbfe9a1d29ba889708dd33848da5e5823eb, relu : 13/13 assertions, 4671 vecteurs de lois examinés (1237 sous le nul), contrôle des masses et des espérances/taux de rejet exacts en BigInt pour lambda maximal, moitié et mélange fixe 1/2, plus comparaison calcul direct/énumération de chemins. Les 1237 lois du nul sont synthétiques, pas des observations indépendantes. Pas de clock/custody indépendante ni reviewer distinct d'identité.

Exemples pour m=1/4, alpha=1/4 uniquement dans les petites grilles : n=3, 867 lois nulles, masse de rejet maximale observée 12/64 (lambda max), 2/64 (moitié), 6/64 (mélange) ; n=4, 370 lois nulles, maxima 2/16,1/16,2/16. Aucun dépassement sur les grilles, aucun maximum global affirmé ; le raisonnement analytique justifie le contrôle sous ses hypothèses hors grille. Le calcul produit direct n'est pas une reproduction indépendante.

Pour lambda=1/(1-m), facteurs [0, 1/(1-m), 2/(1-m)] sur perte, égalité, gain. Si toutes les paires sont à égalité, rejet possible dès (1-m)^n <= alpha. Seuils de cette règle exacte, vérifiés avec le prédécesseur :
|m|alpha|n minimum pour toutes égalités|
|---|---|---:|
|5pp|0.05|59|
|5pp|0.025|72|
|2pp|0.05|149|
|2pp|0.025|183|
Ces seuils ne sont ni puissance, ni taille nécessaire universelle, ni règle PR5. Au lambda maximal une seule perte annule le produit : limite matérielle de puissance. Le mélange fixe peut tolérer des pertes mais sa puissance reste inconnue aux marges utiles ; aucune supériorité sur CP ou autre méthode démontrée.

## Décision
Fournir au futur gel de campagne une alternative mathématique conservatrice pour la cible moyenne à poids égaux sous indépendance non IID effectivement justifiée ; maintenir la méthode existante si son design est justifié, sinon choisir prospectivement avec QA indépendante, puissance et multiplicité admissibles. Ne pas substituer cette règle aux seuils historiques ou à l'annexe PR5 proposée, ne pas annoncer N4/N5 depuis un cas toutes égalités. C2 STOP/NON_EXECUTED, N4/N5 BLOCK. Aucune campagne, modèle, runtime, Oracle, Quant, projet réel, corpus, lot refusé/masqué, permission, service, coût, main/ETAT, PR, fusion ou activation. Aucun nouveau moteur ni helper produit. Prochain geste : examiner les méthodes concurrentes uniquement lorsqu'un estimand et plan admissibles sont disponibles ; sinon PARK.
