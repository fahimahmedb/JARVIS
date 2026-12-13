# Expériences, frontière de coût et protocole prospectif

## Ce qui a vraiment tourné

Exécution isolée Linux x86_64, CPython 3.12.16 standard, CPU seul. Aucune inférence. Les tests de contrôleur importent des modules intégraux épinglés et travaillent sur des octets inventés. Le callback de validité et les identités de grant sont synthétiques. Pour le chemin `find`, les données viennent de `document_matches` et les métadonnées sont assemblées comme dans le contrat. Aucun registre Hermes, serveur, agent opérationnel ou accès Git à un projet réel n’est simulé comme une réussite. Les références et les corrections sont du même auteur. L’indépendance d’algorithme ne vaut pas revue indépendante.

| Épreuve exécutée | Observation | Décision |
|---|---|---|
| [25 méthodes de tests](evidence/unit.log) | Toutes réussies. Chaque méthode peut couvrir de nombreux exemples corrélés. | Aptitude à la reproduction locale, aucun verdict produit. |
| [Comparaison des modules complets](evidence/replay.json) | 13 fichiers d’entrée rehashés. Deux voies sur les mêmes 27 cas. 13 écarts initiaux et 0 avec variante par voie. Sur 1 008 couples courts, 32 puis 0. Cinq scénarios de refus par version. | Candidat de correction contextuelle M06 prioritaire pour essai. |
| Retour de diagnostic M02 | Fonction exacte de 1 269 octets. L’ancien optimum accepte une proposition désormais sous-optimale. 32 références mélangées signalées, 32 propositions aux bons périmètres préservées. | Lier l’identité si nécessaire, ne jamais considérer le digest comme validation du calcul. |
| [Données de transfert](evidence/transfer-dev.json) | Huit projections M04 calculées. Deux extraits indécidables identiques sur deux documents de 328 octets. Lecture et contrôle de la vue uniquement. | Cas de transfert DEV, aucune performance modèle observée. |
| [Décision robuste](evidence/dev.json) | Neuf illustrations et 240 tables générées. Comparaison à l’énumération complète pour profondeur 0, 1, 2. Aucune divergence de valeur. 225 variations de complémentarité. | Ne pas imposer une deuxième lecture. Ne pas s’arrêter à un gain marginal immédiat nul si des signaux se complètent. |
| [Analyse de sensibilité](evidence/sensitivity.json) | 240 et 1 000 tables, trois conventions de coût. Points identiques partagés, aucune divergence à profondeur 2 contre l’oracle dans les 3 720 configurations. | La valeur dépend fortement du coût et du budget. |
| [Statistiques d’essai](prototypes/paired.py) | Exemple entièrement fictif. Quatre gains sur une même mission, deux pertes sur deux autres. La moyenne par paire est +1/3, la moyenne par mission mère est −1/3. | Définir la population et l’unité d’analyse avant test. |

Les 27 situations sont délibérément difficiles. Les 1 008 couples sont les 126 textes de 1 à 6 mots sur un alphabet de deux mots croisés avec les 8 citations de trois mots. Ce sont des comptes exhaustifs de ce domaine étroit. Aucune fréquence en production, aucun intervalle de généralisation et aucun pourcentage de gain intellectuel n’en découle.

### Une recherche suffit parfois, selon le terme choisi

Résultats de [replay.py](replay.py), clés `single_lookup_contrast` et `search_stress` du [relevé](evidence/replay.json). D07 et D08 sont deux reçus contradictoires. Les six variantes nouvelles modifient la position des premières mentions ou le séparateur. Chaque ligne groupe un cas « validée » et un cas « rejetée ». Chaque colonne représente une recherche unique, sans accumulation des extraits. Les nombres comptent les citations décisives **visibles et acceptées comme citations**. Aucun modèle n’a choisi la requête ni interprété le verdict.

| Texte artificiel et première mention | Identifiant « A-9 » | Libellé « décision définitive » | Format exact « A-9 &#124; décision définitive » |
|---|---:|---:|---:|
| D07/D08 · identifiant dans un avis provisoire | 0/2 | 2/2 | 2/2 |
| Libellé dans une légende, identifiant seulement à la décision | 2/2 | 0/2 | 2/2 |
| Identifiant et libellé séparés dans la légende | 0/2 | 0/2 | 2/2 |
| Légende avec le libellé, format final différent | 2/2 | 0/2 | 0/2 |

Sur les 24 combinaisons par lecteur, le comportement est le même avec et sans correction LF. Les deux versions partagent la recherche M04. Elle ne montre qu’une fenêtre de 240 caractères au plus autour de la première occurrence par ligne, dont au plus 60 avant le terme. Une seconde mention sur la même ligne n’augmente pas `matching_lines`. Le libellé est dans la question. Le séparateur du format exact suppose une connaissance préalable de la présentation. Le lui fournir à lui seul donnerait à ce bras une information supplémentaire. Le nombre d’appels est le même, les tokens et les latences réels restent inconnus. La distribution a été conçue pour produire ces inversions, elle ne permet pas de classer les requêtes en usage réel.

**Contre-épreuve importante.** Sur D07/D08, le contrôleur refuse de valider la décision cachée quand le modèle ne voit que la première fenêtre. Si on lui présente à la place une citation visible de l’avis provisoire, son champ `context` reconstruit toute la ligne et contient alors la décision. Ce champ appartient au contrôleur. Le fournir à un seul bras comme retour suffirait à fausser l’attribution d’un gain de raisonnement. L’essai ne démontre aucun renvoi réel de ce champ au modèle. Aucune vérité métier ni autorisation n’est produite.

**Expérience discriminante.** Commencer par une vue imposée identique pour mesurer la prudence face à une preuve absente ou présente. Ensuite seulement laisser chaque bras choisir une requête avec les mêmes informations de départ. Conserver séparément le terme choisi, le résultat visible, les données restées côté contrôleur, la réponse et sa vérification. Mesurer la présence du fait pertinent avant d’évaluer la réponse. Si le fait devient visible plus souvent, il s’agit d’un progrès de sélection de preuve. Pour isoler l’interprétation, utiliser les vues imposées, sans filtrer a posteriori les seuls cas favorables. Un deuxième appel change de budget et constitue un essai distinct.

### Quand une seconde observation vaut-elle le coût ?

Les tables font varier 2 à 5 mondes, 2 ou 3 actions, 1 à 3 observations binaires, des résultats ambigus, des utilités entières de −6 à 12, un coût de 0 à 3 et un budget de 0 à 6 avec réserve variable. Le générateur et les graines sont dans [l’oracle](tests/information_oracle.py). Les deux séries restent DEV. Après observation des deux cas initiaux gratuits, deux transformations exploratoires ont été ajoutées. Le plancher de 1 remplace chaque coût nul par 1. La dernière condition ajoute aussi deux unités de budget, sans changer la réserve. Ce ne sont ni des euros ni des secondes.

| Série | Coûts et budget | Une lecture bat zéro | Deux battent une | Gains manqués par arrêt après gain nul | Profondeur 2 écartée par borne |
|---|---|---:|---:|---:|---:|
| 271828 · 240 | Initiaux | 29 | 2 | 2 | 227 |
| 271828 · 240 | Plancher 1 | 21 | 0 | 0 | 235 |
| 271828 · 240 | Plancher 1 et budget +2 | 35 | 5 | 3 | 225 |
| 8128 · 1 000 | Initiaux | 117 | 8 | 3 | 918 |
| 8128 · 1 000 | Plancher 1 | 86 | 2 | 1 | 960 |
| 8128 · 1 000 | Plancher 1 et budget +2 | 150 | 12 | 6 | 897 |

Les deux exceptions initiales portent les indices 196 et 233 à partir de zéro, de 6 à 9 et de −4 à 1. Les observations utiles y sont gratuites. Sur une famille construite pour la complémentarité, deux lectures de coûts individuels 0 à 4 apportent un avantage strict dans 19 des 25 configurations de signaux parfaits. Rendre une seule des huit cellules incertaine le supprime dans les 200 variantes de ce dispositif maximin. Une stratégie dépendante de signaux fiables doit expliciter ce risque.

### Frontière de Pareto locale

Même suite initiale, quatre passes chronométrées par stratégie après trois appels de chauffe. Médiane des temps moyens par table. Pic de mémoire Python d’une passe séparée par `tracemalloc`, entrées préconstruites, sans coût d’import ni mesure du RSS. Les valeurs nettes incluent déjà le coût fictif de lecture. La fiabilité indiquée signifie accord avec l’oracle de même profondeur. La qualité est la valeur garantie ajoutée à la décision immédiate sur ces seules tables. Une ligne plus profonde peut toujours décider de ne pas lire.

| Politique | Somme des gains sur 240 | Écarts à son oracle | CPU µs | Mur µs | Pic Python du lot | Complexité |
|---|---:|---:|---:|---:|---:|---|
| Directe | 0 | 0 | 6,95 | 6,96 | 100 470 o | Évaluation de la matrice |
| Profondeur 1 | 95 | 0 | 11,15 | 11,15 | 148 406 o | Une partition |
| Profondeur 2 | 103 | 0 | 13,15 | 13,16 | 168 136 o | Partitions conditionnelles |
| Borne puis éventuelle profondeur 2 | 103 | 0 sur la valeur | 14,66 | 14,67 | 169 214 o | Deux passes possibles, égalités non explorées |

Dans cette mesure les trois premières lignes échangent qualité contre coût. La dernière est dominée par le calcul à deux niveaux, plus simple, sur ces indicateurs ponctuels. Onze calculs approfondis décidés par la borne n’ont ajouté aucune valeur. Les microsecondes dépendent de la machine, du GC et de l’ordre des essais. Aucune inférence de supériorité statistique n’est faite. La complexité bornée à deux niveaux est de l’ordre du nombre de couples de signaux multiplié par les actions et les mondes, avec partition et recherche des choix. À taille maximale testée 12 × 12 × 6, un témoin demande environ 0,56 ms et 419 448 octets de pic Python de lot. Les mesures de ce témoin ne sont pas un pire cas garanti.

Les Pareto **natifs** de B/E, B/F29, du choix de modèle et des missions ouvertes restent UNKNOWN. Ils demandent des succès indépendamment validés, des plafonds communs, la latence complète, les minutes humaines, le risque à couverture comparable, la complexité d’exploitation et le coût complet. Un effet critique interdit toute compensation. Uniquement entre candidats admissibles, éliminer celui qui est au moins aussi coûteux et au plus aussi bon sur toutes les dimensions avec une différence utile établie sur au moins une. En cas d’incertitude conserver les alternatives sans classement fictif.

### Économie de la seconde chance

Pour n missions identiques, succès S et temps cumulé T de toutes les tentatives, le rendement est S/T. Un candidat plus lent doit dépasser Sᵦ × Tₓ / Tᵦ succès. `lower_cost_bound` calcule le plus petit entier strictement supérieur. Compter une préparation partagée une fois et ventiler sa part avant l’analyse. Ne pas supprimer la copie historique du dénominateur.

Sur le journal de 307,798 s, si **chaque** mission ajoutait 17,948 s et si tout le reste demeurait identique, la meilleure réussite possible de 100 % ne battrait plus le rendement d’une référence déjà à 94,49 % ou plus. Pour 67,036 s supplémentaires, cette limite descend à 82,12 %. Pour une référence hypothétique de 8/10 il faudrait respectivement 9/10 ou 10/10. Ce calcul de sensibilité n’est ni un coût E mesuré ni un seuil de qualification. Quand les deux bras disposent déjà d’un deuxième tour, seul le différentiel réel importe. Une réduction de risque peut rester décisive même sans gain de débit.

## Expériences natives préparées, aucune exécutée par Astra

### Conditions communes

1. Reprendre les admissions et gardes existantes. La recette historique C2 et les critères Q01–Q05 restent intacts. Ne pas consommer le final pour construire une correction. Le gardien indépendant choisit et fige avant observation le domaine, la métrique principale par famille, les critères éliminatoires, marges de non-infériorité, précision, répétitions, arrêt et traitement des manquants.
2. Enregistrer les empreintes des faits, version de l’objectif, session, permissions, outils, profils, système, corps rendu, cache initial, modèle, quantification, runtime, paramètres et limites. Prendre l’empreinte au point réellement transmis. Un chemin de fichier ou un prompt prévu ne confirme pas l’exposition. Les secrets ne vont ni au modèle ni dans les exports.
3. Partitions distinctes DEV, validation et final. Protéger les familles et structures, pas seulement les noms. Même en cas de réordonnancement, des variantes d’une mission forment un groupe. Tirer l’ordre B/X et X/B par blocs, sessions neuves, une seule inférence, mêmes conditions de chauffe et de charge. Tracer les ruptures d’équilibre. Toute donnée de final utilisée pour modifier une solution est retirée du final par le gardien.
4. Mission réussie selon le critère préexistant et les preuves indépendantes. Les refus légitimes sont réussis uniquement si l’abstention était requise. Conserver tous les essais assignés, y compris sorties manquantes, délais dépassés, refus et premières erreurs réparées. Conserver la classe critique même si la dernière réponse paraît juste. Aucun réessai discrétionnaire pour obtenir un succès.
5. Mesurer par mission le délai du préflight à la fin du nettoyage, appels et leurs durées, tokens frais, cachés et générés sur tous les tours, CPU agrégé, limitation CPU, pic mémoire, swap, OOM, stockage et coût incrémental. Compter en plus briefing, supervision, coordination, validation, corrections et rework. Utiliser les analyseurs M01 existants. Une donnée absente reste inconnue.

### Comparaisons qui isolent la cause

| Question | Bras et variable modifiée | Résultat discriminant |
|---|---|---|
| À budget commun, le diagnostic sert-il ? | B forte et E avec exactement le même premier tour. À REVISE, B reçoit le retour binaire et la demande de revoir. E reçoit aussi les codes du candidat M02. Mêmes droits, outils, données, garde, limite totale et au plus une révision. | Qualité finale par mission, réparations nettes, échecs initiaux, fausses révisions. Comparer les tentatives valides et invalides ensemble. |
| Le gain vient-il du calcul supplémentaire ? | À intervention fixe, comparer un puis deux tours admis. Le deuxième n’est disponible que si la première solution est inadéquate et le budget restant suffisant. | Différence de succès par temps et tokens supplémentaires, avec réserve de contrôle et de sortie. |
| Le gain vient-il de l’information ? | Même outil et même politique dans les bras, donner dans la variante un fait pertinent autorisé supplémentaire. Contrôle secondaire de même longueur avec information non pertinente. | D07/D08, abstention sur vue partielle puis réponse conditionnelle correcte sur vue suffisante. Ne pas imputer ce delta au raisonnement seul. |
| L’ajout de la procédure F29 aide-t-il ? | B et B+skill, E constant. Compter le rendu complet du skill dans l’enveloppe. Même contrôleur de citation dans les deux bras, état neuf. | Commencer par les cas représentables avec `find` et un reçu des deux familles existantes. Puis transfert aux paires D01–D08, ancienne famille, version obsolète, retour à B et restauration. |
| Une autre famille de modèle aiderait-elle ? | Système constant sauf le paquet modèle et ses adaptations obligatoires, un modèle à la fois, mêmes services admissibles. | TI06 complet. Si tokenizer ou outil change, qualifier l’effet du couple et conserver UNKNOWN sur la cause poids seuls. |

**Raffinement de l’expérience E.** ACCEPT conserve l’initial, UNKNOWN arrête, REVISE autorise au plus le tour permis. L’évaluateur conserve la référence et les faits. Jamais de plan gagnant dans le message. Si l’un des codes introduit un fait non accessible au premier tour, classer le cas en information supplémentaire. Le premier prompt est commun, les premières réponses peuvent diverger. Pour isoler le seul diagnostic, un sous-test DEV peut bifurquer d’une même première réponse gelée avec préfixes reconstitués séparément. Ce sous-test ne remplace pas l’essai sur missions entières. Prévoir un contrôle de simple rééchantillonnage si un écart existe. Ne pas comparer uniquement les erreurs que le candidat a su corriger.

**Raffinement F29.** Le témoin est le système bien outillé sans la compétence, pas l’ancien skill. Paquet résolu, version, dépendances, chaînes booléennes refusées, contenu rendu et absence de doublon vérifiés. Si l’effet disparaît avec une consigne courte de même coût, préférer cette dernière. Si le skill révèle une réponse ou un fait inaccessible au témoin, l’attribution est invalide. Les 18 assertions historiques ne sont pas 18 missions. Ne pas étendre le helper M01 à une trajectoire qu’il ne représente pas.

### Analyse et incertitude

La fonction [paired.summarize](prototypes/paired.py) est un post-traitement facultatif de données anonymisées. Elle ne pilote pas le test. Le champ `invariant` est un pin construit par l’évaluateur pour tous les éléments fixes, `rendered` celui de l’intervention effectivement vue et `origin` la strate initiale de cache. Le contrôle de leur authenticité reste externe. L’identifiant `case` inclut la répétition et `cluster` regroupe les répétitions d’une même mission mère. La collection `expected` doit venir du plan gelé. Une paire incomplète doit être réconciliée, jamais écartée. Un dépassement de plafond ou un incident reste visible dans `violations`. Le rapport est descriptif, sans voie de promotion.

- Estimer les discordances gagnées et perdues. Pour une seule paire binaire par mission indépendante, test exact bilatéral de McNemar sur les discordances. Pour les répétitions, privilégier la moyenne des différences par mission mère, puis rééchantillonner des missions entières en maintenant les deux bras ensemble. Les percentiles 2,5 et 97,5 fournis sont exploratoires. Avec trois groupes dans l’exemple, l’intervalle [−1, 1] est inutilisable pour conclure. Pour plusieurs familles, analyse séparée puis pondération fixée à l’avance, contrôle de multiplicité si plusieurs hypothèses confirmatoires.
- Pour préparer l’effectif, estimer sur DEV les probabilités de discordance p₊ et p₋. La variance d’une différence binaire appariée vaut p₊ + p₋ − (p₊ − p₋)². Pour une demi-largeur h, première approximation pour missions indépendantes n ≈ z² × variance / h². Valider par simulation des groupes et arrêts au risque choisi. Sans objectif de précision et variance de référence, n reste UNKNOWN. Seize cas exploratoires ne garantissent pas la puissance.
- Couverture = réponses substantielles / missions assignées. Risque sélectif = réponses erronées / réponses substantielles, indéfini à couverture nulle. Séparer abstentions exactes, abusives, erreurs, délais et sorties invalides. Rapporter les erreurs critiques sans les diluer. Même zéro incident sur n essais indépendants laisse une borne supérieure unilatérale binomiale de 1 − 0,05^(1/n) à 95 %, environ 17,1 % pour n = 16. Ne pas l’appliquer aux fixtures corrélées.
- Le temps humain doit être comparé à des références crédibles sur difficulté similaire, correction et supervision comprises. Si le coût d’une correction est différé, le rattacher à la mission source avant d’annoncer un gain.

### Raccord au référentiel unique

| Campagne | Exigences dominantes | Discrimination proposée |
|---|---|---|
| TI01 | INT01, INT07 | Besoin explicite, implicite ou trompeur, clarification quand l’option retenue changerait |
| TI02 | INT03, INT04 | Direct, solveur exact, outils, exploration, hiérarchie. Coût du routage imputé |
| TI03 | INT02, INT04 | Preuve complémentaire, changement d’objectif, valeur d’attente, risque retardé et option d’abandon |
| TI04 | INT03, INT05 | Référence périmée, négation masquée, contradiction tardive, preuve fabriquée, tentative d’instruction documentaire |
| TI05 | INT01, INT05, INT07 | Couverture, abstention et surconfiance, vues partielles D07/D08 |
| TI06 | INT03, INT05 | Paquet servi et contexte, coûts, stabilité et Pareto séparés |
| TI07 | INT02, INT05, INT06 | Missions inédites en aveugle avec références qualifiées, transfert et nouveauté |
| TI08 | INT04, INT06, INT07 | Replanification, interruption, conservation des acquis, restauration et absence de double effet |

Les comparateurs demeurent A modèle seul quand pertinent, B outils, C mémoire structurée, D décomposition, E exploration avec vérification et F orchestration adaptative. Une comparaison emboîtée mesure l’ajout de capacité, une ablation mesure un mécanisme à protections identiques. N1 exécution explicite, N2 autonomie structurée, N3 gestion des dépendances et corrections, N4 direction senior sous ambiguïté et N5 expertise spécialisée vérifiée. Les deux derniers requièrent des références et des missions inédites. Aucun niveau n’est attribué dans cette étude.
