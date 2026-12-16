# M01 — Oracle stage: suppression de la réactivation automatique Quant

**Verdict :** `PASS_SCOPE_M01_ORACLE_STAGE_NO_QUANT_REACTIVATION_FIXTURE` / `PARK_ORACLE_RUNTIME_AND_OTHER_RESTORE_CALLERS` / `NO_PROMOTION`.

## Autorité et finding

- Base exacte : `main` @ `23c222c0f35469c5dc1853d95865d6403aeaaad7`.
- Mandat : `MANDAT.md` blob `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`, ligne 32 : ne pas rejouer ni réactiver Quant sans nouvelle décision OWNER.
- Source avant correction : `deploy/oracle_stage.sh` blob `35697c2cf5fc9790af9027d8b5b4eba3f239aa81`.
- Le chemin `restore_timer` mémorisait `WAS_ACTIVE=1`, arrêtait `quant-research-worker-v2.timer`, puis appelait `sudo -n systemctl start "$TIMER"` sur la sortie. C'était une réactivation automatique sans décision OWNER nouvelle.

## Challenge réellement exécuté

Reproduction shell isolée du bloc exact de restauration, avec des faux exécutables `sudo` et `systemctl` placés en tête de `PATH`, `WAS_ACTIVE=1`. Le journal a capturé :

```text
sudo -n systemctl start quant-research-worker-v2.timer
systemctl start quant-research-worker-v2.timer
systemctl is-active --quiet quant-research-worker-v2.timer
RESULT=REPRODUCED_QUANT_TIMER_REACTIVATION_CALL
```

Aucun binaire systemctl réel, hôte Oracle ou service n'a été appelé.

## Correction minimale

- Branche : `m01/oracle-stage-no-quant-reactivation-20261216`.
- Source finale : `deploy/oracle_stage.sh` blob `fbcb63445f8167806409d407e107c1891eff878e`.
- Test : `tests/test_oracle_stage_quant_no_reactivation.sh` blob `23837e3aae78e64500f725130fc218efa4fd5155`.
- Le script ne tente plus de stopper ou restaurer le timer. Il exige par lectures `systemctl show` que les quatre unités Quant ciblées soient exactement `inactive`. Un état différent ou une lecture impossible produit un BLOCK fail-closed.
- Le test interdit statiquement toute commande systemctl mutante et l'ancien chemin `restore_timer/WAS_ACTIVE`.

## Vérification réellement exécutée

Environnement : conteneur local de scratch Linux, Bash disponible ; faux `systemctl` uniquement.

- `bash -n deploy/oracle_stage.sh` : PASS.
- `bash -n tests/test_oracle_stage_quant_no_reactivation.sh` : PASS.
- `bash tests/test_oracle_stage_quant_no_reactivation.sh deploy/oracle_stage.sh` : PASS.
- Cas exécutés : toutes unités inactives (4 lectures seulement), timer actif (BLOCK sans mutation), service failed (BLOCK), lecture d'état impossible (BLOCK), absence de commandes start/stop/restart/enable/disable/mask/unmask.
- `git hash-object` local du script = blob GitHub `fbcb63445f8167806409d407e107c1891eff878e`.
- `git hash-object` local du test = blob GitHub `23837e3aae78e64500f725130fc218efa4fd5155`.

## Limites et décision

- Le test est synthétique et source-bound ; aucun test sur Oracle ni aucune inspection de l'état live n'a été possible. Le dernier relevé canonique disponible indiquait Oracle OFFLINE ; services et processus restent UNKNOWN.
- Le script conserve son prérequis read-only `quant-local-model.service` actif ; ce lot ne l'active pas et ne l'assouplit pas.
- Portée limitée à `deploy/oracle_stage.sh`. Les autres callers de restauration répertoriés dans ETAT.md, notamment `oracle_m01_repair`, `oracle_qwen_gate`, `oracle_qwen_repair` et `oracle_m02_stage`, ne sont pas modifiés ni qualifiés ici.
- Cette garde est un préflight read-only ponctuel, pas un verrou inter-processus atomique : un autre acteur privilégié pourrait modifier l'état après la lecture. Les autres callers restent des voies distinctes non fermées par ce changement.
- Aucun service, timer, processus, permission, token, STOP, donnée, ressource ou configuration hôte modifié. Aucun déploiement, activation, merge ou promotion.
- Prochaine action : conserver le changement en DEV ; réconcilier séparément les autres callers sur leurs branches propriétaires avant toute admission runtime.
