# M06 — consommation du contrat M03 lease-backed scope (16 décembre 2026)

## Verdict

`PASS_SCOPE_M06_M03_LEASE_BACKED_SCOPE_CONSUMER_RECONCILIATION` /
`KEEP_BLOCK_F29_TRUSTED_SCOPE_SOURCE_NOT_EXPORTED` /
`KEEP_LIMIT_OBJECTIVE_VERSION_AND_REQUEST_ORIGIN_NOT_BOUND` /
`PARK_F29_NATIVE_BRIDGE_AND_RUNTIME` /
`NO_CHANGE_REQUIRED_TO_ACTIVE_SKILL_OR_MAIN_SOURCE` /
`NO_PROMOTION`.

Revue consommateur M06, evidence-only et read-only. Elle consomme le reçu source-derived M03 actualisé ; elle ne rejoue pas son témoin et ne modifie aucun code produit, contrôleur, skill actif, permission, STOP ou runtime.

## Canon et objets exacts

- Base de cette branche M06 : JARVIS main `c457bc6c277cf81d4c91142be881b2032c741a1b`.
- M03 producteur : `m03/lease-backed-m04-scope-guard-20261216`, HEAD `6e1c6cdb140d4b886aef14abebb4d9be1ac90293`.
- Reçu M03 : blob `4a6993e2bdb84f204df4ae09df3b4e2445e5ec2c`.
- Témoin M03 : blob `de4e1759b3a0f6e69e8598c06f6b0e2d87fe4df8`.
- Terminal M03 : blob `f6efc19a6aa4cbef28c14fd6fb630a925c8d2fc3`.
- Manifeste SHA-256 M03 : blob `8e07914ef216906e72035ab9671b25157af4b027`; il épingle le témoin SHA-256 `82edf48394ccf8586852b35ad1394cf8ded9ebc596bb5876deb8e9f58f2421a3` et le terminal `1c8461fdf27719fa555b22940c7ca4c25354d84b9399975ca0ec3ddc626b2adc`.
- Sources canoniques re-fetched à main `c457bc6c277cf81d4c91142be881b2032c741a1b` :
  - `jarvis/core.py` blob `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`.
  - `jarvis/supervisor.py` blob `d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea`.
  - `jarvis/m04_controller.py` blob `044a820bccb84ff87db9744c21e6953feddf1538`.
  - `jarvis/memory.py` blob `74fe8113f3512d58450d3342d33ed8cdaebd8d56`.

## Consommation et challenge

1. `Store._active(lease, now)` relit bien la ligne SQLite et contrôle le statut LEASED, le propriétaire, la génération, l'expiration et les STOP projet/global. Son corps ne compare toutefois pas `row["project"]` à `lease["project"]`. Le contre-exemple du reçu M03 est donc matériel : un adaptateur qui ne ferait confiance qu'au champ mutable du dictionnaire pourrait associer une lease de p1 à un grant de p2.
2. Le correctif conceptuel minimal proposé par M03 est cohérent avec les sources : garder la lease exacte issue de `Store.claim()` dans le contrôleur de confiance, relire la ligne active, comparer son projet DB à `DocumentGrant.project` au bind et à chaque poll, puis fournir une closure `is_running` à l'interface existante M04. Le témoin M03 rapporte 11/11 PASS sur des corps source exacts dans une fixture SQLite minimale ; M06 n'a pas exécuté ce témoin.
3. `Supervisor.admit_next()` renvoie statut, task_id, origin et blocks, pas la lease ni un scope fiable. `Supervisor.cycle()` appelle `Store.run_once()` sans transmettre de lease à M04. L'interface producteur n'est donc toujours pas exportée/intégrée.
4. Le contrôleur M04 canonique accepte déjà `is_running` et son latch rend une révocation sticky après false/exception. Il documente lui-même les limites : pas d'atomicité avec effets distants, pas d'isolation credential ni de STOP OS démontrés.
5. `DocumentGrant` est `dataclass(frozen=True)` et porte projet, commit et sources ; cela rend le projet du grant immuable dans ce contexte, mais ne prouve pas l'origine de la demande ni la fraîcheur d'une version d'objectif. Le schéma de tâche courant ne porte pas `objective_version`.
6. L'actualisation M03 du reçu (HEAD `6e1c6cdb...`) ajoute une observation d'activité de l'ancien chat M03 sur un lot distinct T9×PR99 à 02:26:03Z. Elle ne démontre ni l'activité actuelle du chat M03, ni la quiescence de ce fil, ni celle de l'ancien chat M06. Aucun effet partagé n'est entrepris ici.

## Décision M06

- Le reçu M03 renforce et précise le BLOCK déjà consigné par M06 ; il ne le lève pas.
- Garder `BLOCK_F29_TRUSTED_SCOPE_SOURCE_NOT_EXPORTED` : pas de lease/scope de confiance exposé par une API producteur M03.
- Garder `LIMIT_OBJECTIVE_VERSION_AND_REQUEST_ORIGIN_NOT_BOUND` : le callback proposé ne lie pas encore l'origine de requête ni une version d'objectif.
- Garder `PARK_F29_NATIVE_BRIDGE_AND_RUNTIME` : pas de composition producteur→M04, binder/dispatch, transport ou runtime admis démontré.
- `NO_CHANGE_REQUIRED_TO_ACTIVE_SKILL_OR_MAIN_SOURCE` : aucune modification M06 justifiée par cette seule preuve documentaire.

## Prochaine action précise

M03 doit publier, dans son périmètre, une API producteur typée et non exposée au modèle qui conserve la lease exacte et applique le contrôle DB-backed du projet ; M04 doit accepter ce contrat ou fournir une alternative typée. L'origine de requête et la version d'objectif doivent être traitées séparément. Après cela seulement, R07 peut tester la composition exacte sur un checkout DEV synthétique admis, avec régression package maintenue et revue distincte. M06 consommera le reçu résultant sans rejouer le témoin M03.

Aucun test M06 n'a été exécuté. Aucun code, skill actif, modèle, runtime, permission, STOP/C2, coût, Oracle, Quant, projet réel, service, credential, activation ou promotion n'a été touché. C2 reste STOP/NON_EXECUTED ; N4/N5 restent BLOCK.
