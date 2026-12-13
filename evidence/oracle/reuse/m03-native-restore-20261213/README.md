# M03 — Pilote opérateur : comparaison de restauration

**Disponible :** comparateur local en lecture seule de deux snapshots SQLite séparés et quiescents, uniquement fixtures synthétiques admises. Aucun service, modèle, réseau, compte, dépendance tierce ou accès Quant nécessaire. Python 3.11+ visé, 3.13.5 effectivement testé. Démonstration : scripts et fixtures dans ce même dossier. Ce n'est pas JARVIS autonome ni un service iPhone.

## Essayer immédiatement

Depuis ce dossier :

```sh
python3 -B pilot_demo.py
```

Trois cas jetables, sans argument ni fichier réel : transfert propre (exit 0, CLEAR_COMPARISON_ONLY), ancienne exécution interrompue (exit 2, BLOCK et ID à réconcilier), pièce jointe modifiée de même taille (exit 2, BLOCK). Le programme de démo sort 0 si les trois résultats attendus sont observés. Dans tous les cas resume_authorized=false. Sortie exécutée : [PILOT-demo.log](PILOT-demo.log).

## Comparer des fixtures préparées par l'opérateur

```sh
python3 -B restore_preflight.py source.db restored.db --source-attachments /chemin/absolu/source-files --restored-attachments /chemin/absolu/restored-files
```

Les racines doivent correspondre aux chemins canoniques enregistrés dans chaque DB. Aucun lancement sur une DB active ou un projet réel. Le contrôle compare les identités et certains champs contractuels de tâches/runs, liens, commentaires, métadonnées et octets de pièces jointes, absence des claims ciblés et des abonnements importés. Un résultat CLEAR_COMPARISON_ONLY est une comparaison positive limitée, jamais une autorisation de reprendre ni une certification complète. Le programme ne fournit pas la quiescence, la politique STOP, les preuves d'effets externes, la protection OS ni une garantie contre des writers concurrents.

## Appui communautaire — protection des contrats, worktrees et preuves

Quatre lacunes reproduites (13/17 avant correction, puis 17/17). Le comparateur vérifie désormais également les contrats de clôture et budgets par tâche, les chemins de workspace/branche remis à zéro, les événements originaux et événements d'import attendus, et exige réconciliation d'une tâche non terminale dont le compteur d'échecs est remis à zéro. Un résultat positif reste limité à la comparaison, jamais à l'autorisation de reprendre. Les fixtures doivent inclure les champs natifs épinglés et événements, sinon refus. [RED](RED-community.log) / [GREEN](GREEN-community.log) / [démo](PILOT-community.log). Référence [REUSE.md @ a1e2763](https://github.com/fahimahmedb/JARVIS/blob/a1e2763b5ccc102825c7e934fe3c6c52cdbcc7e0/docs/oracle/reuse/REUSE.md#appui-communautaire-ciblé--2026-12-13-m01m06), sources primaires Hermes au pin 750c82d8c6ea29fe0d431cd71d4baef86692eb64 (kanban_db.py, kanban_db_connect.py, kanban_transfer.py). La relocation aval reste reproduite en fixture SQL ; pas de qualification native.

## Preuves et limites

Historique : 13/13 tests SQLite sur fixtures : [GREEN-attachment.log](GREEN-attachment.log), dont 8 précédents ; [GREEN-local.log](GREEN-local.log). Ancien comparateur : blob 80653df61f35b492772ded997d9319ddb5e1b7c5. Version actuelle : 2be496dd413c677ced6d882f6deb60034e359b8e, 17/17 sur fixtures (dont 13 précédents), démo 3/3 après correction. Extrait upstream exact _snapshot_db/_scrub_local_state : Hermes 750c82d8c6ea29fe0d431cd71d4baef86692eb64, kanban_transfer.py L62–105 ; [licence et notice upstream](../../../../deploy/hermes/upstream-reference/LICENSE). Les règles de relocation aval sont reproduites sur fixture ; import Hermes complet non exécuté dans ce pilote. Aucune revue indépendante revendiquée.

**Expérimental :** essai complet de restauration native Oracle, avec candidat sur [branche M03](https://github.com/fahimahmedb/JARVIS/blob/34bb0b7f78b55efd688fa67999ff549b8d8e607f/evidence/oracle/reuse/m03-native-restore-20261213/restore-dev.sh), non intégré à ce pilote et non lancé par ces scripts. Au contrôle Oracle PID 825853, préparation M02 825678/825689 et processus dédié 825843 présents : aucun essai concurrent.

**Non disponible :** reprise automatique des effets, STOP global/projet opérationnel, exécution continue sans chat, service permanent, interface iPhone, projets réels et niveau senior démontré. Les objectifs H01–H06 et INT01–INT07 restent inchangés. Aucun coût additionnel engagé.


## Raccord M03/M06 — vérification du delta

Le driver M06 `tools/m06_f24_m03_handoff_dev.py` (692f30762c6a2ac4b95b1e42e3b7e8b44072592d) et l'enveloppe chiffrée `tools/m06_f24_encrypted_dev.py` (4b9bd44cb5cb9ea4a5d20a313e3411355ae76310) ont été réutilisés **sans modification**, avec le comparateur M03 renforcé et les fixtures correspondantes ; cinq blobs vérifiés avant exécution. Conteneur local Python 3.13.5, GnuPG 2.4.7 déjà installé, commande `python -B m06_f24_m03_handoff_dev.py` dans scratch réunissant les cinq fichiers. Exit0, [journal exact 4/4](M03-M06-community.log) : nominal, interruption, pièce manquante, altération après déchiffrement ; nettoyage GPG 4/4. Réception du [reçu M06 Oracle antérieur](../../../m06/F24_M03_HANDOFF_DEV_20261213.md) (4/4 ancien comparateur) sans le recompter. Ce test du delta est local et synthétique : ni import Hermes complet, ni autorisation de reprise, ni sélection du moteur de sauvegarde de production.

Candidat natif Oracle corrigé sur [PR #4](https://github.com/fahimahmedb/JARVIS/pull/4), commit b2fed67684f39f84e60650b6020c4840e69d8cc2, blob 42fdb4413c7d77c5350e72ef888de20857b5d913 ; il embarque exactement le comparateur renforcé. RED API PID827046/exit41 et garde concurrence PID827158/exit42 archivés sur cette branche. Dernier contrôle PID827641 : préparations M02 827618/827627, UID994 ponctuellement vide ; pas de concurrence ni contournement. Le candidat combiné reste non exécuté.

## Raccord M02 — recommandation synthétique après comparaison

[Six scénarios exécutés](M02-M03-pilot.log) sur Mac Python 3.13.7, PID25223, exit0, réemploi des cinq blobs exacts (M03 comparateur, fixture et extrait natif ; M02 référence et adaptateur). Un board interrompu ou altéré ne fournit pas la preuve synthétique attendue par la référence, même si sa priorité déclarée est supérieure. Si les deux candidats sont bloqués, la référence donne PARK. Les permissions ne sont que des valeurs déclarées dans la fixture. `execution_authorized=false` et `promotion=false` dans les six cas. Aucun nouveau moteur de décision ou dispatcher, pas d'inférence, aucune preuve d'autorité réelle.

Pour reproduire depuis la racine d'un checkout de JARVIS avec Python >=3.11 :

```sh
PYTHONPATH="$PWD/tools" python3 -B evidence/oracle/reuse/m03-native-restore-20261213/test_m02_m03_pilot.py
```

Le run attesté a utilisé les mêmes cinq fichiers dans un scratch temporaire puis les a supprimés. Ce mode de reproduction dans le checkout n'a pas été exécuté séparément. La décision OWNER du 13 décembre 2026 16:51 CET réserve Oracle à JARVIS ; M01/M02 coordonnent seuls la transition matérielle. Ce pilote hors Oracle ne prouve pas sa libération effective ; l'essai natif M03 conserve sa garde de concurrence.

## Restauration native réellement exécutée sur Oracle

PID833025, invocation f57049406c584fb287ea1fd9e35cfcf6, exit0/37,75s. [Journal réel](ORACLE-NATIVE-GREEN.log). Candidat exact [restore-dev.sh](https://github.com/fahimahmedb/JARVIS/blob/b2fed67684f39f84e60650b6020c4840e69d8cc2/evidence/oracle/reuse/m03-native-restore-20261213/restore-dev.sh) blob42fdb4413c7d77c5350e72ef888de20857b5d913, modèle absent, source/PM/app déjà préparés. Export/import natifs non activés, 4 cartes, 2 runs, lien/commentaire/preuve, comparateur renforcé raccordé et altération détectée. Le run interrompu devient ready ; le comparateur exige réconciliation, aucune reprise autorisée. Nettoyage unité et scratch PASS. Ce résultat remplace le statut « candidat non exécuté » historique, pas les preuves RED. H06/STOP/reprise/absence de double effet et autonomie permanente restent à qualifier.

## Quarantaine et fencing natifs — témoin Oracle

PID833432, invocation949fe0abf3c84937a896fc8ba70d0908, exit0/22,02s. [Commande exécutée](native-fence-dev.sh), [fixture](native_fence_fixture.py), [journal](ORACLE-FENCE-GREEN.log). Le même runtime natif teste ici une carte restaurée interrompue avec effet synthétique connu et une carte sans effet. Quarantaine sticky, claims refusés, dépendance préservée, ancien run et double clôture refusés ; run2→6 après réconciliation explicite de fixture. Effet synthétique non rejoué. Contre-exemple observé : la voie manuelle complete_task sans run id peut clôturer une carte bloquée. Le succès du témoin ne confère donc aucune autorité de reprise ; il faut fermer les chemins d'appel non liés au run et prouver STOP indépendamment du modèle. Enveloppe inchangée, pas de service ni modèle, scratch nettoyé.

## Garde de clôture — composant natif hors Oracle

[Fixture](native_worker_guard_component.py) et [transcription](NATIVE-WORKER-GUARD-COMPONENT.log), Mac PID26489. Pins Hermes exacts des outils Kanban et du module de délégation, 9/9 assertions observées, process finished mais exit numérique non récupéré. Réemploi de la garde native : cinq refus d'appels worker hors scope, binding nominal, restauration de contexte, et deux voies non liées à un run autorisées au niveau de la garde seule. Ce résultat AST n'est pas un test end-to-end du handler ou de l'autorité OS. La clôture manuelle et l'accès orchestrateur doivent rester derrière la frontière d'autorité ; ne pas créer un second dispatcher. Aucun modèle, réseau, nouvelle permission ou coût.

## STOP natif : signal durable et contrôle OS distincts

[Témoin Linux local](native_estop_os_witness.py), [journal](ESTOP-linux-dev.log), exit0. Module exact `agent/estop.py` au pin Hermes 750c82d8c6ea29fe0d431cd71d4baef86692eb64, blob 5179ae257d166ec48d94a2d5334fa4ec3618f7a3, résolution home/racine et traduction adaptées au scratch. Trois contre-exemples observés : sentinelle modifiable par même UID, pause n'arrête pas l'existant, acquittement de reprise partielle malgré signal global restant. Contrôleur UID0, worker nobody UID65534, racine fleet root-owned 0755 et fichier 0644 : refus de suppression/écrasement, pause visible dans deux processus frais, arrêt du seul groupe fixture et disparition des deux PID, reprise explicite après quiescence. Ne pas exécuter ce témoin sur un hôte réel ou avec une source non vérifiée. Le test ne remplace ni cgroup/STOP Oracle, ni vérification du vrai dispatcher, ni contrôle de claim/reçu. Pas de nouvelle file ou autorité de workflow.

## Admission native : politique liée au claim

[Fixture](native_admission_policy_witness.py), [journal](NATIVE-ADMISSION-POLICY.log), Mac PID27989 exit0. Le module gateway/session_kanban exact construit la politique à partir d'une vraie SQLite utilisant SCHEMA_SQL et Task natifs (AST ciblé, trois sources épinglées au pin Hermes), avec adaptateurs déclarés pour identité/profil/chemin/contexte et construction de politique. 12 refus avant le constructeur et 3 constructions acceptées, contrat review/skills/budget conservé, DB inchangée. Un appelant déclaré native_owner peut indiquer une autre DB compatible : l'origine contrôlée du tuple board/db/run/claim est indispensable, et non une simple valeur fournie par le modèle. Aucun lancement de session/worker, registre, modèle ni autorité effective démontrés. Ce résultat n'est pas une promotion.

## Candidat de raccord natif complet du handler (non exécuté)

[Commande](native-handler-registry-dev.sh), [fixture](native_handler_registry_fixture.py), [compilation](NATIVE-HANDLER-COMPILE.log). Réemploi exact de l'enveloppe Oracle du témoin de fencing : seul APP_SCRIPT change, fixture embarquée identique. Mac PID28069, compilation shell/Python complète exit0. Essai prévu sur runtime natif épinglé, sans modèle ni réseau : policy → bind → registry → DB, refus avant/après révocation et clôture unique. Actor et révocation sont synthétiques, aucune autorité réelle prétendue. **Ne pas confondre compilation avec exécution.** Le créneau M02 reste prioritaire ; lancer seulement après disponibilité/admission effective, en conservant toutes les gardes. Ne jamais exécuter sur un autre hôte ni modifier le runtime déployé.

## Déport parallèle borné — DEV local, reprise 13 décembre 2026

Reprise main ada9e70eb0c5667ad02f05d4b445f94efd9d6c1b, ETAT blob 8a86af048d39bd94414b5ce3d1dfda5c2af7b58b ; PR #17/#18/#19 confirmées fusionnées, reçus transport 3cb75faec87f73729e7d3a56022f178388bca48b et registre 5e1d50e43448b41a93e58ebb423c7193194d9213 relus. Appareils ARM et Mac visibles ; liste sessions vide sur les deux. ARM PID836404, préflight lecture seule terminé : aucune ligne pgrep préparation M02/M03, ps UID994 ou unité M02/M03 listée, MemAvailable 11375412 kB ; pas de verrou atomique, candidat M02 3ae75f44fffb669393253b4eebd1022dc8add0f3 prioritaire. Aucun lancement ARM/Mac/AMD de calcul, aucun rejeu SSH, aucune déconnexion provoquée. Le bloc historique de confiance est supersédé uniquement pour la commande fixe admise 2/2, pas pour l'enveloppe Hermes.

Constat code : le pilote acquis restricted_receipt_dev.py blob 6f5f4eb7c2cafcaaf1d2092b006018264496cefc boucle séquentiellement, capture stdout/stderr avant de contrôler la taille. [Candidat](restricted_parallel_dev.py) blob 442fba8b0148d7b4e01ac8d595ade1e3e91d3c0d, réemploi du code exact épinglé, des deux cibles, commande, garde identité, configuration effective et validateur de reçu existants. Vérifie les deux configurations avant lancement, deux appels indépendants bornés, limite 8192 octets par flux (32768 octets de payload pour quatre buffers au maximum, hors overhead), ordre de sortie stable, aucun résultat publié si l'un échoue, aucun retry, aucun nouveau scheduler. Ancien témoin inchangé. Le nettoyage du client local ne prouve pas l'arrêt distant ; le reçu ne lie toujours pas un effet à un run/claim et ne permet pas de clôture.

[Tests](test_restricted_parallel_dev.py) blob 6fa8e17c5dda28287056ecfe76b5fd31c001358b, [journal brut](PARALLEL-CAPTURE-LOCAL.log) blob 7bdc1a210338500c375578fa3e46b2c71ae70632 : Linux conteneur Chat classique, Python 3.13.5, 10/10 exit0, durée suite 10.562s. Deux processus locaux se constatent mutuellement démarrés avant de terminer ; refus débordement stdout/stderr, UTF-8 invalide, cible dupliquée, délai et résultat invalide ; pas de retry, limite exacte et deux pipes pleins acceptés. Validateur fixture seulement, aucun appel de live() ou SSH. Attente simulée : série 3.008145s / parallèle 1.957329s (gain mur 34.93%, ratio 1.54x), CPU enfants 3.253715s / 3.716773s, mesure non répétée, pas de gain CPU démontré, ni énergie ni débit AMD mesurés. Intervention OWNER 0 sur ce lot, budget additionnel engagé 0. PASS_SCOPE_M03_LOCAL_PARALLEL_CAPTURE_DEV_ONLY. NON_EXECUTED_RUNTIME sur ARM/AMD ; pas de preuve STOP distribué, H24 ou admission réelle. Revue indépendante UNKNOWN.

Prochain geste : exécuter d'abord le candidat natif handler/registry d3fd667d9409c6a8bb4f84c83673feb364690a13 après libération effective M02 (pas de rejeu des PASS), puis raccord autorité/STOP/cgroup et transport restreint dans topologie admise. Éprouver le candidat parallèle sur la commande exacte uniquement si autorisé et utile, mesurer par lot end-to-end durée, CPU/RSS, qualité, erreurs et interventions, aucun retry ambigu ; ensuite continuité sans Mac, sous admission. Ne jamais rejouer le test de déconnexion refusé ni élargir la clé. Pas de modification ETAT ni des autres jalons.

### Composition avec le validateur historique exact — lot indépendant suivant

[Test](test_restricted_parallel_integration_dev.py) blob 75568637b05c82f663299d67af10370c76440857, [journal brut](PARALLEL-INTEGRATION-LOCAL.log) blob d1aa285e1e648f211f4d3b76731025caf66e0c8e. Linux conteneur Chat classique, Python 3.13.5, 6/6 assertions de composition exit0. Le candidat 442fba8b0148d7b4e01ac8d595ade1e3e91d3c0d et le validateur historique 6f5f4eb7c2cafcaaf1d2092b006018264496cefc ont été rehashés localement avant utilisation (copie initiale non concordante, corrigée après comparaison des lignes avec le blob source). Deux enfants Python locaux émettent les JSON de fixture extraits du test historique ; la vraie fonction checked_report est appelée par le vrai two_reports. Deux rapports valides, ordre et autorité=false conservés ; l'un ou l'autre rapport autorité=true, doublon de clé et champ run_id ajouté font refuser le lot entier. Contre-exemple observé : un même reçu historique accepté deux fois comme comparaison uniquement, aucune autorité de reprise/exécution. CONFIRMATION de la limite déjà documentée, pas de nouveau mécanisme de preuve : la liaison fiable invocation/run/claim et la quiescence STOP restent dues. Ne jamais utiliser un reçu de comparaison comme preuve de nouveau run.

PASS_SCOPE_M03_LOCAL_EXACT_VALIDATOR_COMPOSITION_6_OF_6. Ni SSH, ni live(), ni Oracle, Mac ou AMD sollicités par ces deux essais locaux. Pas de nouvelle ressource, changement de droits, dépense engagée ou intervention OWNER. Candidat parallèle inchangé ; preuve ajoutée à la même PR #20, aucune intégration/promesse de déploiement. Prochain geste inchangé, domaine M02 réservé tant que le canon ne montre pas de libération effective.
