# R07 — M03 status vers M04 scope/STOP guard

Date: 16 décembre 2026  
Branch: support/r07-m03-status-m04-scope-20261216  
Base: main@e4373a1986740002761918d61172fc97a9f10b08

## Verdict

- PASS_SCOPE_M03_STATUS_TO_M04_GUARD_STOP_POLLING
- BLOCK_M03_SCOPE_INTERFACE_NOT_EXPORTED
- LIMIT_TRUSTED_SCOPE_PROVENANCE_CALLER_OWNED
- PARK_FULL_PACKAGE_IMPORT_AND_LIVE_ROUTE

## Question traitée

Vérifier si les sorties réelles du code M03 actuellement sur main fournissent le contrat de scope attendu par le contrôleur M04 candidat, puis vérifier le polling STOP sur la couture avec des composants externes simulés. Ce lot est distinct des précédents tests M03 à scope synthétique et des tests M04→M05/M06.

## Sources exactes

- Main JARVIS: e4373a1986740002761918d61172fc97a9f10b08.
- M03 Store et schéma: jarvis/core.py, blob c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601.
- M03 Supervisor: jarvis/supervisor.py, blob d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea.
- M04 main controller: jarvis/m04_controller.py, blob 044a820bccb84ff87db9744c21e6953feddf1538; il ne reçoit pas m03_scope.
- M04 candidat testé: branche m04/controller-m03-project-binding-20261216, HEAD 5ae667f920f9b87b2d24045b61520e4eb854ec7d, contrôleur blob 77450c3f3bdbb204b610fe25c7c974a6814b2a56, test blob 4aca563e93969bab07b9b9713072bf7b6648f237.
- La branche M04 candidate est divergente: main est 88 commits devant et le candidat 16 commits devant, merge-base 8066db88b244ffcc6cfc25a9bd2bf96dd130f06a. Aucun rebase/merge n'a été tenté; le blob candidat sert uniquement de sujet de test.

## Constat d'interface

M03 Store.status() renvoie un dictionnaire avec global_stop, projects, tasks, receipts, event_count, external_network et synthetic_quota_remaining. Aucun champ m03_scope n'est renvoyé.

M03 Supervisor.admit_next() produit status, task_id, origin et blocks (ou ses variantes de refus). origin_for() fournit la provenance git-synthetic du document, pas un scope de requête de confiance. Aucun tuple/liste m03_scope n'est émis par ces méthodes.

Le contrôleur M04 candidat exige m03_scope sous forme de tuple/liste d'au moins deux éléments et compare seulement l'élément 1 à grant.project. Le contrôleur M04 sur main n'a pas ce paramètre.

## Test exécuté

Environnement: CPython 3.13.5, mode isolé, sans site-packages. Commande: python -I -S witness.py. Exit 0.

- PASS_M03_STATUS_SNAPSHOT_SHAPE: les méthodes Store.status et Store._snapshot source-derived s'exécutent sur le schéma SQLite M03 exact et rendent les champs attendus.
- PASS_DIRECT_M03_STATUS_TO_M04_SCOPE_REFUSED_BEFORE_TRANSPORT: le dictionnaire M03 réel est refusé comme m03_scope; aucun transport n'est construit.
- PASS_CROSS_PROJECT_SCOPE_REFUSED_BEFORE_TRANSPORT: p1 pour un DocumentGrant p2 est refusé avant transport.
- PASS_PROJECT_STOP_STICKY_REVOCATION: un STOP projet lu via Store.status révoque le callback; remettre le flag à zéro ne réouvre pas le même contexte.
- PASS_GLOBAL_STOP_BEFORE_TRANSPORT: un STOP global empêche l'ouverture d'un nouveau contexte avant construction du transport.
- PASS_M03_SUPERVISOR_ADMISSION_OUTPUT_HAS_NO_SCOPE: le corps exact de Supervisor.admit_next, avec Memory/Backend/Store.submit synthétiques, renvoie status/task_id/origin/blocks sans scope.
- LIMIT_M03_SCOPE_ADAPTER_TEST_ONLY: le témoin utilise (snapshot, project_id) uniquement comme adaptateur local de test; M03 ne publie pas ce contrat.
- LIMIT_FIRST_SCOPE_ELEMENT_NOT_AUTHENTICATED_BY_M04: le candidat vérifie l'élément 1 seulement. Un premier élément arbitraire passe; la provenance du scope reste une précondition du caller de confiance, pas une garantie du helper.
- Deux constructions du transport sont des stubs locaux; aucun HTTP n'a été émis.

Le script exact est witness.py (SHA-256 055a2a545b2f8f74a01eb2486cd3373b416ff4bca4afcd554b90ee1ceb26c46a, 13 902 octets). Le terminal isolé est terminal.log (SHA-256 e88f12e895702916146419491180ee8d52eb480ddbbc06c80f7c9ce0a1916e5f).

## Limites et challenge

Il s'agit d'une exécution de méthodes source-derived, pas d'un import complet M03/M04. Le Store utilise une base SQLite synthétique; les collaborateurs de Supervisor sont simulés; GhReadOnlyGet et GitHubDocumentReader sont des stubs. Aucun reader, binder Hermes, parseur M05, vérificateur M06, navigateur, route HTTP ou projet réel n'a été exécuté.

Le tuple de test ne constitue pas un contrat produit. Le fait que le candidat M04 accepte un premier élément arbitraire n'est pas présenté comme un contournement de sécurité: le code documente que le caller doit fournir un scope issu d'une source M03 de confiance. Le test montre précisément que cette provenance n'est pas authentifiée par le helper et qu'aucune sortie M03 actuelle n'expose directement la forme attendue.

Aucun code produit, main, branche M03/M04, PR, ETAT, permission, credential, service, STOP, coût, Oracle, Quant ou activation n'a été modifié. Aucun accès réseau n'a été tenté. Revue indépendante non revendiquée.

## Décision et prochaine action

BLOCK_M03_SCOPE_INTERFACE_NOT_EXPORTED. Le titulaire M03 doit exposer un objet/contrat de scope de confiance issu de l'état M03, ou M04 doit convenir avec M03 d'un adaptateur typé et de sa sémantique de fraîcheur/STOP. R07 ne doit pas inventer ce contrat ni dériver le scope du grant, du modèle ou du client mobile.

Après publication de ce contrat par les titulaires, R07 pourra retester le raccord exact M03 producer → M04 controller. Jusqu'alors, pas de rebase, merge, intégration ni qualification E2E.
