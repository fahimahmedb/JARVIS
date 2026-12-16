# R07 — réconciliation post-publication

Date : 16 décembre 2026

## État distant relu

- main courant à cette lecture : e450ea4fa460cba3b3832d5e97e459f6f113ecf5.
- ETAT.md courant : blob 083b4b2ebf8da23c4106adea3c3ac75bdfce0378.
- Depuis le parent de la preuve R07 (main 50457640daf028da66825a42f35ee0cff31c56fa), main a avancé de 5 commits, 0 en retard ; seul ETAT.md a changé.
- La branche de preuve R07 ac28c378290c4fe7d553140287cb8cc6cd3805f8 reste 1 commit en avance et 5 en retard de main courant. Divergence uniquement liée aux mises à jour ETAT ; aucun rebase/merge requis pour ce reçu evidence-only.
- PR94 reste OPEN/DRAFT, HEAD 5c10589d4ce4f1b090fd0d11d3ca7a5db040137c. ETAT courant cite encore l'ancien HEAD a3ad687f4aa13044a0423ad173d0680d9429dc24 et l'ancien parser 52728b0d… ; le présent reçu a testé le HEAD PR94 réellement renvoyé par l'API GitHub, parser 3731b430….

## Nouveaux candidats vus dans ETAT

- M04 a publié un candidat evidence-only m04/controller-owned-registry-scope-20261216, HEAD 21f71a58bce9416c61afd181b92023476bfe75c, source candidate jarvis/m04_controller.py blob be9c32b853a01f267f4903a2d2ca3217d53083fa, reçu blob 8e7be5fe01ba5fd534bd6d9de629888ddbc3840d. Il génère un scope Hermes privé via TemporaryDirectory et rapporte 4/4 contrôles avec binder simulé. Le reçu précise : test maintenu non exécuté dans un checkout complet ; aucun binder/registre Hermes natif, CAS M06, thread réel ou runtime exécuté ; BLOCK_NATIVE_BINDER_EXECUTION_PENDING_ADMISSION.
- M03 a publié le candidat lease-backed m03/lease-backed-m04-scope-guard-20261216, HEAD 6e1c6cdb140d4b886aef14abebb4d9be1ac90293. Le consommateur M06, reçu blob 2f417911df63caf74ff3cc2ff3d85047064738fa, garde BLOCK_F29_TRUSTED_SCOPE_SOURCE_NOT_EXPORTED et LIMIT_OBJECTIVE_VERSION_AND_REQUEST_ORIGIN_NOT_BOUND : la lease n'est pas exportée par l'interface Supervisor vers M04 ; le contrôle DB-backed du projet et l'origine/version de requête restent à traiter.
- Ces candidats ne lèvent ni le BLOCK M03 ni le STOP C2 et ne rendent pas admissible l'exécution native du binder.

## Décision R07

- Le test M04→M05→M06 déjà publié reste valide : aucun blob source utilisé n'a changé depuis le HEAD de test ; les nouveaux commits main sont ETAT-only.
- La vérification du path contract M05 vaut uniquement pour le HEAD PR94 5c10589… et son blob summary 3731b430… ; elle ne constitue ni merge, ni intégration native, ni qualification DOM/iPhone.
- Ne pas rebaser la branche R07, ne pas rejouer le témoin et ne pas exécuter le binder natif sur la base de ces reçus.
- Prochain geste R07 : reprendre la composition complète uniquement après publication par M03 d'un contrat producteur typé, DB-backed, gardant la lease exacte, et après raccord M04 de ce contrat au scope Hermes possédé par le contrôleur, avec admission DEV applicable et régression checkout complète. M06 consomme ensuite les preuves exactes sans rejouer les témoins.