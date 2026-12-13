# M03 — raccord SSH natif restreint et liaison du board — DEV 2026-12-13

Reprise main 12afd43afd0a5c9fa04d44590a6214a2cde281e8, ETAT 3c1a46da4dd5ac9a556a08a862135d996a0d7145, branche architecte 55d35a96da4adf099798b592f81021979e121e7f. Reçu liaison dédiée 3cb75faec87f73729e7d3a56022f178388bca48b relu ; admission OWNER identités SSH minimales et essais sur quatre machines préservée. Mandat 35bc114d3f9a5f01dda3ac214353ab773109289d, AGENTS 00c4fa2fdc99781629b9a4ad7b0244f639c7aa35. Main avant ce reçu cf4509b70dac482c36caee58d092693c972a9e9d. Aucun rejeu des contrôles de création de compte, clés, trust, restauration native ou garde worker déjà acquis.

## Lot 1 — réemploi transport exact et validation du reçu

Hermes 750c82d8c6ea29fe0d431cd71d4baef86692eb64, terminal_backends/ssh.py 63a79dd164bc4489d7917fffcda5b35a59d155e5 ; _establish_connection L205-219 envoie une commande echo non admise par le runner restreint ; _run_bash L346-363 suppose un shell, cleanup L387-404 ne garantit pas la fin des effets distants. Conclusion statique : ne pas ouvrir un shell pour satisfaire le backend général. Réemploi de _build_ssh_command via témoin existant ssh_argv_dev.py blob 5eb6232bfc0bd30fc25c5f26d07ba22f38d9ac2b, options explicites et commande fixe. Pas d'initialisation SSHEnvironment, synchronisation, agent, mux ou transmission d'environnement ; ni nouveau scheduler, service, registre ou permission.

[Candidat exact](restricted_receipt_dev.py), commit a548c8a4740879a11ebfe35cba50144ce97494b1, blob 6f5f4eb7c2cafcaaf1d2092b006018264496cefc, SHA256 cd5245f216e8a0a2eb5a8a7cf867a858eb2c07b54bba2dade4c29d5b4fe112d4. Code et deux sources vérifiés au moment des essais. Un rapport positif doit être JSON sans clés dupliquées, structure exacte, UID/GID attendus, PID entier positif, nettoyage déclaré, autorité fausse, trois cas attendus avec empreinte recalculée (pas seulement annoncée). Retour limité à comparaison vérifiée, jamais permission de reprise ou clôture. Taille du rapport contrôlée après capture, pas une borne mémoire adversariale de la capture. Le reçu distant déterministe n'est pas une preuve cryptographique de rattachement à une tâche/run ni une attestation indépendante de nettoyage.

Mac PID26653, Python local, sortie terminal :
```
CANDIDATE_SHA256 cd5245f216e8a0a2eb5a8a7cf867a858eb2c07b54bba2dade4c29d5b4fe112d4
PASS_NOMINAL_REPORT
REFUSED nonzero
REFUSED stderr
REFUSED wrong_uid
REFUSED wrong_scope
REFUSED false_authority
REFUSED unclean
REFUSED bool_pid
REFUSED extra_field
REFUSED duplicate
REFUSED altered_case
REFUSED altered_digest
REFUSED oversize
REFUSED malformed
PASS_EFFECTIVE_SSH_CONFIG amd01
PASS_EFFECTIVE_SSH_CONFIG amd02
REFUSED target
REFUSED pin
PASS_SCOPE_M03_RESTRICTED_RECEIPT_COMPONENT_18_OF_18
SCRATCH_CLEANUP True
```
18 contrôles (1 nominal, 13 refus de rapports, 2 ssh -G sans réseau, 2 refus de cible/source). Le lanceur contrôle exit enfant avant cleanup ; connecteur process finished.

ARM PID833889 contrôle : aucun processus UID994 ni unité M02/M03 active, pgrep préparation M02 rc1. Garde répétée avant PID833899 (non atomique) ; exécution sous jarvis-qual 994/987, scratch temporaire, sources identiques, commande fixe uniquement via les clés et trust déjà admis ; aucun modèle, installation ou mutation d'autorisation. Sortie terminal :
```
CANDIDATE_SHA256 cd5245f216e8a0a2eb5a8a7cf867a858eb2c07b54bba2dade4c29d5b4fe112d4
{"case_sha256": "a6bdefaafb29cc187d0c57337f422689132f4f86a488fff994faf5c6bd2b9786", "comparison_verified": true, "execution_authorized": false, "remote_pid": 6521, "resume_authorized": false, "target": "amd01"}
{"case_sha256": "a6bdefaafb29cc187d0c57337f422689132f4f86a488fff994faf5c6bd2b9786", "comparison_verified": true, "execution_authorized": false, "remote_pid": 6251, "resume_authorized": false, "target": "amd02"}
PASS_SCOPE_M03_NATIVE_ARGV_RESTRICTED_SSH_REPORT_2_OF_2
SCRATCH_CLEANUP True
```
Connecteur process finished ; lanceur exit enfant contrôlé. Nouveau raccord de composant réel ARM→AMD, pas rejeu de la qualification de la clé. Pas de preuve réseau dans l'enveloppe Hermes isolée (celle des essais natifs précédents est offline), ni de registry natif intégré, ni tâche native liée au reçu.

## Lot 2 — réemploi du binding natif board, contre-exemple du pin absent

[Candidat de test exact](native_board_binding_component.py), commit c4ee5b1a6b2e7441887b527a1c68c2052589eb0a, blob c548fc7fd4b2285450ce9a1f2a70c31acaf5ce94, SHA256 2d8f2a0d3c513742530bbd3c3f6921963f112f85c1b81723e2141f630464d4fe. kanban_db.py blob a2d337774b868f194f93f445f844ecc9c4b8d814 L331-567, delegation_context.py blob 6e94f8d3a931863cfaaba7c9a2e422630ef6345a L76-165 : AST exact de 11 fonctions et 4 constantes, module contexte exact avec stub import carrier. Aucun DB ouvert ni changement de tâche, aucun modèle, aucun réseau. Mac PID26687, sortie terminal :
```
CANDIDATE_SHA256 2d8f2a0d3c513742530bbd3c3f6921963f112f85c1b81723e2141f630464d4fe
PASS DB_SOURCE_PIN
PASS CONTEXT_SOURCE_PIN
PASS AST_SELECTION
PASS WORKER_DEFAULT_PIN
PASS WORKER_EXPLICIT_BOARD_STAYS_PINNED
PASS WORKER_SCOPED_BOARD_STAYS_PINNED
PASS OBSERVED_MISSING_PIN_EXPLICIT_PATH
PASS INHERITED_CONTEXT_NOT_OWNER_STILL_PINNED
PASS MANUAL_EXPLICIT_BOARD_ROUTE
PASS MACHINE_ENUMERATION_PIN
PASS DESCENDANT_PIN_AND_WRITE_FENCE
PASS NO_DB_OPEN_OR_CREATION
PASS_SCOPE_M03_NATIVE_BOARD_BINDING_COMPONENT_12_OF_12
SCRATCH_CLEANUP True
```
12 assertions attendues, dont observations négatives : sans HERMES_KANBAN_DB, un marqueur task/run ne suffit pas à retenir un board explicite ; voie manuelle hors worker conserve sa sémantique. Pas d'attaque ni mutation observée. Le pin natif présent suffit pour ce résolveur testé : REUSE plutôt que nouveau registre. Condition de raccordement : admission externe au modèle doit lier board/DB effectif, task/run/claim et autorité, refuser pin manquant/divergent, ne pas exposer voie manuelle ; preuve de reçu par appel corrélé et CAS natif avant clôture, STOP et état d'autorité revérifiés. Le modèle ou le worker distant ne reçoit pas de DB ni droit de clôture via ce raccord.

## Décision et prochaine action

Deux lots DEV exécutés et vérifiés ; Mac utilisé dans les deux, ARM et AMD dans le lot transport réel. Liaison SSH dédiée acquise dans le périmètre synthétique. Pas de nouveau droit, clé, service, exposition, déploiement, accès Quant ou dépense supplémentaire engagée ; facture globale UNKNOWN. Aucune preuve d'autorité de clôture réelle, de STOP distribué, de quiescence après déconnexion, de budget agrégé ni de fonctionnement H24. Refus technique antérieur du test de déconnexion inchangé, non rejoué. M02 prioritaire et gate de promotion intact ; ne pas relancer des essais ARM concurrents. Prochain geste discriminant : test du raccord à handler/registry/DB natifs dans le créneau et l'enveloppe effectivement admis, avec identité de board et run, vérification du reçu lié à l'invocation et refus de voie manuelle, puis transport de cette commande depuis le domaine effectif avec admission réseau ciblée sans baisse des protections. Aucun test de ce raccord complet exécuté dans ces deux lots. Aucun ETAT ou artefact d'autre jalon écrasé. Revue indépendante UNKNOWN.