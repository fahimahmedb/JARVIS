# R07 — réconciliation statique M03 → M04 (sans exécution)

## Sources consommées

- Main au moment de la revue d'interface : e450ea4fa460cba3b3832d5e97e459f6f113ecf5 ; ce commit ne modifiait que ETAT.md, blob 083b4b2ebf8da23c4106adea3c3ac75bdfce0378.
- Main vérifié ensuite : b9c46a2903f9486bf77e11f99ee4ca429df0eeb8 ; ce commit ne modifiait que ETAT.md, blob 31fe25d6f9a8384e13f50c49f4e16325a98c6c2d. Les gates M03/M04/M06 cités ci-dessous restent présents.
- M03 producteur evidence-only : m03/lease-backed-m04-scope-guard-20261216 @ 6e1c6cdb140d4b886aef14abebb4d9be1ac90293, reçu blob 4a6993e2bdb84f204df4ae09df3b4e2445e5ec2c.
- M06 consommateur evidence-only : m06/m03-lease-backed-scope-consumer-20261216 @ 9cec561f540c3322178dad6ccfc230335d90d487, reçu blob 2f417911df63caf74ff3cc2ff3d85047064738fa.
- M04 candidat scope unique : m04/controller-owned-registry-scope-20261216 @ 21f71a58bce9416c61afd181b92023476bfe75c3, reçu blob 8e7be5fe01ba5fd534bd6d9de629888ddbc3840d. Code candidat jarvis/m04_controller.py, commit 7e4e36926bf946a19af86faf6fbc8e0c105f3f17, blob be9c32b853a01f267f4903a2d2ca3217d53083fa. Test maintenu ajouté au commit f62eba75580423ab26518a3730c5759c1123ed50, blob 5dd42cf924c594c129e59500ac64426c13f14d71.

## Compatibilité d'interface — constat statique

1. Le contrat M03 proposé conserve la lease exacte issue de Store.claim(), relit la ligne active DB et compare le projet de cette ligne à l'immuable DocumentGrant.project au bind et à chaque poll. Le callback is_running échoue fermé et ne doit être ni exposé au modèle ni dérivé du client.
2. Le contrôleur M04 canonique main (jarvis/m04_controller.py, blob 044a820bccb84ff87db9744c21e6953feddf1538) accepte déjà is_running. Le binder M04 main (jarvis/hermes_document.py, blob e77afaed5b0722eb708af82a577d1851cda19d8b) accepte également le callback et son latch.
3. Le nouveau candidat M04 ajoute guarded_native_document_controller(native, ..., is_running, timeout). Il ne prend aucun paramètre scope caller ; il entre dans le contrôleur protégé, crée un TemporaryDirectory privé/canonique, puis transmet le latch running au binder. **À la signature**, le callback proposé par M03 est donc compatible avec le wrapper candidat M04 ; aucun tuple m03_scope n'est nécessaire dans ce candidat.
4. Cette compatibilité est seulement statique. Le test M04 4/4 utilise un binder simulé ; il ne charge ni registre Hermes natif, ni CAS M06, ni package complet. Le candidat M04 n'est pas intégré à main et ne constitue pas un PASS d'intégration.
5. Le défaut de Store._active reste matériel : le projet de la ligne DB n'est pas comparé à lease["project"]. Le wrapper M03 doit faire la comparaison avec DocumentGrant.project, à la création du contexte et à chaque poll. L'interface producteur M03 n'est toujours pas exportée par Supervisor.admit_next() ou Supervisor.cycle().
6. Origine de requête et objective_version restent non liés. Le callback lease-backed n'est donc pas à lui seul un scope de requête complet.

## Décision R07

- NO_CHANGE_REQUIRED aux reçus M03/M06/M04 existants ; aucune contradiction ne justifie de les rejouer.
- Garder BLOCK_F29_TRUSTED_SCOPE_SOURCE_NOT_EXPORTED, BLOCK_M04_UNIQUE_REGISTRY_SCOPE_NOT_PROVIDED sur main, PARK_NATIVE_BINDER_EXECUTION et PARK_TRUSTED_M03_SCOPE_INTERFACE_AND_FULL_PACKAGE.
- Le candidat M04 améliore le design du scope unique, mais n'autorise ni binder natif ni promotion. Le scratch local non admissible consigné dans RECEIPT.md n'est pas utilisé comme preuve.
- Prochaine action propriétaire : M03 publie l'API producteur typée et vérifie le projet DB ; M04 accepte le callback (ou une alternative typée), intègre le wrapper et fait admettre le checkout DEV. R07 ne reprend l'intégration qu'ensuite, avec registre Hermes exact, CAS M06, régression package maintenue et revue distincte.
- Aucun test, code produit, main, ETAT, permission, STOP, service, runtime, PR, merge, activation ou effet externe modifié par cette revue.
