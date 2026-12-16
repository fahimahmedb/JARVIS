# M06 — revue consommatrice du strict claim adapter M03/M04

Date : 16 décembre 2026

**Verdict :** PASS_SCOPE_M06_STRICT_CLAIM_ADAPTER_SOURCE_RECONCILIATION / FINDING_M04_ADAPTER_DOES_NOT_ENFORCE_SUPERVISOR_ADMISSION_PROVENANCE / BLOCK_MAIN_CALLSITE_AND_FULL_PACKAGE_REGRESSION / BLOCK_EXACT_EXECUTION_WITNESS_CUSTODY / UNKNOWN_TRUSTED_GRANT_ORIGIN_OBJECTIVE_VERSION_AND_RUNTIME_THREAD_MODEL / PARK_NATIVE_BINDER_AND_F29_ADOPTION.

## Périmètre et anti-chevauchement

Revue M06 read-only/evidence-only des nouveaux blobs M03/M04 du raccord Supervisor.claim_document_scope → guarded_native_document_controller_from_claim → binder Hermes/CAS M06.

Cette revue ne rejoue aucun témoin M03, M04, M06 ou R07. Elle ne modifie aucun code produit, test maintenu, skill actif, seuil, modèle, runtime, permission, STOP, service, coût, Oracle, Quant, projet réel, PR, main ou ETAT.md. Aucun contenu masqué ou holdout n'a été consulté.

L'activité physique de l'ancien chat M06 reste UNKNOWN. Les reçus M06 antérieurs portent sur d'autres HEAD ou d'autres seams ; aucun ne constitue une revue de ces pins strict-claim-adapter exacts. Cette branche est un artefact evidence-only isolé ; elle ne revendique aucune quiescence globale.

## Canon et identités exactes

- Main JARVIS vérifié : 23c222c0f35469c5dc1853d95865d6403aeaaad7.
- ETAT.md courant : blob 2afbb5b463d91fa7fdb0546790891c7b36bc1294.
- MANDAT.md : blob 7e70cc8ad2c11bf31135ba49f27c8f24862b2224.
- AGENTS.md : blob cc8adf9ab5ba620f242f64898aee50464778d1fc.
- roles/README.md : blob e52f1f183569cab448fa78afc4eb49ef93c5a4f9 ; M06 = multi-projets, expertise, progression.
- Skills utiles relus : project-recovery blob b5b5f4f59aa571f608dcbfe17463d9213db35b93 ; evidence-validation blob 78654002a6be820171058a71125d776f5f2fb89e ; deep-research blob 93cc3e2c27e0db7b2fb1e089bf99217cb7d1f662.

### Candidats exacts

- M03 LeaseScope producer : branche m03/lease-backed-scope-producer-dev-20261216, HEAD 73450f14da91adb7702b5e2f5f8009498d220235 ; core.py blob 8d94f837c7c40f39e9478fda6715012883c5c6fe ; reçu blob 2683e497b4a8a8ca57bb4ca616e269dab13ce7bd.
- M03 Supervisor bridge : branche m03/lease-backed-supervisor-bridge-dev-20261216, HEAD 5265c8c3e520ba7b9d5639aeebe05503b97afee4 ; supervisor.py blob 1abc6f00e0433c47b7ce999c20a2a374989b14cb ; reçu blob 60d0b318d707a6a00cf9e16cd8d1df8299a46eba.
- M04 strict adapter : branche m04/controller-owned-registry-cas-composition-20261216, HEAD 04d7a8be4997b21ea7089a701b9daa876bc66405 ; m04_controller.py blob 066ddd668232ce908fad63fd4a716c544bed9034 ; reçu général blob 67b37fa22723719d630ac61d2ff05b3a24e12377 ; reçu Supervisor-lease blob 73d7c1781aa2ff52ebcaede7f1eb730dc3a1f8f7 ; test adapter blob 3f69ac128909f9af09475f331a3a9ebdf8a8c971.
- M06 binder CAS repris sans nouvelle revue ni rejeu : branche m06/f29-owned-entry-cas-fix-20261216, HEAD 2101663bb80de57fbfdabaffd86a992ddd7ced3f ; hermes_document.py blob c23e7d688a330862a7617a2e52765e6b1a83c19a ; reçu M06 blob e83c00bf331d6d45978d60a8155d7594b480f09a.
- Hermes upstream pin déjà utilisé par le reçu M06 CAS : NousResearch/hermes-agent @ 750c82d8c6ea29fe0d431cd71d4baef86692eb64 ; tools/registry.py blob cdb33762d9fdf370ddba65d7f7445e7403ab9d7f.

### Comparaison au main courant

Comparaisons recalculées depuis main@23c222c0f35469c5dc1853d95865d6403aeaaad7 :

- M03 producer : 8 ahead / 70 behind ; merge-base b9c46a2903f9486bf77e11f99ee4ca429df0eeb8.
- M03 Supervisor bridge : 23 ahead / 70 behind ; merge-base b9c46a2903f9486bf77e11f99ee4ca429df0eeb8.
- M04 strict adapter : 30 ahead / 33 behind ; merge-base a40c9a76508f0b7defc8661a3606370dad1afe4b.
- M06 binder CAS : 8 ahead / 127 behind ; merge-base f0c27834ae63bc7f685e2bde8942ed03d61c0b6e.

Aucun rebase, merge ou PR n'a été effectué. Les quatre candidats restent séparés et divergents.

### Sources main re-fetchées

- jarvis/core.py : c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601.
- jarvis/supervisor.py : d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea.
- jarvis/m04_controller.py : 044a820bccb84ff87db9744c21e6953feddf1538.
- jarvis/hermes_document.py : e77afaed5b0722eb708af82a577d1851cda19d8b.

Ces quatre blobs main ne contiennent respectivement ni LeaseScope/scope_for_lease, ni claim_document_scope, ni strict adapter, ni binder CAS candidat. Le main ne porte donc pas l'intégration examinée.

## Réconciliation source du contrat

1. M03 Supervisor.claim_document_scope(grant) exige un DocumentGrant exact, vérifie qu'un GitMemory du même projet figure dans son catalogue, appelle Store.claim avec allowed_projects=(grant.project,), crée ensuite le LeaseScope par Store.scope_for_lease et retourne le bail plus le callback lié scope.is_running.
2. Store.scope_for_lease vérifie le bail actif et le projet attendu, puis construit un LeaseScope frozen qui capture task id, project, owner et generation. Chaque is_running relit l'état DB et ferme en cas de bail expiré, identité modifiée ou STOP.
3. M04 guarded_native_document_controller_from_claim vérifie le type exact DocumentGrant, le tuple, le type LeaseScope, l'identité du Store, le projet, le task id, l'owner, la génération et l'identité de la méthode is_running. Cela ferme le contre-exemple antérieur « claim P1 + grant P2 » au niveau des champs source.
4. M04 délègue ensuite au contrôleur existant, qui rend le refus sticky, génère un scope natif temporaire privé et passe le callback au binder. Le bail reste au caller pour son cycle renew/finish.
5. Le binder CAS c23e7d6... conserve l'objet ToolEntry acquis et supprime par identité ; son reçu M06 antérieur rapporte 9/9 cas synthétiques. Le résidu pré-snapshot — acteur same-scope réenregistrant les mêmes handler et schema avant la première capture — reste conditionné à l'exclusivité du scope natif, qui n'est pas prouvée. M06 réutilise le reçu existant sans rejouer ses neuf tests.

## Finding nouveau — provenance de l'admission non imposée par l'adaptateur

Le strict adapter valide la cohérence des champs du bail et du callback, mais ne prouve pas que le tuple a été produit par Supervisor.claim_document_scope() :

- La fonction M04 ne rappelle pas cette méthode et ne vérifie pas supervisor.memories.
- LeaseScope est un dataclass frozen avec constructeur généré public ; son type exact n'est pas, à lui seul, une attestation d'émetteur.
- Store.scope_for_lease est une méthode publique qui construit le même type à partir d'un bail actif.
- Store.claim accepte un allowed_projects explicite et ne consulte pas le catalogue GitMemory de Supervisor.

Contre-exemple statique conditionnel : pour un projet existant dans le Store mais absent de supervisor.memories, un appelant disposant de supervisor.store peut appeler directement Store.claim(..., allowed_projects=(grant.project,)), puis Store.scope_for_lease(..., expected_project=grant.project), et transmettre (lease, scope.is_running) à M04. Les contrôles actuels de l'adaptateur peuvent tous être satisfaits ; l'appel n'a pas traversé le contrôle d'admission GitMemory de Supervisor.claim_document_scope.

Ce chemin n'a pas été exécuté. Il est déduit des appels et conditions exacts ci-dessus. Il ne prouve pas qu'un acteur non fiable peut atteindre le contrôleur en production ; il démontre que l'adaptateur ne garantit pas lui-même la provenance d'admission si un caller peut fournir un claim arbitraire. La confiance du caller reste une hypothèse non vérifiée.

Le test M04 test_exact_supervisor_lease_callback_is_forwarded utilise précisément un SimpleNamespace(store=store) et un LeaseScopeFixture ; il n'exige ni vrai Supervisor ni catalogue memories. Ce test vérifie la forme du callback, pas l'exécution du gate d'admission M03.

**Disposition :** FINDING_M04_ADAPTER_DOES_NOT_ENFORCE_SUPERVISOR_ADMISSION_PROVENANCE. Ne pas traiter ce strict adapter comme frontière d'autorisation complète. Correction minimale à décider par M03/M04 : soit M04 obtient le claim par appel contrôlé à l'API Supervisor et restitue le bail au caller pour renew/finish, soit M03 émet un objet de claim opaque/factory-bound que M04 peut vérifier. Ajouter un cas de régression où le projet existe dans le Store mais est absent du catalogue GitMemory et où le claim direct Store doit être refusé avant le binder. Ne pas élargir les accès.

## État des preuves et tests

- M03 rapporte 18/18 PASS sur témoin source-slice CPython 3.13.5 ; les blobs du témoin et du terminal sont épinglés dans le reçu M03. M06 n'a pas rejoué ce témoin. Les trois tests maintenus Supervisor et la suite package restent non exécutés selon le reçu.
- M04 rapporte 25/25 PASS sur témoin source-slice same-thread. Le SHA-256 du script local exécuté est 824f8a2bf78e171cf048c8b3f5d51854b7c5782b1fed7d691a802d7cd60523ad ; le témoin commité a un SHA-256 déclaré 2486cf844cfedd09ac29953fc2c481d3e1d419ae594180cc6f3826546e365465. Le reçu indique explicitement que les octets ne sont pas identiques. Le terminal commité correspond au terminal local rapporté, mais ne prouve pas les octets du script exécuté. M06 ne rejoue pas le test et conserve BLOCK_EXACT_EXECUTION_WITNESS_CUSTODY.
- Sept tests maintenus sont présents dans tests/test_m04_supervisor_scope_composition.py ; aucun n'a été exécuté dans un checkout complet selon le reçu. Le test file emploie LeaseScopeFixture et SimpleNamespace, pas le vrai Store/Supervisor M03.
- M06 rapporte antérieurement 9/9 tests synthétiques sur le binder CAS, avec fake registry ; aucun import Hermes natif, overlay session réel, lock/alias, concurrence native ou suite package n'est démontré. M06 ne les rejoue pas.
- Un ancien témoin R07 a observé que le callback SQLite échoue fermé en cross-thread avec sqlite3.ProgrammingError. Le témoin M04 actuel est same-thread ; le modèle thread du runtime admis reste UNKNOWN.

**Tests exécutés par cette revue M06 : aucun.** Le travail de ce lot est une lecture source et une comparaison d'identités ; aucun test runtime, package, réseau ou service n'a été lancé.

## Limites et décision

- PASS limité à la réconciliation source du contrat et à la fermeture statique du misbinding inter-projet P1/P2.
- Finding nouveau : l'adaptateur n'impose pas que le claim passe par le gate GitMemory de Supervisor.
- BLOCK : aucun callsite Supervisor.cycle() → claim_document_scope → adaptateur M04 n'est présent ; le cycle actuel reste admit_next() puis Store.run_once().
- BLOCK : le témoin M04 de 25/25 ne possède pas une identité d'octets exécutés concordante avec le script commité.
- UNKNOWN : provenance du DocumentGrant, origine de requête, objective_version, issuer du LeaseScope, identité effective du module Hermes natif et thread model runtime.
- PARK : binder natif, régression package, intégration F29 et adoption ; l'exclusivité du scope natif n'est pas démontrée.
- C2 reste STOP/NON_EXECUTED ; T03 NON_EXECUTED ; T04 BLOCK_REAL_M04_ADMISSION ; N4/N5 BLOCK. Aucun seuil, STOP, droit, permission, coût, service, credential, modèle, Oracle, Quant, projet réel, installation, déploiement, activation, merge ou promotion modifié.

## Prochaine action utile

M03/M04 doivent traiter la provenance du claim et l'admission GitMemory, puis produire un checkout DEV synthétique admis qui contient les blobs exacts M03/M04/M06. Avant d'accepter un PASS d'exécution, conserver les octets exacts du script réellement exécuté et son terminal, exécuter les tests maintenus et la régression package, puis vérifier le binder contre le registre Hermes épinglé. Le thread model, l'origine de requête et objective_version restent des gates séparés. M06 reconsommera uniquement les nouveaux blobs ; aucun ancien témoin ne doit être rejoué.

Aucun changement main/ETAT, code produit, test, skill actif, PR, permission, STOP, coût, service, runtime, credential, modèle, Oracle, Quant ou projet réel n'a été effectué par cette revue.


## Réconciliation canon après publication

- Main courant à la dernière vérification : d74c6419e160170af6c64847ea28f0296b097237 ; ETAT.md blob d343243c157865a736eb650a199838c7601a3bec.
- Depuis la base de cette branche (main 23c222c0f35469c5dc1853d95865d6403aeaaad7), trois commits supplémentaires ont été observés : d74c641 (documentation M05), 8dc0382 (correction d'identité du reçu R07 dans ETAT), 173e870 (réconciliation R07/M03, R09 et T4 dans ETAT). Leurs diffs touchent uniquement ETAT.md ; les blobs sources main M03/M04/M06 cités plus haut restent inchangés.
- L'ETAT courant confirme que le strict adapter M04 reste non promu, que le mismatch d'empreinte du témoin 25/25 persiste, que les tests maintenus/package ne sont pas exécutés et que Supervisor.cycle() n'appelle toujours pas claim_document_scope().
- Le reçu R07 bound-lease-scope guard (branche support/r07-bound-lease-scope-project-guard-20261216 @ 32c85ab32a059496ad0854755f55494dcd762d9f, blob d30096d9619ff882977f0d06e2adea0507505b7d) avait déjà montré qu'un LeaseScope forgé avec un Store personnalisé peut passer un garde de type/projet plus faible. Le strict adapter M04 vérifié ici ajoute bien l'égalité scope._store is supervisor.store ; le finding M06 est plus précis et distinct : un claim direct obtenu depuis ce même Store, suivi de scope_for_lease(), ne traverse toujours pas le contrôle GitMemory de Supervisor.claim_document_scope(), et l'adaptateur n'en vérifie pas l'origine.
- L'ETAT courant rappelle aussi que la revue M06 déjà enregistrée provient du même principal GitHub connecté et n'est pas une approbation indépendante. La présente branche est également une analyse consommatrice par ce principal ; elle ne constitue ni QA indépendante, ni approbation OWNER, ni autorisation de promotion.
- Comparaison de la présente branche au main courant : 10 commits evidence-only ahead / 7 commits behind ; merge-base 23c222c0f35469c5dc1853d95865d6403aeaaad7. Les seuls chemins propres à cette branche restent les deux fichiers evidence/m06/ de ce reçu. Aucun rebase, merge ou PR.
- Décision inchangée : garder le finding de provenance d'admission, les BLOCK d'intégration et de custody du témoin, les UNKNOWN d'origine/version/thread model et le PARK du binder natif. Aucun test n'a été exécuté pendant cette réconciliation.


## Anti-doublon final et disposition

- Un reçu M06 antérieur couvre déjà les mêmes sources produit exactes et le même raccord : branche m06/m03-m04-supervisor-lease-cas-composition-consumer-review-20261216 @ ea8020ac7e09d69fce4c9e2bc9902cda84562c6c ; reçu blob f1b5d4b89cd1b3847e6c909f30ac43b3e5af5710.
- Ses pins M03 core 8d94f837c7c40f39e9478fda6715012883c5c6fe, M03 supervisor 1abc6f00e0433c47b7ce999c20a2a374989b14cb, M04 controller 066ddd668232ce908fad63fd4a716c544bed9034 et M06 binder c23e7d688a330862a7617a2e52765e6b1a83c19a sont identiques aux sources de ce lot. Le HEAD de la branche M04 a évolué, mais le blob du contrôleur consommé est inchangé.
- Le finding détaillé ici — un Store.claim direct suivi de scope_for_lease peut éviter le contrôle GitMemory si un caller peut fournir ce tuple à M04 — est une instanciation plus précise de la limite déjà reconnue dans le reçu existant : l'adaptateur suppose un caller de confiance et n'authentifie pas la provenance du grant/claim. Il ne change ni le verdict, ni les gates, ni la prochaine action propriétaire. Aucun nouveau test n'a été exécuté.
- Disposition de cette branche supplémentaire : NO_CHANGE_REQUIRED_DUPLICATE_OF_EXISTING_M06_CONSUMER_REVIEW / PARK_SUPPLEMENTAL_DETAIL. Ne pas compter cette branche comme une seconde revue, une revue indépendante ou une approbation. Le reçu existant reste l'autorité de consommation du lot.
- Main final re-fetché pour cette réconciliation : a26a57507f4d60a3ab37c9136da362b9f12603ce ; ETAT blob 38d45fa34de5ec53d63d3ce245dcd66bfa7c7cf1. Le dernier commit M06 observé ajoute des reçus E03/D04 et F24 dans ETAT.md seulement ; il ne modifie pas les sources du raccord strict adapter. Cela atteste une activité M06 sur d'autres lots, pas la cessation physique de l'ancien chat sur ce lot ; son activité reste UNKNOWN.
- Aucun rebase, merge, PR, ETAT, source produit, test, skill actif, permission, STOP, coût, credential, modèle, runtime, service, Oracle, Quant, projet réel, installation, déploiement ou activation n'a été modifié.
