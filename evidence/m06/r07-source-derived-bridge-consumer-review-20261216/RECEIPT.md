# M06 — revue consommateur R07 : pont source-derived M03 → M04 → Hermes → M06

Date : 2026-12-16

Disposition : PASS_SCOPE_M06_SOURCE_DERIVED_COMPOSITION_CONSUMED / LIMIT_FULL_HERMES_PACKAGE_IMPORT_AND_REAL_M03_ORIGIN_NOT_ESTABLISHED / PARK_REAL_M04_ADMISSION_AND_F29_INTEGRATION

## Objet et anti-doublon

Consommation du nouveau reçu R07 qui répond à l'action laissée ouverte par la revue M06 précédente du correctif de signature et de la frontière de dispatch. La revue précédente m06/r07-binder-signature-dispatch-consumer-review-20261216 portait sur les branches R07 binder-signature-correction et Hermes-dispatch-argument-boundary ; elle ne consommait pas le présent HEAD source-derived-bridge.

- Branche R07 : support/r07-m03-m04-m06-source-derived-bridge-20261216.
- HEAD R07 : ccfe5f1e522f6e851546dd4545e2f1a81f74807f.
- Reçu R07 blob : e9295ad70b44cb61ad01be7edb3114c958ffb74d.
- Pins R07 blob : 18c879c5a808459628f14cf779aea4dc7be0c6b1.
- Terminal R07 blob : de11b8ee9516f4240f7f5f08e8694263f04e7de0.
- Witness gzip/base64 blob : 12b6b438dbee9a94ed688dd5cf7af74e147a8ec0.
- Aucun reçu ni commentaire M06 trouvé pour ce HEAD au contrôle. L'absence de reçu ne prouve pas l'inactivité de l'ancien chat ; son activité reste UNKNOWN.

## Identités et fraîcheur

- Main JARVIS au début de la revue : 16f2b6135f84ae77810d4209cb387818cf267893.
- ETAT.md : blob ab238911e068d9ea20c6cde62ae5be755135d572. Aucun changement ETAT par M06.
- Base de publication R07 : main fc4ca7b3fb365b98d95381884d4e81cf87bbe258.
- Comparaison R07/current main : 4 ahead / 46 behind, merge-base fc4ca7b3fb365b98d95381884d4e81cf87bbe258 ; exactement quatre fichiers d'évidence ajoutés, aucun fichier produit modifié. Aucun rebase, merge ou intégration.

Réconciliation des sources :
- M04 contrôleur candidat : m04/controller-m03-project-binding-20261216@5ae667f920f9b87b2d24045b61520e4eb854ec7d ; blob jarvis/m04_controller.py@77450c3f3bdbb204b610fe25c7c974a6814b2a56.
- Binder M04 sur main au contrôle : jarvis/hermes_document.py@e77afaed5b0722eb708af82a577d1851cda19d8b.
- Vérificateur M06 sur main au contrôle : tools/m06_l10_native_find_dev.py@b378c99e4814f1982f9f681756fd27730f98653a.
- Hermes upstream épinglé : NousResearch/hermes-agent@750c82d8c6ea29fe0d431cd71d4baef86692eb64 (v1.0.2).
- Les blobs du binder M04 et du vérificateur M06 courants correspondent aux pins R07. Le contrôleur reste sur sa branche candidate non fusionnée.

## Résultat consommé

Le reçu R07 rapporte un témoin CPython 3.13.5 isolé (-I -B -S), exit 0, stderr vide, qui raccorde :
synthetic M03 scope fixture → contrôleur M04 candidat → binder M04 → méthode pertinente Hermes ToolRegistry source-derived → vérificateur M06.

Constats précis :
1. Le raccord direct du callback échoue fermé : le contrôleur attend result_reader(grant,args), le binder fournit result_reader(args). L'adaptateur local functools.partial(controller_read, grant) résout la signature au point de composition sans modifier les composants.
2. Le thread sans propagation de contexte est refusé ; le thread enveloppé avec le noyau ContextVar propagate_context_to_thread épinglé réussit.
3. Le chemin nominal vérifie un résultat find_many avec 4 requêtes, puis lie la citation à la requête sélectionnée.
4. Les sélections de toolset explicite, vide, désactivée et unrestricted sont contrôlées dans le témoin source-derived.
5. Les mauvais scopes, mismatch de projet M03 et garde M03 inconnue échouent avant construction du transport.
6. La révocation sticky, la révocation pendant la lecture, le callback après fermeture et la révocation au contrôle d'autorité final numéro 10 sont refusés ; aucune projection n'est retournée après révocation.
7. Le reçu final garde claim_status=UNKNOWN, authority_granted=false et model_coverage=EXCERPTS_ONLY.

M06 n'a pas rejoué le témoin. Les sources M04 binder et M06 verifier ont été relues à leurs blobs exacts sur main ; le contrôleur reste épinglé à la candidate M04 distincte.

## Challenge et limites

- C'est une composition source-derived, pas une intégration complète : les fonctions pertinentes M04/M06 et la méthode Hermes sont des slices transcrites ; aucun import complet du package JARVIS ou Hermes n'est démontré.
- Le helper de validation d'arguments Hermes est réduit aux champs requis/inconnus pour ce schéma valide. Les chemins plugin et les cas négatifs complets de schéma ne sont pas démontrés.
- Le transport et GitHub reader sont des doubles synthétiques. Le contrôleur M04 est transcrit depuis la branche candidate.
- Le scope M03 est une fixture synthétique ; aucune provenance d'origine de requête de confiance n'est démontrée. Le blocker transverse trusted-request-origin reste en vigueur.
- La propagation ContextVar est exercée sans callbacks de prompt CLI. Aucun vrai agent Hermes, réseau, credential, projet réel, Oracle, Quant, modèle ou route iPhone n'a été utilisé.
- La preuve ne démontre ni vérité sémantique du claim, ni attention réelle du modèle à l'extrait, ni autorité d'action. Le statut UNKNOWN reste obligatoire.
- La branche R07 est 46 commits derrière le main courant et n'est qu'une archive de quatre fichiers d'évidence ; elle n'est pas intégrable telle quelle sans nouvelle réconciliation.

## Décision M06

PASS_SCOPE_M06_SOURCE_DERIVED_COMPOSITION_CONSUMED : accepter que le raccord synthétique des quatre couches est réalisable avec un adaptateur local de signature et une propagation de contexte explicite, et que les gardes de révocation/fermeture échouent fermement dans ce témoin.

NO_CHANGE_REQUIRED_TO_M06_SOURCE : le script M06 épinglé est inchangé ; aucun patch M06 n'est justifié par ce reçu.

PARK_REAL_M04_ADMISSION_AND_F29_INTEGRATION : ce résultat ne lève pas BLOCK_M04_SOURCE_READER_COMPATIBILITY, T03 NON_EXECUTED, T04 BLOCK_REAL_M04_ADMISSION, le blocker d'origine M03 de confiance, ni aucun STOP. Il ne prouve pas l'import complet Hermes, les plugins, le dispatch de schémas invalides, ni un transport réel.

Prochaine action utile : un lot M04/QA distinct doit importer et tester le checkout complet Hermes/JARVIS avec le schéma réel, puis apporter la preuve M03 d'origine de requête de confiance dans l'environnement DEV admis. M06 ne reconsomme qu'un nouveau terminal de ces tests, pas un nouveau résumé de ce témoin.

Aucun code, PR, main, ETAT, permission, credential, modèle, runtime, Hermes, Oracle, Quant, projet réel, dépense, activation ou admission modifié par M06. C2 STOP/NON_EXECUTED ; N4/N5 BLOCK ; T03 NON_EXECUTED ; T04 BLOCK_REAL_M04_ADMISSION inchangés. Aucune revue QA indépendante revendiquée.
