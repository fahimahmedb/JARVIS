# JARVIS — Guide OWNER : ce que je pourrai faire depuis mon iPhone (M05)

> **Mode de développement actif — décision OWNER 2026-12-13 :** le chat responsable de ce jalon agit directement, sans coordinateur, assistant, attribution ni réception intermédiaire. Les anciennes mentions organisationnelles et étapes de passation ci-dessous sont historiques, non bloquantes. Les critères de qualification du produit restent des critères de résultat, pas des préconditions à chaque essai DEV autorisé. Appliquer le MANDAT et AGENTS actuels ; avancer sur les actions réversibles possibles, même si une dépendance finale reste ouverte.
Date : 2026-12-13 — v0.1. Statut : PROPOSED / GUIDE UTILISATEUR PRÉVISIONNEL, NON ADMIS, NON ACTIVÉ.
Ce document est une vue d'usage du contrat BA, pas une nouvelle SFD, un registre d'état ou une extension du mandat. Le Coordinateur en réceptionne le périmètre et décide de l'intégration. Aucune fonction mobile opérationnelle démontrée à cette date.

## Mise à jour du 14 décembre 2026 — consultation Safari attestée, fenêtre close

Le [reçu de l'essai privé 02](https://github.com/fahimahmedb/JARVIS/blob/0caa9e796aabf8a1b0d717d6c94ca9a263ad0db2/evidence/lot-09/m05-native-terminal-boundary-20261213/M05_IPHONE_02_WINDOW_TERMINAL_20261214.md) atteste une ouverture temporaire, une authentification réussie et la fermeture contrôlée de cette fenêtre. Le [témoin OWNER séparé](https://github.com/fahimahmedb/JARVIS/blob/276b565b0a62bccc9672f043a4131dbd591794af/evidence/lot-09/m05-native-terminal-boundary-20261213/M05_IPHONE_02_OWNER_PAGE_WITNESS_20261214.md) rapporte à 12 h 59 Paris : « J’ai vu la page de consultation ». Le serveur ne vérifie pas lui-même le rendu Safari ; son champ historique `safari_ui_verified=false` reste inchangé.

- **C01 et C10 PARTIAL** : accès privé authentifié et page vue ; champs précis, réseau distinct/refus, déconnexion volontaire, STOP/reprise et parcours autonome complet non attestés.
- **Pas d'accès mobile permanent disponible sur la base de ces reçus.** Essais 01/02 consommés ; fermeture contrôlée au relevé historique, aucun lien privé ni nouvel essai à utiliser. Le pilote hors ligne ci-dessous reste distinct, sans état courant.
- Le [dernier candidat DEV M05 au point de reprise](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7711648176) améliore la présentation des preuves documentaires ; les huit tests natifs restent NON_EXECUTED. Une preuve affichée n'est pas une authentification du blob, une lecture OWNER attestée ou un verdict métier. Construction native autorisée, recette réelle et admission du lecteur restent distinctes.
- Suite : revue des modifications exactes, construction isolée par une voie admise, huit scénarios natifs, puis recette privée distinctement admise. Aucune action demandée pour rejouer l'essai 02. Les critères R01–R20/C01–C23, INT01–INT07 et les limites F21/F22 restent inchangés.

Cette mise à jour réconcilie le guide d'usage et les reçus datés ; elle ne remplace ni ETAT.md ni le point de reprise M05. Les paragraphes historiques du 13 décembre ci-dessous ne décrivent pas une session active.

## Disponible maintenant — pilote progressif (13 décembre 2026)

La description prévisionnelle et les verdicts de départ ci-dessous sont historiques ; [ETAT.md](../../ETAT.md) reste l'état opérationnel actuel. Le [reçu M05](../../evidence/lot-09/m05-l09a-pilot-20261213/RECEIPT.md) et le [commit d'intégration](https://github.com/fahimahmedb/JARVIS/commit/1f2c3e1842a3dd9adfffc95ce0e82381d212f99f) démontrent la consultation locale L09A sur fixtures et la remise d'une capture hors ligne. Les critères du contrat R01–R20/C01–C23 sont inchangés.

| Fonction | Disponibilité |
|---|---|
| Ouvrir la [démonstration HTML](../../evidence/lot-09/m05-l09a-pilot-20261213/pilot-offline.html) | Utilisable hors ligne ; télécharger/ouvrir le fichier local avec un lecteur HTML compatible. Capture réelle de 2 projets synthétiques, 4 tâches vérifiées et 4 reçus ; aucun état actualisé ni action. Affichage sur iPhone réel non testé. |
| Consultation dynamique locale L09A | Fonctionnelle dans scratch isolé, intégrée à main ; HTML et JSON en lecture seule sur loopback, durée bornée, fixtures uniquement. Pas un service mobile disponible en permanence. |
| Consultation authentifiée iPhone, depuis réseau distinct | Non disponible ; dépend du renderer/runtime admis, de l'authentification effective et du canal privé. |
| Objectifs, chat stratégique, STOP/reprise à distance | Non disponibles. La consultation du STOP enregistré ne constitue pas un contrôle d'arrêt ni une preuve de quiescence. |
| Notifications et voix | PARK. |

La capture hors ligne est un livrable consultable dans le dépôt privé, pas GitHub Pages et pas une nouvelle interface d'exécution. Fichier exact 3711 octets, SHA256 63e7ad5295c25e6a233e5b79582c559203c245924d72ad7ea1a7430e4f65a392. Les dates, états et reçus sont ceux de la capture, jamais ceux d'un service présent. Aucun secret ni donnée réelle.

### Reproduire le pilote local (développement uniquement)
Dans une copie de développement isolée et autorisée du dépôt (jamais sur l'environnement Quant ou le runtime normal), utiliser Python et Git déjà présents. Le workspace doit être neuf et synthétique. Commandes correspondant au chemin testé :

```bash
NAME=$(python tools/create_demo_workspace.py)
python -m jarvis.pilot --workspace "$NAME" init
python -m jarvis.pilot --workspace "$NAME" run --interval 0.1 --batch 1 --max-wakes 6
python -m jarvis.pilot --workspace "$NAME" stop
python -m jarvis.dashboard --workspace "$NAME" --port 0 --duration 60
```

Ouvrir uniquement l'URL 127.0.0.1 annoncée dans l'environnement local autorisé. Le processus s'arrête à la limite prévue ; aucun daemon persistant, exposition réseau, modèle IA ou commande depuis la page. L'essai de capture a utilisé une durée de 3 secondes. Aucun lancement du pilote historique comme service permanent ni déploiement Mac/Oracle implicite. Ne pas rediriger le port via tunnel privé : L09A ne fournit pas d'authentification applicative. Le prochain pilote distant devra prouver ses protections propres, sans attendre la recette globale JARVIS.


## 1. Mon centre de commandement
Après qualification, ouvrir une webapp privée sur iPhone, m'authentifier et consulter les projets que j'ai admis. Le téléphone sert de client ; le moteur tourne sur Oracle sans ChatGPT, Codex ni Desktop Commander ouverts. Une déconnexion n'arrête pas un travail admis. M05 n'est pas en lui-même la preuve d'autonomie M03, ni l'autorisation de travailler sur un projet réel M04/M06. Accès distant hors LAN prévu (Wi-Fi ou données mobiles), coût additionnel nul exigé, technologie exacte et coût effectif à vérifier.

## 2. Fonctions de pilotage du socle M05
| Usage OWNER | Ce que je pourrai faire si qualifié | Contrat M05 | Limite |
|---|---|---|---|
| Accéder à Jarvis | Ouvrir la webapp privée depuis l'iPhone, m'identifier | R01/R02, C01/C02/C10 | Ni port public ni accès anonyme ; transport et auth non qualifiés |
| Consulter la synthèse | Voir projets autorisés, objectif, priorité, état et dernière observation | R03, C03/C10 | Pas de pourcentage inventé ou faux LIVE ; multi-projets réels après M06 |
| Suivre un objectif | Lire tâches, étapes, responsables lorsque exposés par la source, prochaine action et obstacles | R03/R04, C03/C10 | État et preuves du runtime, pas nouvelle source d'autorité |
| Discuter / donner un objectif | Saisir une demande en français, préciser le projet et la portée, voir admission/refus et ID | R05/R08, C04 | Première recette synthétique ; qualité linguistique/agentique dépend de M02 ; pas de shell arbitraire |
| Prioriser | Lire les priorités ; demander un changement | R03/R05, C03/C04 | Mutation seulement si explicitement admise ; sinon refus/PARK |
| Contrôler les agents | Consulter missions, runs et résultats effectivement observables, identifier un blocage | R03/R04, C03 | Pas de garantie d'activité d'un agent sans observation ; délégation dépend de M02/M03/L07 |
| Vérifier les résultats | Consulter preuves, SHA, reçus, verdict et limites ; ouvrir références autorisées | R04, C03/C10 | Un DONE exige la preuve requise, pas une réponse IA |
| STOP projet | Arrêter le projet visé, garder les autres admissibles | R06/R08, C06 | Barrière persistante et quiescence constatée ; pas d'annulation rétroactive des effets |
| STOP global | Bloquer toute nouvelle exécution et constater l'arrêt | R06/R08, C05 | Confirmation de réception ≠ arrêt effectif ; état UNKNOWN si non observable |
| Reprendre | Reprise explicite du périmètre, après contrôle des droits et de l'état | R07/R08, C07/C08 | Ne lève ni un BLOCK, ni un quota, ni le STOP indépendant d'un projet ; pas de bootstrap implicite |
| Fermer/revenir | Verrouiller le téléphone, quitter la page, reprendre la consultation plus tard | R09, C07/C09/C10 | Pas de fausse présence, pas de rejeu automatique de commandes ni de travail différé caché |
| Révoquer l'accès mobile | En cas de perte du téléphone, retirer ses droits via moyen OWNER indépendant admis | R02/R10, C02/C11 | Moyen exact non choisi ; révocation maintenue après restauration |
| Confidentialité/coût | Accès privé, preuves minimisées et désactivation de l'accès mobile réversible | R10, C11 | Coût additionnel 0 à démontrer ; aucune dépense ou permission implicite |

## 3. Écrans logiques proposés (pas maquette imposée)
1. Accès privé / identité.
2. Accueil : projets admis, objectifs, états, blocages, fraîcheur, STOP global.
3. Détail projet : tâches, résultats, preuves, prochaine action, STOP projet.
4. Saisie d'objectif : texte, projet, portée, admission/refus ; contrôle de priorité si admis.
5. Contrôle : confirmation de portée, reçu corrélable, suivi de l'effet et reprise.
Réutiliser la webapp native si qualifiée. Pas de nouvelle file, mémoire, service, architecture UI ou registre. Une vue agents/ressources est une proposition de présentation des observations réellement disponibles, pas une capacité supplémentaire démontrée. Ajouter éventuellement un raccourci iOS à l'écran d'accueil : confort proposé, compatibilité à tester, non requis.

## 4. Capacités que je pourrai demander à Jarvis, après qualification des lots correspondants
Ces fonctions sont celles du catalogue F01–F30 ; l'interface mobile n'accorde ni droits ni outils. Une demande en français ne contourne jamais l'admission. Toutes les lignes ci-dessous sont conditionnelles, pas des promesses de disponibilité au passage de M05.
| Famille | Exemples de demandes | Dépendances |
|---|---|---|
| Coordination | « Lis le mandat, reprends la première tâche utile, répartis les travaux, vérifie les preuves. » | F01–F03, F16, M02–M04, L04/L05/L07 |
| Recherche | « Cherche les sources publiques, compare les résultats, donne les citations et les limites. » | F06/F07 ; F08/F09 navigateur/crawl conditionnels, L06/L11 |
| Documents | « Analyse ce PDF, synthétise-le, prépare un rapport ou un tableau. » | F10/F11/F12 ; outils optionnels, confidentialité et recette par format |
| Code/Git | « Inspecte le HEAD, propose le correctif minimal, exécute les tests admis, rends le SHA. » | F13/F14, M04/L06/L08/L11 ; PR/écriture distinctement autorisées |
| Mémoire | « Retrouve la décision canonique et reprends sans recommencer. » | F01/F16, F17 optionnel ; L04/L10 |
| Veille | « Surveille cette publication ou source et signale un changement utile. » | F18/F19/F27 ; périodicité, règles site, coût/alertes à qualifier |
| Intégrations métiers | « Consulte le document ou calendrier autorisé et réconcilie le suivi. » | F15/F28, L08/L11, droit effectif par service |
| Exploitation et amélioration | « Montre les incidents, la reprise et les résultats des améliorations validées. » | F23–F26/F29/F30, M03/M06 ; pas d'auto-changement des règles |
| Modèles | Utiliser le couple retenu et les capacités effectivement démontrées | F04/F05, M02 ; API distantes facultatives, aucune donnée privée ni fallback payant non admis |

## 5. Exemples adaptés à mes projets (illustratifs, pas admissions)
- JARVIS : « Où en sont les six jalons ? Qu'est-ce qui est réellement exécuté ? » Premier projet réel lecture seule prévu par M04. Aucun changement de permission, de protection, de modèle ou de service par simple demande.
- Quant-Trade : « Réconcilie les preuves GitHub de la recherche sur l'or, identifie la prochaine expérience admissible, explique les inconnues. » Après admission M06 et droits projet ; analyse/recherche seulement dans cette illustration, aucun ordre, achat, vente ou mouvement de fonds.
- Relais 27 : « Lis la roadmap, identifie les lots bloqués et prépare les tâches de chaque rôle. » Après admission M06 ; Roblox Studio/Play et publication exigent poste compatible, connecteur/droits spécifiques et preuve réelle. Oracle n'est pas un substitut à Roblox Studio.
- Embauche : « Identifie les offres BA/MOA répondant au mandat, déduplique et prépare une shortlist. » Après admission M06, outils de recherche et données personnelles autorisés ; aucun envoi de candidature, mail, modification de registre ou contact externe implicite.
- Formations BA : « Reprends le suivi canonique et propose un exercice adapté à mon dernier diagnostic. » Après admission M06 et autorité données ; oral/voix optionnels, pas de coaching vocal garanti.
- Nouveaux projets : admission explicite, identité canonique, rôles, périmètre, droits, ressources et recette. M06 doit prouver l'isolation et l'équité avant extension.

## 6. Options distinctes
| Option | Usage | Condition |
|---|---|---|
| Alertes iOS (F21) | Recevoir par exemple fin d'objectif ou blocage utile hors page ouverte | R11/C12, réception réelle, déduplication, aucune donnée sensible sur écran verrouillé, coût/relai admis ; PARK |
| Dictée et voix FR (F22) | Dicter une demande et entendre la réponse | R12/C13, consentement, correction texte avant action, ressources/licences/latence, aucun micro permanent ; PARK |
| Raccourci iOS | Accéder plus vite à la webapp | Proposition de confort, non obligatoire, à tester sur iPhone |
| Téléchargement/consultation de livrables | Récupérer un rapport ou fichier généré | Dépend des outils documentaires et d'un canal de remise privé admis ; téléchargement mobile non spécifié comme capacité native prouvée |

## 7. Ce que Jarvis ne doit jamais prétendre
- LIVE si seule une ancienne observation ou un heartbeat existe ; afficher l'âge et UNKNOWN si nécessaire.
- DONE sur simple texte IA ou résultat sans preuve exigée.
- STOP effectif sur un accusé, une coupure réseau ou un arrêt de la webapp ; distinguer demande, barrière et quiescence.
- Une reprise ne répare pas une génération exécutable manquante, ne réactive pas un droit révoqué, ne rejoue pas un effet incertain et ne lève pas les autres STOP.
- Pas de contrôle serveur arbitraire depuis le chat, de droits auto-attribués, de dépense, de trading, d'envoi à tiers, ni de modification de projet réel implicite. Ne pas exposer publiquement le dashboard.

## 8. Recette et état au point de départ
Contrat BA : 12 exigences (R01–R12), 13 cas (C01–C13), C01–C11 socle, C12/C13 options. 0 cas M05 réel exécuté selon le reçu BA ; historique L09A 54/57 méthodes locales réussies, trois préparations /dev/null non terminées, HTTP du candidat et iPhone non qualifiés. Renderer, voie privée, authentification effective, autorité STOP/reprise, coût mobile et seuils temporels restent à prouver. Au HEAD canonique observé, témoin CLI Hermes réussi hors ligne et environnement applicatif 76/76 ; modèle agentique non qualifié, aucun service permanent démontré. Ce guide n'est pas une preuve runtime. La recette OWNER sur vrai iPhone doit démontrer l'accès distant, la consultation, l'envoi d'un objectif synthétique, STOP/reprise, la déconnexion/reconnexion et les refus. Les fonctions des autres lots doivent chacune avoir leur preuve distincte. Ne pas confondre 54/57 tests du candidat local avec un pourcentage de livraison mobile.

## 9. Références et passation
- [Contrat M05 exact](https://github.com/fahimahmedb/JARVIS/blob/32da9dec3a7af821dae1809c006e5b3986494162/docs/lot-09/05_M05_IPHONE_CONTRAT.md) et [reçu BA](https://github.com/fahimahmedb/JARVIS/blob/32da9dec3a7af821dae1809c006e5b3986494162/evidence/lot-09/BA_M05_PREPARATION_20261213.md) : 12 R / 13 C, mapping et limites.
- [Roadmap](https://github.com/fahimahmedb/JARVIS/blob/43f97df5a889857cc824bc3bbd287ad8209c1a9a/ROADMAP.md), [MANDAT](https://github.com/fahimahmedb/JARVIS/blob/43f97df5a889857cc824bc3bbd287ad8209c1a9a/MANDAT.md), [catalogue](https://github.com/fahimahmedb/JARVIS/blob/43f97df5a889857cc824bc3bbd287ad8209c1a9a/docs/oracle/reuse/CAPABILITES.md), [ETAT](https://github.com/fahimahmedb/JARVIS/blob/43f97df5a889857cc824bc3bbd287ad8209c1a9a/ETAT.md).
- [Revue indépendante L09A](https://github.com/fahimahmedb/JARVIS/blob/3dab46e85a82ce9c409040b9b38bb602de80be58/evidence/lot-09/reviewer-temporal-20261212/ASSEMBLY_REVIEW.md).
- [Témoin CLI Hermes](https://github.com/fahimahmedb/JARVIS/blob/f84685a68100b56032246d6fde8055e69ad497ec/evidence/oracle/reuse/COORD_M02_HERMES_NATIVE_WITNESS_20261213.md).
Périmètre unique : ce guide OWNER sur branche documentaire dédiée, aucune modification du contrat BA ou d'ETAT. Prochaine action : réception par Coordinateur, actualiser les usages seulement si les preuves de qualification ou un besoin OWNER changent. Challenge documentaire : un chat ouvert ne prouve pas l'autonomie, un tunnel n'est pas l'authentification, fermer la page n'est pas STOP, un accès mobile n'autorise pas les outils, un ancien snapshot ne rétablit pas des droits. Ces limites sont intégrées. Aucun test de produit exécuté par cet auteur.

## Complément OWNER — pilotage stratégique (prévisionnel, non disponible)
Le contrat M05 versionné comprend désormais R13–R20 et C14–C23 en complément du socle : formulation naturelle d'objectifs complexes, comparaison des stratégies, challenge d'une décision, revue indépendante, suivi de missions longues après déconnexion, consultation des compétences qualifiées par domaine et événements utiles. En pratique : afficher recommandation et alternatives, conséquences, preuves, désaccords, incertitudes et décision attendue ; détails à la demande. JARVIS ne demande une intervention que si utile ou obligatoire. Les niveaux affichés proviennent du référentiel M02 et des preuves M04/M06, jamais du nombre d'agents. Toute commande est conditionnée aux permissions ; STOP/reprise restent contrôlés, alertes iOS F21 et voix F22 séparées. Aucun usage stratégique iPhone confirmé ; le témoin limité de consultation Safari du 14 décembre est distingué ci-dessus. Source du delta BA antérieur : commit 51d2c1cf5100dbd3d5f97605ee07e49e9de4398a.

### Lire un arbitrage (exemples fictifs, après admission seulement)

- **Décision attendue et recommandation :** si la décision primaire demande mon arbitrage, une clarification ou une nouvelle observation, un classement complémentaire des seules options déjà visibles et autorisées ne la remplace pas. Une option bien classée peut rester non exécutable. Exemple : « avis humain requis avant une décision irréversible ; une autre option paraît préférable dans le périmètre comparé ». Ce n'est pas un ordre transmis ni une autorisation de chercher des options masquées.
- **Échéance et coût :** respecter une enveloppe totale ne prouve pas que chaque action terminera à temps ; distinguer échéance connue, faisabilité démontrée et UNKNOWN. Une estimation de coût normalisée et hypothétique n'est ni une facture ni du temps humain mesuré ; si l'avis dépend de l'hypothèse de coût, le présenter comme conditionnel et sa robustesse comme UNKNOWN. Une borne conservatrice ne prouve pas l'optimum.
- **Gain observé ou supposé :** distinguer un calcul contrefactuel d'une comparaison de résultats réellement observés. Ne pas présenter un repli supposé équivalent comme un gain mesuré, ni une recommandation comme un résultat exécuté.

Ces précisions illustrent R14/R15/R19 et les parcours existants C15/C22 ; elles ne modifient ni leurs critères ni les autorisations. Références DEV sur fixtures : [décision primaire et comparaison](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7732693440), [échéances](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7732783462), [sensibilité au coût](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7732860600), [borne de coût conditionnel](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7733067641), [contre-factuel et observation](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7732741757). Ces travaux ne démontrent ni la disponibilité de la fonction sur iPhone, ni l'admission d'une action, ni un gain réel. Aucun test de recette mobile exécuté pour ce complément.
