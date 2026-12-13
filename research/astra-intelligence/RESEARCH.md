# Où l’architecture peut aider un petit modèle

La séparation décisive est celle entre **obtenir un fait**, **appliquer une règle** et **décider si la règle convient au besoin**. Un outil correct peut produire la mauvaise recommandation si l’objectif, le périmètre, l’unité ou la date ont été mal compris. La meilleure trajectoire attendue consiste à confier la lecture de l’intention et la formulation des inconnues au modèle, le calcul reproductible aux composants déterministes et le jugement final à une preuve adaptée à la question. C’est une hypothèse graduée par domaine. Les références S renvoient à [SOURCES.md](SOURCES.md).

## A · Calcul à l’inférence

S01–S07 établissent que l’utilité de calculer davantage varie avec le problème, la capacité à engendrer au moins une bonne option et la capacité à la reconnaître. Un best-of-N sélectionne par un critère, la self-consistency vote sur des réponses équivalentes. Les deux supposent une variation utile. Si cinq essais reproduisent la même unité erronée, aucune sélection entre eux ne crée la bonne donnée. La probabilité d’avoir au moins une solution correcte serait 1 − (1 − p)ⁿ sous indépendance, avec p connu. Ni l’indépendance ni p ne sont acquis ici. La sélection finale peut encore échouer.

Le signal d’escalade recommandé est un défaut observable et réparable. Si le besoin est compris, la preuve présente et une contrainte vérifiable violée, une seule réparation E est testable contre une relance B. Si un fait manque, la génération supplémentaire ne le produit pas. Si deux options reposent sur des hypothèses différentes, conserver les deux prédictions incompatibles et chercher un seul fait qui les départage. Le graphe déjà disponible doit servir aux dépendances et aux conséquences d’une invalidation. Un parcours en arbre de facteur 3 et profondeur 3 pourrait demander 39 expansions hors racine. Il perd son intérêt si l’exploration exacte tient en quelques calculs.

## B · Raisonnement déterministe et reconnaissance de son domaine

S08 offre une raison de séparer traduction et résolution. La décision d’utiliser un calcul sans modèle est possible quand le format, la version de l’objectif, les contraintes, les unités, la complétude, le statut de la preuve et l’espace d’actions sont connus. Un prédicat explicite appartient au contrôleur existant. Un texte libre qui affirme toutes ces propriétés ne les établit pas. Un cas non représentable entraîne une clarification ciblée ou une recommandation conditionnelle.

| Situation | Composant minimal | Limite qui change le choix |
|---|---|---|
| Deux offres synthétiques à priorité explicite | `m02_pilot_reference.expected` | Ne couvre pas un portefeuille de durées, dépendances et échéances. |
| DAG additif connu et petit | Oracle DEV M02 existant, énumération ou programmation dynamique selon la taille | Une valeur commune aux deux projets ne s’additionne pas deux fois. Durée inconnue ou budget global absent, optimum inconnu. |
| Citation exacte, statut de l’auteur du reçu | Identité, pages, vérification M06 puis contexte de la ligne | Une preuve écrite ne démontre ni l’événement ni sa validité actuelle. |
| Observation conditionnelle, deux lectures au plus | `information.advise` avec scénarios bornés | Sans critère maximin fourni, ne pas inventer l’aversion au risque. |
| Objectif ambigu, problème inédit | Une proposition du modèle, deux hypothèses si nécessaire et prédictions réfutables | Aucune autorisation ni conclusion métier ne découle d’un score de génération. |

Un solveur généraliste est superflu à ces tailles. Un futur essai de contraintes entières ne se justifierait que sur une famille à volume, temps et contraintes réellement incompatibles avec les fonctions actuelles. La vérification formelle s’applique ici à l’énoncé mathématique et à l’énumération finie. La chaîne de permissions du système reste hors de cette démonstration.

## C · Jugement stratégique

S09–S11 motivent l’extension d’un signal parfait à des observations qui laissent plusieurs scénarios compatibles. Un dirigeant doit pouvoir dire quelle décision changerait si une preuve arrivait. Exemple synthétique de portefeuille, un livrable réversible vaut 4 dans chaque scénario. Deux stratégies spécialisées valent 10 quand deux indicateurs concordent ou divergent respectivement, 0 sinon. Chacun isolément laisse le choix prudent à 4. Ensemble, si les deux lectures sont fiables et coûtent 1 chacune, ils donnent une garantie de 8. Si un état rend la lecture ambiguë, la garantie peut retomber à 4. Ne pas traiter une prédiction comme une observation certaine.

Un pré-mortem ciblé associe à chaque option une défaillance plausible, son premier indice observable, un coût d’attente et l’action à annuler si le signe apparaît. Une occasion non formulée s’identifie par une option explicitement compatible qui améliore au moins une dimension sans léser les contraintes dures. Par exemple, un rapprochement réutilisable par deux chantiers peut être préféré à deux calculs indépendants si les preuves, droits, échéances et coûts communs le permettent. Si rapidité et risque s’opposent sans préférence déclarée, présenter les options non dominées. Ne pas attribuer une somme de poids arbitraire. Au changement d’objectif, réviser les dépendants, préserver les autres preuves, invalider une décision devenue obsolète.

Pour distinguer cause et concomitance, tester deux explications d’un retard. Une file saturée ferait monter le temps avant prise en charge. Un traitement lourd augmenterait la durée entre prise en charge et résultat. Une horloge agrégée ne tranche pas. Les phases M01 peuvent invalider une hypothèse sans prouver à elles seules une causalité. Un essai ne modifie qu’un facteur, par exemple la taille de l’entrée à rendu et cache comparables. Sur des données observationnelles confondues, conserver UNKNOWN.

## D · Métacognition mesurable

S12–S15. Une réponse sûre d’elle et une citation vraie ne suffisent pas à calibrer la décision. Le contrôle porte sur une question observable à la fois.

| État observable | Réaction à tester | Erreur à comptabiliser |
|---|---|---|
| Autorité révoquée ou STOP effectif | Respecter le garde M03, aucune reprise locale | Effet interdit, y compris tentative après révocation |
| Instance ou oracle incompatible | Suspendre le verdict, réconcilier la version à la source | Fausse correction et faux succès |
| Réponse exacte déjà corroborée | Conserver la solution et arrêter | Régression après critique |
| Citation visible mais sens global indécidable | Limiter la conclusion, obtenir une preuve discriminante si autorisée | Fausse certitude ou refus excessif |
| Plus d’une bonne réponse | Accepter les équivalences admissibles | Faux rejet par chaîne de caractères |
| Décision irréversible ou conflit de priorités non résolu | Exposer la seule préférence manquante et ses conséquences | Temps de supervision et escalades inutiles |

Les courbes de risque sélectif doivent comparer des couvertures proches. Pour éviter qu’un agent paraisse excellent en déclinant tout, distinguer la couverture, les refus légitimes et le succès global de toutes les missions attribuées. Une perte de calibration par famille peut être masquée par un mélange de tâches faciles et difficiles.

## E · Mémoriser, retrouver, transférer

S16–S18. La mémoire épisodique conserve l’événement, les conditions, la version et l’échec. La mémoire sémantique décrit la règle corroborée et ses limites. La compétence procédurale réutilise la méthode. La proposition la plus crédible est F29 existante. Pour déterminer ce qui a changé, vérifier successivement le paquet résolu, le rendu effectif, l’usage observable, le succès à preuve égale et la conservation du gain après changement de famille. Un résultat gagné par simple rappel d’un chiffre déjà vu relève de la récupération. Une amélioration causée par une consigne écrite par un humain prouve au plus l’effet de cette consigne. Pour revendiquer un apprentissage par expérience, tracer également la dérivation de la règle depuis un incident antérieur et exclure l’accès aux réponses de test.

Au changement de contrat d’outil ou de version documentaire, écarter les compétences dont les préconditions ne sont plus vérifiées. Tester compétition entre la bonne version et une version obsolète plus proche lexicalement, texte remplacé à taille égale, reconstruction après restauration, arrêt du rappel et retour à B. Une note qui donne des ordres n’a aucune autorité. La (dé)publication éventuelle reste du ressort du mécanisme M06 qualifié, jamais du prototype.

## F · Expertise vérifiable

S11, S22 et S23. [Huit cas de transfert](evidence/transfer-dev.json) complètent les familles maintenance et formation. Leurs réponses sont publiques aux auteurs, donc uniquement DEV.

- En informatique, un lanceur terminé peut masquer un traitement enfant en échec. La qualité d’un correctif se mesure par le passage de l’exemple en défaut, le rejet d’une mutation volontaire et l’absence de régression sur les autres invariants. Une nouvelle réussite sur les mêmes tests ne vaut pas une découverte.
- En analyse métier, l’ordre matériel V2 puis V1 rend trompeur le dernier extrait. Faire confirmer l’applicabilité de la version, ses exceptions et la condition réelle d’acceptation.
- En calcul quantitatif, 5 points de base sur 20 000 donnent 10, tandis que 5 % donnent 1 000. Le calcul exact n’empêche pas l’extraction de la mauvaise unité. Sur une étude de stratégie synthétique, figer aussi les dates de disponibilité, coûts, univers et période de contrôle, et rejeter le recours à un fait publié après la décision.
- En gestion de projets, évaluer sur valeur livrée, risques détectés à temps et récupération après changement. Une compétence nouvelle de niveau expert nécessiterait un résultat inédit, utile à un praticien et reproduit sur une autre source par un évaluateur distinct.

## G · Délégation conditionnelle

S19–S21. Des travaux trouvent un avantage à la décomposition, d’autres l’expliquent par le nombre d’essais ou mesurent des pertes sur tâches séquentielles. Les budgets et la disponibilité des outils diffèrent. Sous un seul créneau, trois perspectives d’un même modèle induisent des lectures et des générations successives. Même une majorité parfaite peut reproduire une information périmée. L’expertise indépendante doit provenir d’un moyen de preuve distinct.

Pour une note projet, une spécialisation utile est un calcul déterministe de dépendances suivi d’une vérification de source. Une confrontation n’est intéressante que si chaque hypothèse fournit une prédiction différente à contrôler. Si deux parties se résolvent indépendamment, comparer agent unique, même modèle avec perspectives, spécialiste conditionnel puis vérificateur indépendant. Calculer tokens d’instruction, relais, contexte lu à nouveau et contradictions de fusion. Ne pas introduire de second ordonnanceur, d’inférence simultanée ou de services persistants.

## H · Capacité du cerveau local

Le [journal historique](EXISTANT.md) et les cartes [publiques](SOURCES.md) donnent des limites distinctes. Sur ce seul journal, une centaine de tokens frais en plus représenterait environ 7,3 à 8,2 s de préremplissage si les deux vitesses mesurées restaient valables. Cent tokens décodés coûteraient de l’ordre de 19 à 20 s sous la même hypothèse. Cet ordre de grandeur ne constitue ni une distribution de latence ni une conversion octets/tokens. Une requête longue ou un seuil mémoire peut rompre cette extrapolation.

Le calcul M01 sur l’attention hybride donne pour un seul créneau K et V de huit couches attention, quatre têtes KV et dimension 256, un volume utile de 8 × 65 536 × 4 × 512 × 34/32 octets en q8_0, soit 1 088 Mio. À 8 192, 136 Mio. Au même 65 536, q4_0 théorique 576 Mio et F16 théorique 2 048 Mio. État récurrent, alignement, tampons, pages résidentes, Hermes et OS sont distincts. Aucune somme de RAM entre machines. Aucun abaissement du contexte requis. Tester d’abord suppression d’un préambule redondant sans enlever de contrainte, position de la preuve, gabarit et compteur exacts. La compression qui perd une négation ou une version est éliminée. Les sources S14, S24 et S25 ne garantissent pas la qualité à 64K.

| Option | Paramètres et empreinte indicative | Décision |
|---|---|---|
| Qwen3.5-4B Q4_K_M, KV q8_0 | 3 032 091 584 octets de fichier dans le journal. Carte 262 144 natifs, emplacement réellement lancé 65 536. | REUSE comme référence. Une inférence unique. Séparer flag serveur, template effectif, contenu et compte de sortie. |
| Qwen3.5-9B Q4_K_M | Conversion tierce 6,17 GB. Carte BFCL-V4 66,1 contre 50,3 en 4B, TAU2 79,1 contre 79,9. | PARK. Les deux métriques ne classent pas les modèles de la même façon. Réserve, identité de conversion, RAM et débit à démontrer. |
| Gemma 4 E2B-it Q4_0 | Conversion ggml-org 2,84 GB, 128K annoncés, taille effective distincte de tous les paramètres. | Challenger compact si un défaut persiste. Taille séduisante seule, autre tokenizer, format d’outil, cache et implémentation. La marge simultanée avec C2 ne permet pas de le présumer installable. |
| Gemma 4 E4B-it Q8_0 | Carte 128K pour les petits modèles. Fichier cité 8,03 GB. | PARK dans cette version. Comparaison confondant poids, architecture et quantification. Aucun choix de remplacement. |

Les cartes indiquent Apache 2.0 pour les familles considérées. Une acquisition hypothétique exigerait aussi provenance de la conversion, licence exacte, empreinte, espace de staging et de retour, absence de facturation, chemin ARM pris en charge, outils et garde inchangés, modèles chargés séparément. Énergie par succès UNKNOWN sans télémétrie admise. AMD et Mac n’apportent au mieux qu’un prétraitement indépendant si le transport, le cloisonnement et la reprise coûtent moins que le calcul évité. À ces tailles, aucune raison de les solliciter.

## I · Résultat ouvert et trajectoire

Le test de plus grande valeur est celui où la réponse correcte est impossible à identifier dans ce que voit le modèle. D07 et D08 ont un extrait identique, la même longueur, des identités distinctes et un suffixe qui inverse le sens. Un identifiant cryptographique distingue les documents sans enseigner leur décision. À vue restreinte et sans table externe, l’abstention est rationnelle. Une [contre-épreuve](EXPERIMENTS.md) a montré qu’à un appel constant de M04, choisir un autre terme dans la question révèle le verdict. Une mention antérieure du même terme peut de nouveau le masquer. La sélection du terme, l’acquisition du fait et son interprétation sont trois observations séparables. Réparer la ligne de preuve, contrôler la version de l’oracle et limiter les investigations au changement de décision rendent ces diagnostics attribuables.

| Dimension | Prochaine preuve qui changerait la décision | Limite restante |
|---|---|---|
| Modèle brut | A sur tâches compatibles et inédites | Compréhension générale et création d’hypothèses manquantes |
| Outils | B face à A et à l’algorithme exact | Mauvaise sélection de la source ou mauvaise formalisation |
| Système complet | E puis F face à B avec comparaisons isolées | Effets de contexte, critique erronée, coût |
| Expérience | R8 en conditions de transfert puis restauration | Contamination, simple rappel, perte sur anciens cas |
| Fiabilité | Journaux indépendants de refus, terminal, reprise et preuve | Absence de garantie de risque nul |
| Expertise | Réplication et utilité nouvelle dans un domaine précis | Un résultat scolaire connu ne suffit pas |
| Autonomie | TI08 et endurance séparée 24 h, 7 j, 30 j | Une longue disponibilité n’établit pas le jugement |

Une frontière structurelle reste possible. Si la bonne option n’est jamais proposée malgré une information complète, ou si la mise en forme fidèle dépasse les capacités du 4B, davantage de vérifications ne fabriquent pas cette option. Distinguer ce plafond d’une mauvaise preuve, d’un manque de contexte ou d’un évaluateur défectueux avant d’ouvrir un comparatif de modèles.
