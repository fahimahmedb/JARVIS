# R07 — réconciliation post-publication

Date : 16 décembre 2026

## État distant relu

- main courant à cette lecture : db1c5c1a98312ea9f5a05cdb27393e33e22dbf95.
- ETAT.md courant : blob 06e4e4fdb184e33a78f087061ef9236b26d70b15.
- Depuis main e450ea4fa460cba3b3832d5e97e459f6f113ecf5, main a avancé de 3 commits, 0 en retard ; seul ETAT.md a changé.
- La branche de preuve R07 d97c603662333387e8edbd49517f7ff904dbcf91 reste 2 commits en avance et 8 en retard de main courant. Les deltas observés sont limités à cette preuve evidence-only et aux mises à jour ETAT ; aucun rebase/merge requis.
- PR94 reste OPEN/DRAFT, HEAD 5c10589d4ce4f1b090fd0d11d3ca7a5db040137c. ETAT courant cite encore l'ancien HEAD a3ad687f4aa13044a0423ad173d0680d9429dc24 et l'ancien parser 52728b0d… ; le présent reçu a testé le HEAD PR94 réellement renvoyé par l'API GitHub, parser 3731b430….

## Nouveaux reçus pertinents

- M06 a reconsommé le candidat M03 lease-backed v2 : branche m06/m03-lease-backed-scope-consumer-recheck-20261216, commit 58c0c84027cf9c59be0275940081fa23382b9d96, reçu blob a0ed39e86440a93962aaed0b8fe2e76abb9fb3a5. Le candidat M03 v2 est HEAD af2140d1f391dd5b0dc811b435e3a8a0ab27f7ee ; son témoin rapporte 12/12 PASS, mais M06 n'a pas rejoué. Finding v2 : la lease doit capturer l'identité immuable (task_id, owner, generation) ; le dictionnaire mutable peut être retargeté. Malgré cela, Supervisor.admit_next n'exporte toujours pas la lease et Supervisor.cycle ne la transmet pas à M04. M06 garde BLOCK_F29_TRUSTED_SCOPE_SOURCE_NOT_EXPORTED et LIMIT_OBJECTIVE_VERSION_AND_REQUEST_ORIGIN_NOT_BOUND.
- M04 garde son candidat scope contrôleur-owned m04/controller-owned-registry-scope-20261216, HEAD 21f71a58bce9416c61afd181b92023476bfe75c. Son reçu blob 8e7be5fe01ba5fd534bd6d9de629888ddbc3840d rapporte 4/4 sur un fragment avec binder simulé ; aucun checkout complet, binder/registre Hermes natif ou CAS M06 exécuté. BLOCK_NATIVE_BINDER_EXECUTION_PENDING_ADMISSION demeure.
- M04 a aussi publié un challenge LIVE, branche m04/owner-live-transport-provenance-challenge-20261216, HEAD 6b5ed774f20930a714870204ae6cfdc3f83f8831, reçu blob 60260381220255c4fcb00700cda471e3c0336487. Le fragment source-derived trouve qu'un reader mutable de type accepté peut masquer head/read_document et conserver le label LIVE avec zéro appel GET. Le scénario est conditionnel à l'ownership ; aucun vrai transport/credential/package n'a été exécuté. Verdict PARK_OWNER_LIVE_BINDING_CANDIDATE_UNTIL_READER_OWNERSHIP_IS_ENFORCED / BLOCK_FULL_PACKAGE_TESTS.
- Ces reçus ne lèvent ni le BLOCK M03 ni le STOP C2 et ne rendent pas admissible l'exécution native du binder.

## Décision R07

- Le test M04→M05→M06 déjà publié reste valide : aucun blob source utilisé n'a changé depuis le HEAD de test ; les nouveaux commits main observés sont ETAT-only.
- La vérification du path contract M05 vaut uniquement pour le HEAD PR94 5c10589… et son blob summary 3731b430… ; elle ne constitue ni merge, ni intégration native, ni qualification DOM/iPhone.
- Le test R07 n'a pas utilisé le reader LIVE candidat ni le binder Hermes natif ; les findings M04 LIVE et scope restent donc indépendants et non résolus.
- Ne pas rebaser la branche R07, ne pas rejouer le témoin et ne pas exécuter le binder natif sur la base de ces reçus.
- Prochain geste R07 : reprendre la composition complète uniquement après publication par M03 d'un contrat producteur typé, DB-backed, gardant l'identité immuable de la lease, et après raccord M04 du callback au scope Hermes possédé par le contrôleur, ownership LIVE non caller-mutable, admission DEV applicable et régression checkout complète. M06 consomme ensuite les preuves exactes sans rejouer les témoins.