# M06 — reconsommation M03 lease-backed scope v2 (16 décembre 2026)

## Verdict

`PASS_SCOPE_M06_M03_IMMUTABLE_LEASE_IDENTITY_RECONCILIATION` /
`SUPERSEDE_M06_11_OF_11_CONSUMER_FOR_CURRENT_SCOPE` /
`KEEP_BLOCK_F29_TRUSTED_SCOPE_SOURCE_NOT_EXPORTED` /
`KEEP_LIMIT_OBJECTIVE_VERSION_AND_REQUEST_ORIGIN_NOT_BOUND` /
`PARK_F29_NATIVE_BRIDGE_AND_RUNTIME` /
`NO_PROMOTION`.

Ce reçu remplace le verdict de consommation M06 fondé sur le témoin M03 11/11 pour l'état courant du contrat. Il conserve le reçu précédent comme historique ; aucun test producteur n'est rejoué.

## Identités et sources exactes

- Base main de cette branche M06 : `e450ea4fa460cba3b3832d5e97e459f6f113ecf5`.
- M03 producteur : `m03/lease-backed-m04-scope-guard-20261216`, HEAD `af2140d1f391dd5b0dc811b435e3a8a0ab27f7ee`.
- Reçu M03 v2 : blob `c0a9ba10e9837fa1358e0113f1f64f21d80ef411`.
- Témoin M03 v2 : blob `4624129db01d75bf151769478f47cb14217b68ab`.
- Terminal M03 v2 : blob `379a99398f837bc7018f30a0f454ec02362ee142`.
- Manifeste SHA-256 M03 v2 : blob `dbb007b165830a18cefdbf7bba67676637303c50`; witness SHA-256 `742c6d7506feda220c71b58f0ad6514722eae6be18f26c890dd3840d406cf58f`, terminal SHA-256 `24acab70203fb81785434f41f5036b1d6748c4136a882504421173b603d99086`.
- Sources canoniques re-fetched à main `e450ea4fa460cba3b3832d5e97e459f6f113ecf5` (blobs inchangés) :
  - `jarvis/core.py` `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`.
  - `jarvis/supervisor.py` `d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea`.
  - `jarvis/m04_controller.py` `044a820bccb84ff87db9744c21e6953feddf1538`.
  - `jarvis/memory.py` `74fe8113f3512d58450d3342d33ed8cdaebd8d56`.
- Reçu M06 précédent supersédé pour le contrat courant : branche `m06/m03-lease-backed-scope-consumer-20261216`, commit `9cec561f540c3322178dad6ccfc230335d90d487`, blob `2f417911df63caf74ff3cc2ff3d85047064738fa` ; il consommait la version M03 11/11.
- Contexte M04 actuel : candidat non-main `m04/controller-owned-registry-scope-20261216` HEAD `21f71a58bce9416c61afd181b92023476bfe75c`, reçu blob `8e7be5fe01ba5fd534bd6d9de629888ddbc3840d`, source candidate `jarvis/m04_controller.py` blob `be9c32b853a01f267f4903a2d2ca3217d53083fa`, test blob `5dd42cf924c594c129e59500ac64426c13f14d71`. Candidat hors main, non intégré ; M06 ne l'a pas exécuté ni validé.

## Consommation et challenge

1. Le témoin M03 corrigé rapporte 12/12 PASS sur des corps source exacts et une fixture SQLite minimale. M06 a lu le reçu, le témoin et le terminal épinglés ; M06 n'a pas rejoué le test. La version 12/12 remplace explicitement la version 11/11.
2. Le premier contre-exemple demeure : `Store._active(lease, now)` relit la ligne DB mais ne compare pas le projet DB au champ mutable `lease["project"]`. La comparaison requise reste `row["project"] == DocumentGrant.project` au bind et à chaque poll.
3. Le second contre-exemple est nouveau et matériel : une closure qui capture le dictionnaire mutable peut être retargetée vers un autre bail actif du même projet après mutation de `id/owner/generation`. Le contrôle naïf l'accepte ; le candidat corrigé capture le tuple immuable `(task_id, owner, generation)`, reconstruit une clé privée à chaque poll, et reste attaché au bail initial. Le terminal confirme le cas 04 PASS ; M06 n'a pas exécuté ce cas.
4. Le callback M04 canonique reste fail-closed et sticky. `DocumentGrant` est `dataclass(frozen=True)`, porte projet/commit/sources, mais ne prouve ni l'origine de requête ni une version d'objectif. `objective_version` n'existe pas dans le schéma courant.
5. `Supervisor.admit_next()` ne renvoie toujours pas la lease ni un scope M03 ; `Supervisor.cycle()` ne la transmet pas à M04. Le producteur public reste donc absent.
6. Le nouveau candidat M04 « controller-owned registry scope » crée un scope privé/canonique à l'intérieur du contrôleur avant le binder et le supprime après cleanup. Il peut traiter le sous-problème du scope unique du registre, mais il ne publie pas la lease M03, ne lie pas l'origine de requête ni `objective_version`, et n'est ni sur main ni testé contre le binder Hermes natif. Il ne lève aucun BLOCK M06.
7. Le commit M06 indépendant `e420efe665f51d82172257ed97c5cf03d3ac821c` (mixed-cohort consumer boundary review) a été observé sur main ; il ne concerne pas ce contrat M03. L'identité du chat qui l'a produit n'est pas déduite. La cessation physique de l'ancien chat M06 reste `UNKNOWN`.

## Décision M06

- Garder `BLOCK_F29_TRUSTED_SCOPE_SOURCE_NOT_EXPORTED` : aucune API producteur M03 ne transmet encore une identité de bail de confiance à M04.
- Garder `LIMIT_OBJECTIVE_VERSION_AND_REQUEST_ORIGIN_NOT_BOUND`.
- Garder `BLOCK_M04_UNIQUE_REGISTRY_SCOPE_NOT_PROVIDED` sur main ; le candidat M04 non-main n'est pas une intégration.
- Garder `PARK_F29_NATIVE_BRIDGE_AND_RUNTIME`.
- `NO_CHANGE_REQUIRED_TO_ACTIVE_SKILL_OR_MAIN_SOURCE` : aucune modification M06 justifiée par les reçus source-derived seuls.

## Prochaine action précise

M03 publie une API producteur typée, non exposée au modèle, qui capture `(task_id, owner, generation)` immédiatement depuis la claim exacte et compare le projet relu en DB au `DocumentGrant.project` à chaque poll. M04 intègre son scope de registre possédé par le contrôleur et accepte ce callback (ou une alternative typée) dans son binder natif. L'origine de requête et `objective_version` sont traitées séparément. R07 teste ensuite la composition exacte sur un checkout DEV synthétique admis, avec régression package maintenue et revue distincte. M06 consomme le reçu sans rejouer les témoins.

Aucun test M06, code produit, skill actif, modèle, runtime, permission, STOP/C2, coût, Oracle, Quant, projet réel, service, credential, intégration, activation ou promotion n'a été touché. C2 reste STOP/NON_EXECUTED ; N4/N5 restent BLOCK.
