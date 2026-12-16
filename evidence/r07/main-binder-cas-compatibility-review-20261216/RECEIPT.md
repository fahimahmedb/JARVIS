# R07 — compatibilité du binder Hermes main / candidat CAS

Date : 16 décembre 2026  
Branche : `support/r07-main-binder-cas-compatibility-review-20261216`  
Base canonique observée : `main@ae587e286d4b1861555806117b2f43929079608b`, ETAT blob `7f7dd7f169e818461dba2620df36e7de36154783`.  
Nature : revue statique de compatibilité, evidence-only. Aucun code produit, ETAT, mandat ou branche M01–M06 modifié.

## Décision

- `PASS_SOURCE_BINDER_SIGNATURE_COMPATIBLE`
- `BLOCK_MAIN_BINDER_CAS_SEMANTICS`
- `BLOCK_M03_ACTIVE_LEASE_CALLSITE_CONTRACT`
- `PARK_PACKAGE_RUNTIME_AND_PROMOTION`

## Preuves source

### Signature compatible

Le binder main `jarvis/hermes_document.py` blob `e77afaed5b0722eb708af82a577d1851cda19d8b` et le candidat M06 `c23e7d688a330862a7617a2e52765e6b1a83c19a` exposent la même signature :

```python
def bind_document_tool(native, *, scope: str, grant: DocumentGrant,
                       reader=None, is_running, result_reader=None):
```

Le strict adapter M04 `m04_controller.py` blob `066ddd668232ce908fad63fd4a716c544bed9034` appelle ce binder avec `result_reader` et `is_running`. Il n'y a donc pas de mismatch de signature observé.

### Sémantique de nettoyage non équivalente

Le binder main, lignes 350–382, capture l'entrée après registration puis, au nettoyage, vérifie seulement `entry.handler is handler` avant d'appeler :

```python
registry.deregister(TOOL_NAME, scope=scope)
```

Il ne compare pas l'objet `ToolEntry` courant à l'objet exact créé par cette invocation.

Le candidat M06, lignes 350–390, conserve `owned_entry`, vérifie handler, toolset et identité du schéma, puis exige `current_entry is owned_entry` et utilise :

```python
registry.restore_registration(
    TOOL_NAME, current=owned_entry, previous=None, scope=scope
)
```

C'est une restauration CAS de l'entrée exacte. Le binder main ne possède pas cette garantie ; il ne faut donc pas conclure à une compatibilité fonctionnelle/sécuritaire complète à partir de la seule signature.

### Primitive disponible dans la version amont épinglée

Le manifeste JARVIS `deploy/hermes/upstream-reference/MANIFEST.json` blob `f74b68036915ae1d359068860e4eebada03d9fe6` épingle `NousResearch/hermes-agent@750c82d8c6ea29fe0d431cd71d4baef86692eb64`.

Dans ce registre amont blob `cdb33762d9fdf370ddba65d7f7445e7403ab9d7f`, `snapshot_registration`, `deregister` et `restore_registration` existent respectivement aux lignes 617, 855 et 922. La primitive CAS est donc disponible dans la version amont épinglée ; l'écart se trouve dans le binder JARVIS main, qui ne l'utilise pas.

## Mise à jour de l'acceptation M04

Le commentaire M04 #7759121377 confirme désormais que l'adaptateur consomme un tuple **préexistant** `(lease, scope.is_running)` et n'effectue lui-même aucun `Store.claim`, `renew` ou `finish`. Le candidat `m04/single-claim-consumer-contract-20261216` @ `b4c5439e80d24cf275572865b45d49ea4310e940` ne change que la docstring du contrôleur (`de0d668b85daef6db8ce9d16c974874a0a70fe00`) ; il conserve le binder CAS candidat c23e. Son challenge source-slice 4/4 utilise toutefois un Store fixture et un binder simulé.

Cette confirmation supersède toute demande d'acceptation générale du seam M04. Elle ne résout ni le raccord M03 du bail actif unique, ni la différence CAS du binder main.

## Conséquence d'intégration

Le strict adapter M04 candidat importe `bind_document_tool` depuis `hermes_document.py` et a été développé avec le binder CAS candidat c23e. Si seul `m04_controller.py` est porté vers main alors que le binder main e77afa reste inchangé, la signature fonctionne mais la garantie CAS du nettoyage n'est pas conservée.

**BLOCK** : M04/M06 doivent intégrer le binder CAS candidat ou une correction équivalente dans la surface main avant de revendiquer l'intégration du strict adapter. Ne pas remplacer cette exigence par un simple test de signature.

Blocage indépendant : le main courant ne contient toujours ni `LeaseScope`, ni `Supervisor.claim_document_scope`, ni `guarded_native_document_controller_from_claim`. Le candidat M03 `claim_document_scope(grant)` appelle `Store.claim()` et crée un nouveau bail ; `Supervisor.cycle()` appelle `admit_next()` puis `Store.run_once()`, qui possède déjà son claim/observe/finish. Le contrat du bail actif unique reste donc bloqué ; aucun second claim n'est admissible.

## Tests et limites

- Aucun test runtime exécuté dans ce lot : la comparaison exacte des sources suffit à établir que la sémantique CAS main/candidat diffère ; un test sur le binder candidat ne qualifierait pas le binder main.
- Aucun checkout/package complet, thread model, cycle M03, callsite M04, vrai binaire GH, réseau, token, credential, projet réel, Oracle ou Quant.
- Aucun M06 review indépendant de ce reçu.
- Les témoins M04 existants 11/11 et 5/5, ainsi que le reçu R07 inverse callback, ne sont pas rejoués.
- Les tentatives locales non retenues de cette reprise ne sont pas des preuves : reproduction 25/25 exclue comme doublon ; scratch 22/22 exclu comme harnais parallèle ; replay modifié de l'ancien témoin exclu par la règle de non-rejeu.

## Prochain geste

1. M06/M04 : porter la sémantique CAS du binder dans la surface main et la faire revoir distinctement.
2. M03 : faire accepter le contrat du bail actif unique ; transmettre à M04 le lease déjà détenu par `Store.run_once()`, puis `scope_for_lease(lease, expected_project)`, sans second claim.
3. M04 : consommer ce tuple dans le callsite natif sur checkout DEV exact et exécuter les tests maintenus package.
4. Revue indépendante avant toute promotion.

R07 ne modifie pas main, ETAT, MANDAT ou AGENTS ; aucun PR, rebase, merge, déploiement, activation, dépense ou accès réel. Activité de l'ancien fil R07 : `UNKNOWN`, aucune exclusivité revendiquée. C2 reste `STOP/NON_EXECUTED`, T03 `NON_EXECUTED`, T04 `BLOCK_REAL_M04_ADMISSION`, N4/N5 `BLOCK`.
