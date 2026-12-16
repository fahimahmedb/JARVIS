# M03 T7 — quarantine d'un bail ambigu sur STOP/RESUME

Date : 16 décembre 2026  
Verdict : `PASS_SCOPE_M03_T7_STOP_RESUME_QUARANTINE_DEV` / `PARK_T7_FULL_ADOPTION_PENDING_LEASE_EXPIRY_AND_PROTECTED_EFFECT_RECONCILIATION` / `BLOCK_LOCAL_CORE_TESTS_NOT_EXECUTED`

## Identité et portée

- Branche DEV : `m03/t7-stop-resume-quarantine-dev-20261216`.
- Base exacte : main `145d75fae0bf186dba8513878f3a77cf1e903da2`.
- Aucun merge, déploiement, activation, effet réel, accès Oracle/Quant ou modification d'un STOP externe.
- Correction limitée au chemin `Store.stop(value=True)` : une tâche LEASED devient `BLOCK` avec motif explicite, au lieu de redevenir `PENDING`.
- Le statut `BLOCK` existe déjà dans le schéma. Aucun statut, table, file, ledger ou API supplémentaire n'est ajouté.

## Preuves source

À la base main :
- `jarvis/core.py` : blob `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`.
- `tests/test_core.py` : blob `0303c29c02013be95ea3c1a92c299d8961d25855`.
- `jarvis/dashboard.py` : blob `f98d86959471532eaa6b1e2e0c7d3be8b6b719ce`.

PR99 reste OPEN/DRAFT, HEAD `a1b8c0c180a0661059223985c967eef91091ef9b`, `jarvis/core.py` blob `287a1b9677028362e1f81f05ed6c474952ae3080`. Comparaison exacte des corps de méthodes entre main et PR99 : `stop`, `claim`, `finish`, `run_once` byte-identiques. PR99 modifie d'autres parties de `core.py` (validation d'escalade et admission) mais ne touche pas ces méthodes ; il ne modifie pas `tests/test_core.py`. Le delta M03 reste séparé au niveau des méthodes, sans présumer du résultat d'un futur merge.

La dashboard M05 affiche le statut brut et compte `BLOCK + PARK` comme blocages, mais pas `UNKNOWN`. Le patch réutilise donc `BLOCK` avec le motif `STOP_EFFECT_OUTCOME_UNKNOWN`, sans modifier la surface M05.

## Correction DEV

Dans `Store.stop`, uniquement lorsque `value=True` :
- les tâches actuellement `LEASED` dans le périmètre du STOP passent à `BLOCK` ;
- `owner` et `lease_until` sont effacés ;
- `generation` est incrémentée, invalidant le bail du worker ;
- `reason='STOP_EFFECT_OUTCOME_UNKNOWN'` est conservé ;
- `RESUME` ne remet pas ces tâches en file.

Les tâches déjà terminées et leurs reçus sont préservés. Un STOP de projet ne bloque pas les autres projets. Un STOP global conserve son verrou global pendant qu'il est actif.

Fichiers modifiés :
- `jarvis/core.py` : blob `4d34003bc6218bf993a6ebe2a93743733f6a1cf5`.
- `tests/test_core.py` : blob `57cc43a41a8cb89f79dcac57ae86bfb9c5503cbe`.

Les deux tests STOP existants sont ajustés : le test global exige le refus du worker périmé et l'absence de nouvelle claim après RESUME ; le test projet exige que B continue, tandis que A reste bloquée après RESUME.

## Témoin ciblé exécuté

- Script : blob `2b1a9427205b686d1bf9b194093302c29caa7328`, SHA-256 `9fd435f1c4c1fda93fe677b5af11fedf69bed9c92689983a3fe5d8ca10dabf52`.
- Terminal : blob `b412c9c231f1056e55f9f2bb09d2dba69f8526ba`, SHA-256 `e38519808cec5a1599000e93de55dc1a59cd32a9cd2881c01924814ef29a053d`.
- Runtime : CPython 3.13.5.
- Commande : `python -I -S -B m03_t7_stop_quarantine_witness.py`.
- Résultat : 5/5 PASS, exit 0.
- Cas : reproduction du double claim avec l'ancien SQL ; quarantaine globale ; quarantaine limitée au projet avec B encore sélectionnable ; refus de finalisation du worker périmé ; effet déjà en vol après STOP non rejoué après RESUME.

Le témoin est un modèle SQLite réduit utilisant le SQL de transition STOP et une sélection PENDING simplifiée, avec un ledger d'effet synthétique et une garde de finalisation source-shaped. Il ne charge pas le package produit et ne constitue pas un test de bout en bout.

## Challenge et limites

- **Contre-exemple conservateur :** un bail LEASED peut être bloqué même si aucun effet n'a commencé. Le Store ne possède pas de preuve durable permettant de distinguer « effet non commencé » de « effet réalisé sans reçu ». Le choix fail-closed réduit donc la vivacité ; aucune réadmission automatique n'est autorisée.
- **Limite d'arrêt en vol :** ce correctif ne peut pas annuler un effet externe déjà en cours après l'acquisition du bail. Il invalide la finalisation et empêche le rejeu après RESUME ; l'exécuteur réel doit aussi vérifier STOP à la frontière d'effet. Aucun mécanisme d'annulation ni ledger protégé n'est ajouté ici.
- **Autre chemin T7 toujours ouvert :** `Store.claim` remet encore à `PENDING` un bail expiré lorsque le plafond de tentatives n'est pas atteint. Ce chemin peut également réadmettre un effet ambigu. Il n'est pas modifié ici ; le corriger proprement exige un contrat de réconciliation/idempotence ou une preuve durable que l'effet n'a pas commencé.
- Le test `tests/test_core.py` modifié n'a pas été exécuté dans ce runtime ; le checkout complet et la suite package ne sont pas disponibles ici. Aucun `py_compile` du package ni test complet n'est revendiqué.
- `PARK_T7_ADOPTION` reste donc en vigueur pour le jalon T7 complet, malgré la fermeture du seul chemin STOP/RESUME dans ce candidat DEV.

## Vérification du diff

À la base exacte main `145d75fae0bf186dba8513878f3a77cf1e903da2`, le compare GitHub donne 8 commits ahead / 0 behind au HEAD `3add8f8a86ec2ad7b18ee02ab03a54b97b07213f`. Diff exact : `jarvis/core.py`, `tests/test_core.py`, `witness.py`, `terminal.log`, `RECEIPT.md`. Aucun `ETAT.md`, MANDAT, AGENTS, ROADMAP, modèle, dashboard ou configuration runtime modifié.

## Prochaine action

Faire exécuter `tests/test_core.py` puis la suite package dans un checkout isolé, challenger le chemin de lease-expiry et la frontière d'effet en vol, puis obtenir une revue indépendante. Ne pas merger ni promouvoir avant ces gates. Ne jamais réadmettre automatiquement une tâche BLOCK sans preuve de réconciliation de son effet.


## Addendum — réconciliation du reçu et de la branche (16 décembre 2026)

Correction documentaire, sans réexécution : le témoin exact blob `2b1a9427205b686d1bf9b194093302c29caa7328` contient cinq méthodes `test_*`, et le terminal exact blob `b412c9c231f1056e55f9f2bb09d2dba69f8526ba` rapporte `Ran 5 tests`, `OK`, `EXIT=0`. La ligne de résultat ci-dessus est corrigée de 4/4 à **5/5 PASS**. Les cinq méthodes sont : `test_legacy_stop_resume_reproduces_second_claim`, `test_fixed_global_stop_quarantines_ambiguous_task_and_preserves_B`, `test_fixed_project_stop_quarantines_only_project_A`, `test_stale_worker_cannot_finalize_after_quarantine`, `test_inflight_effect_after_stop_is_not_replayed`. Aucun test n'a été rejoué pour cet addendum.

Réconciliation de fraîcheur au main courant observé `7371865f2f9809669865ebc14bfbd9c532bd1123` : le compare GitHub entre ce main et le HEAD PR106 `3add8f8a86ec2ad7b18ee02ab03a54b97b07213f` donne **8 commits ahead / 19 behind** ; chemins du delta : `evidence/oracle/m03/t7-stop-resume-quarantine-dev-20261216/RECEIPT.md`, `evidence/oracle/m03/t7-stop-resume-quarantine-dev-20261216/terminal.log`, `evidence/oracle/m03/t7-stop-resume-quarantine-dev-20261216/witness.py`, `jarvis/core.py`, `tests/test_core.py`. Le compare par rapport à la base historique `145d75fae0bf186dba8513878f3a77cf1e903da2` reste 8 ahead / 0 behind. PR106 est toujours OPEN/DRAFT, non fusionnée ; l'API renvoie `mergeable=null` / `unknown`, sans reviewer demandé. Cette propriété Git ne vaut ni revue, ni test complet, ni admission. Aucun rebase ni merge.

Limites inchangées : `Store.claim` peut encore réadmettre un bail expiré ambigu ; `tests/test_core.py` et la suite package restent NON_EXECUTED ; l'effet déjà en vol n'est pas annulé par ce patch. `PARK_T7_FULL_ADOPTION_PENDING_LEASE_EXPIRY_AND_PROTECTED_EFFECT_RECONCILIATION` demeure. Cet addendum ne modifie que `RECEIPT.md`, aucun code, STOP, droit, service, runtime, Oracle, Quant ou activation.
