# M02 — TI08/T11 : décision de consommation de l'identité acteur
16 décembre 2026. DECISION_M02_ACCEPT_M06_ACTOR_IDENTITY_PRECONDITION / NO_CHANGE_REQUIRED_TO_PERSON_TIME_UNION / UNKNOWN_REAL_HUMAN_EFFORT / PARK_M03_CONSUMER_ADOPTION.

## Reprise
Main ac0f098d81e931ec647296857dd318aac7a87965 et ETAT b90ba54543e43a473ffb9950f8fc3514ed8bbd03 ; MANDAT 7e70cc8ad2c11bf31135ba49f27c8f24862b2224, AGENTS cc8adf9ab5ba620f242f64898aee50464778d1fc, stratégie TI08 c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0 lus. GitHub pull/push déclaré ; aucune autorité runtime déduite. Recherche actor-alias, actor-identity, actor-binding, actor-provenance, human-identity et t11-identity : reçu M06 seul, pas de branche M02/M03 de correction identifiée à l'instant de recherche. Ancien fil physique UNKNOWN ; nouveau reçu isolé, aucun fichier d'autrui modifié.

Sources relues au commit exact : M02 54b2af3e26177f92596254eaf8e2c307b68b2f7f (reçu 8bd368cffafbda6688eb36ef3384caa9d5dbd08f), M02 frontière partielle 58ff33ac76c1a0bcd3028f71388bdf4748779708 ; M06 c3e74c18663aecab23f3603871ca273be497536e (reçu afbeeb0d481f46d4a1f35158d72629513117f168, pins a890ab3022542fa7523c8d4e25e487d686613771, witness 0a9b72041de63113f3dcbf4a0547209711101e3b, terminal c4fc434b068a1ad777ef404791c72844ca7aa5ed). Le code extrait les primitives du témoin M03, et le terminal producteur annonce exit0, 120s vs 240s, frontière [A,D] vs [D]. Concordance du reçu, script, pins et terminal lue ; aucun test producteur rejoué, aucun hash d'exécution ou horodatage attesté indépendamment.

## Décision de consommation M02
Le finding M06 est accepté dans son périmètre : la condition déjà exigée dans 54b2af3... (« identité des acteurs et leur complétude fiables ») est matérielle. Une chaîne non vide ou son égalité textuelle ne prouve pas une identité. Le challenge concerne les hypothèses du calcul, pas une erreur dans l'union mathématique et pas une observation réelle.
Pour la qualification prospective TI08 et la consommation M06/I7.h :
- Lier chaque intervalle de travail humain, y compris correction tardive, à l'identité stable de la personne dans le scope de mesure. Le lien doit provenir d'une source de confiance admise et versionnée, pas d'un alias choisi par le candidat. Réutiliser le contrat de mesure et les preuves existants, sans nouveau registre d'identité ni collecte d'identité personnelle non nécessaire.
- Deux alias prouvés de la même personne sont réunis avant l'union des intervalles. Deux personnes distinctes gardent des unions séparées, même si leurs noms affichés, rôles ou chaînes normalisées coïncident. Aucun lower(), règle heuristique ou égalité de noms ne peut remplacer la preuve. Challenge logique : une normalisation qui corrige le cas de deux alias peut sous-compter deux personnes distinctes portant des libellés visuellement équivalents.
- Si l'identité ou le rattachement de l'intervalle est inconnu, la métrique de temps-personne de l'arm concerné reste UNKNOWN (motif identité non établie, sans imposer de nouvel enum). Conserver le suivi des assignations, la preuve brute autorisée et les axes indépendamment établis. Ne pas imputer zéro, retirer silencieusement les intervalles ambigus, ou déclarer la frontière des bras mesurés comme la frontière complète. Une violation critique établie reste non compensable.
- Identité correcte n'établit ni couverture/complétude des catégories, ni validité des timestamps, ni absence de rework omis, ni comparabilité de l'effort entre bras. Ces prérequis, le budget complet et la politique d'échéance TI08 existante restent inchangés.

## Acceptation future à charge du propriétaire M03, PREVUE / NON_EXECUTED ici
1. Alias distincts attestés pour la même personne et intervalles [0,120] simultanés : 120s.
2. Deux personnes attestées distinctes portant un même nom d'affichage, mêmes intervalles : 240s.
3. Identité/liaison non attestée : UNKNOWN pour effort, sans retrait de l'assignation ni conclusion de dominance globale.
4. Identité attestée mais rework requis manquant : UNKNOWN pour effort total (garde de complétude indépendante).
5. Veto critique indépendamment authentifié : demeure éliminatoire.
Ces cas précisent le futur oracle consommateur ; ils ne changent aucun critère ou format produit. L'arithmétique M03 existante est réutilisable après préconditions. Aucun second moteur d'échéance ni scoreur. M03 reste auteur du comparateur ; M06 consomme la future preuve, pas un nouveau contrôle de ce reçu. Pas de nouvelle vérification locale sans delta matériel.

## Limites
Relecture de preuves M06 et décision de consommation uniquement, aucun nouveau test exécuté par ce lot. Identité/temps humain réels UNKNOWN, comparateur et métriques PARK, N4/N5 BLOCK. C2 STOP/NON_EXECUTED ; C1 BLOCK. Aucun lot refusé ou masqué, modèle, runtime, corpus réel, Oracle, Quant, projet réel, droit, service, coût, main, ETAT, PR, fusion ou activation touché. Aucun APPROVE par identité distincte revendiqué.
