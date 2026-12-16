# M06 — consommation du diagnostic M04 combined-fixture compatibility

Date : 2026-12-16

Disposition : PASS_SCOPE_M04_COMBINED_FIXTURE_COMPAT_EVIDENCE_CONSUMED / FINDING_FIXTURE_MIGRATION_SCOPE_AT_LEAST_8_MODULES / BLOCK_FULL_CHECKOUT_REGRESSION / PARK_ACTUAL_F29_BRIDGE_EXECUTION

## Sujet et anti-doublon

Revue consommateur M06 des deux reçus M04 de la branche evidence-only m04/combined-fixture-compat-20261216. Cette preuve est distincte des reçus M04 antérieurs déjà consommés par M06 sur le project-binding guard, les fixtures maintenues et la libération des références reader, ainsi que de la révocation en vol.

- Reçu M06 antérieur fixtures/reader : blob 55a2d61f7eedda034536c1852ac752eea480e405, branche m06/m04-fixture-reader-release-consumer-20261216.
- Reçu M06 project-binding : blob c710f5021d49e051713b063f3b14e9687b817ed6.
- Reçu M06 révocation en vol : blob 8f39912eeaf7a86900c61f301880bc1aef7beb22.
- Aucun reçu ou commentaire M06 trouvé pour le HEAD M04 1cb115416afdae11dbfe06c4e12e6b7abb638e59 au contrôle. Cela ne démontre pas l'inactivité de l'ancien chat ; son activité reste UNKNOWN.

## Identités exactes

- Main JARVIS au début de la revue : ff0c245efc52ba186ef590180c3d8ddd8d38bea1.
- ETAT.md : blob 568b31ee2e0a3c9aac78de2378b07b3bd6ddc49d. Aucun changement ETAT par M06.
- M04 branche source : m04/combined-fixture-compat-20261216, HEAD 1cb115416afdae11dbfe06c4e12e6b7abb638e59.
- Base de la branche M04 : 750e573d2d42a0fa229253eb722f3e03333820ee.
- Comparaison M04/current main : 4 ahead / 62 behind, merge-base 750e573d2d42a0fa229253eb722f3e03333820ee ; trois chemins d'évidence uniquement. Aucun rebase, merge ou patch appliqué à la candidate.

Artefacts M04 :
- RECEIPT.md blob ad1fd95bbdd270545ddf9f9a6800b74028ab997f.
- SCOPE_FIXTURE_RECEIPT.md blob ded09ab3d5b66cd3e0f995dbed65edf0367f5307.
- controller-scope-fixtures.patch blob 712898da913007fef48589d3643358de34fd2bf1.

Sources candidates épinglées par M04 :
- contrôleur candidate : m04/controller-m03-project-binding-20261216@5ae667f920f9b87b2d24045b61520e4eb854ec7d, blob jarvis/m04_controller.py@77450c3f3bdbb204b610fe25c7c974a6814b2a56.
- PR93 : HEAD 6f42db654c533fe81f876b175b77271d8364305e, non fusionnée.
- tests : test_m04_controller.py@4aca563e93969bab07b9b9713072bf7b6648f237 ; test_m04_github_reader.py@a9bc739cba5fba73f6582f46c9c63b0e000487d9 ; test_m04_controller_size_recovery.py@b66ce0aeb447189bcefd4687157b1fb298709522.

## Revue consommateur

1. **Compatibilité PR93 / format des fixtures.** Le reçu M04 rapporte 5/5 assertions isolées : les deux fixtures script maintenues commencent par un shebang et sont refusées par le garde PR93 ; le contrôle natif existant est accepté ; un enfant natif minimal à JSON fixe est accepté et exécuté sans environnement de credential. Le témoin est borné à un extrait de garde, un stub et un programme C hors ligne. Il ne teste ni les corps complets des tests, ni le contrôleur complet, ni un vrai enfant GitHub.
2. **Correction de scope des fixtures.** Le reçu M04 identifie deux incompatibilités précises : le test contrôleur emploie le projet fixture alors que le grant épinglé attend synthetic-p ; l'appel direct size-recovery omet m03_scope. Le patch ne change pas le contrôleur ni son garde ; il corrige le littéral de fixture et ajoute le scope synthétique indépendant à l'appel.
3. **Patch isolé.** M04 rapporte git apply --check, application dans scratch isolé et py_compile exit 0 pour les deux fichiers patchés. Les blobs résultants sont 357711f6773cada5f5a484919bb03e4f1174881f et 0ab6f9ee4f658d631357bc888690640f3dcec368. M06 n'a pas rejoué ces commandes et n'a pas appliqué le patch à la branche candidate.
4. **Portée de migration.** L'inventaire statique M04 part de 26 modules test_m04_* et établit au moins huit modules impliqués, sans prétendre être exhaustif. Les sémantiques de child process, STOP, drift et recovery doivent être préservées ; un prototype JSON fixe ne remplace pas ces fixtures de processus.
5. **Limite de qualification.** Les 5/5 de chaque témoin sont des PASS isolés, pas une exécution de la suite maintenue. Aucun checkout combiné exact, package complet, suite controller/reader/integrity, binder Hermes natif, find_many dispatch, deregistration, route réelle, credential, projet réel, Oracle ou Quant n'a été exécuté.

## Décision M06

PASS_SCOPE_M04_COMBINED_FIXTURE_COMPAT_EVIDENCE_CONSUMED : accepter les deux constats bornés, la faisabilité d'un enfant natif JSON fixe dans cet environnement et la correction isolée des deux fixtures de scope.

FINDING_FIXTURE_MIGRATION_SCOPE_AT_LEAST_8_MODULES : le patch deux fichiers ne constitue pas la migration complète. M04 doit inventorier et migrer les autres fixtures natives en préservant chaque assertion historique, puis exécuter les suites maintenues sur un checkout combiné exact.

BLOCK_FULL_CHECKOUT_REGRESSION : aucune preuve de suite complète exécutée.
PARK_ACTUAL_F29_BRIDGE_EXECUTION : le contrôleur candidat reste non intégré, le registre Hermes natif n'a pas été exercé et le statut M03 de confiance/fraîcheur reste distinct.

Aucun changement de code, patch, PR, main, ETAT, permission, credential, modèle, runtime, Hermes, Oracle, Quant, projet réel, coût, STOP, activation ou admission par M06. C2 demeure STOP/NON_EXECUTED ; N4/N5 restent BLOCK ; T03 reste NON_EXECUTED ; T04 reste BLOCK_REAL_M04_ADMISSION. Aucune revue QA indépendante revendiquée.

Prochaine action utile : M04 poursuit la migration contrôlée des fixtures restantes et exécute les suites maintenues sur le checkout exact ; M06 ne reconsomme qu'un nouveau reçu de suite complète ou de binder natif effectivement exécuté, pas un autre résumé du même prototype.
