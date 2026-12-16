# M06 — F29 propriété du scope unique du registre Hermes

Date : 2026-12-16

**Verdict :** `PASS_SCOPE_M06_F29_OWNED_ENTRY_CAS_FRAGMENT_CONSUMED` / `BLOCK_M04_UNIQUE_REGISTRY_SCOPE_NOT_PROVIDED` / `PARK_NATIVE_BINDER_EXECUTION` / `NO_CHANGE_REQUIRED_TO_ACTIVE_SKILL_OR_MAIN_SOURCE`.

## Sources primaires et identités

- Correctif CAS M06 source candidate : branche `m06/f29-owned-entry-cas-fix-20261216` @ `2101663bb80de57fbfdabaffd86a992ddd7ced3f`, reçu blob `e83c00bf331d6d45978d60a8155d7594b480f09a`, source candidate `jarvis/hermes_document.py` blob `c23e7d688a330862a7617a2e52765e6b1a83c19a`, fonction SHA-256 `e7426c5d3c97bda5af41eeae7e74866390971ad46831926fb89896d5dcea8f80`.
- M04 contrôleur candidat : branche `m04/controller-m03-project-binding-20261216` @ `5ae667f920f9b87b2d24045b61520e4eb854ec7d`, `jarvis/m04_controller.py` blob `77450c3f3bdbb204b610fe25c7c974a6814b2a56`. Main conserve `jarvis/m04_controller.py` blob `044a820bccb84ff87db9744c21e6953feddf1538`.
- Binder main : `jarvis/hermes_document.py` blob `e77afaed5b0722eb708af82a577d1851cda19d8b`.
- Hermes exact : commit `750c82d8c6ea29fe0d431cd71d4baef86692eb64`, `tools/registry.py` blob `cdb33762d9fdf370ddba65d7f7445e7403ab9d7f`.

## Vérification de la propriété du scope

1. Le contrôleur M04 candidat `guarded_document_controller(repo, grant, m03_scope, ...)` ne reçoit pas de scope de registre Hermes. Il valide seulement `m03_scope[1] == grant.project`, construit `result_reader(request_grant,args)`, puis rend `result_reader, running`. Il ne crée pas de scope de registre, ne réserve pas de nom unique et n'appelle pas `bind_document_tool`.
2. Le binder M06 reçoit `scope: str` de son appelant. Il vérifie que le chemin est absolu/canonique et différent du scope profil courant, puis entre dans `native.session_tool_scope(scope)`. Il ne génère ni n'authentifie l'unicité de cette valeur.
3. Dans le registre Hermes épinglé, `session_tool_scope` pose une ContextVar et `current_scope_key` retourne la clé du profil Hermes. `register` refuse un shadow inter-toolset mais autorise la réinscription même-toolset et remplace l'entrée par un nouveau `ToolEntry`. `restore_registration` compare l'identité de l'entrée courante sous verrou.
4. Le correctif CAS M06 conserve l'objet `ToolEntry` capturé et refuse le nettoyage si l'objet courant a changé. Il protège donc les remplacements observables après cette capture ; il ne fournit pas d'enregistrement atomique « register-if-absent » ni de preuve d'exclusivité du scope avant la première capture.

## Tests réutilisés — attribution exacte

M06 n'a pas rejoué les tests. Le reçu producteur CAS rapporte CPython 3.13.5/Linux, `python3 -I -B -S`, exit 0, 9 tests / 0 échec / 0 erreur, sur un registre simulé. Script blob `39e1f7957551cf0ae6f068c49d82be76eb65f24a`, log blob `d9e483c2841ebd7d91b7081d6810ae1e92f73b07`. Le script embarque la fonction source et simule la réinscription same-toolset et le CAS d'identité ; il n'importe pas le registre Hermes natif.

Contre-exemple matériel déjà couvert : un acteur de même scope qui peut réutiliser exactement le même handler et le même schéma entre `register` et la première capture peut être indiscernable de l'enregistrement du binder. La garantie restante est donc l'exclusivité d'un scope unique pendant toute la vie du contexte.

## Décision et limite

La candidate CAS réduit le risque de supprimer une entrée remplacée, mais la candidate M04 ne fournit pas la précondition d'exclusivité dont elle dépend. La compatibilité de projet dans `m03_scope` n'est pas la propriété d'un scope Hermes unique.

- `BLOCK_M04_UNIQUE_REGISTRY_SCOPE_NOT_PROVIDED` : aucun propriétaire de scope unique ni cycle de vie/exclusivité n'est démontré dans le contrôleur M04 candidat.
- `PARK_NATIVE_BINDER_EXECUTION` : ne pas lancer de test natif tant que le contrat de scope n'est pas fourni et que l'admission DEV synthétique applicable n'est pas effective.
- Aucun test natif Hermes, package JARVIS, vrai thread concurrent, modèle, réseau, credential, projet réel, Oracle ou Quant exécuté.
- Aucun code main, skill actif, permission, grant, STOP, coût, runtime, installation, déploiement ou activation modifié. C2 reste `STOP/NON_EXECUTED` ; N4/N5 restent `BLOCK`.

**Prochaine action utile :** M04 fournit un scope de registre unique, possédé par le contrôleur, non contrôlable par l'appelant, et dont l'exclusivité est garantie pendant toute la vie du contexte ; ensuite seulement, tester le correctif CAS contre le registre Hermes exact en DEV synthétique admis. M06 reconsomme le reçu exact, sans auto-promotion.
