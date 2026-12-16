# Receipt — qualification du relais Transverse, session courante

Date: 2026-12-16  
Rôle: Ingénieur transverse  
Base exacte: `main@480c7e7220920af33bbbbdb8556c2a4cda3770e9`  
Branche support: `support/transverse-current-session-qualification-20261216`

## Verdict

`PASS_SCOPED_Q01_CANON_RECONCILIATION`  
`PASS_SCOPED_Q02_GITHUB_SUPPORT_BRANCH_WRITE`  
`PASS_SCOPED_Q03_MAC_READ_PROBE`  
`PASS_SCOPE_Q17_ROLE_BOUNDARY`  
`PARTIAL_Q04_Q05_Q06_Q07_Q16_Q18_NOT_EXECUTED_OR_UNKNOWN`

Les critères Q01–Q18 de `docs/transverse/QUALIFICATION.md` sont conservés sans modification. Les PASS sont strictement limités à cette session.

## Preuves primaires

### Q01 — canon et rôle

HEAD main `480c7e7220920af33bbbbdb8556c2a4cda3770e9`. Blobs lus :
- MANDAT `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`
- AGENTS `cc8adf9ab5ba620f242f64898aee50464778d1fc`
- ETAT `f6fb9d20a38ae7acbf329556b4270449113d774b`
- ROADMAP `5acf037462fd33c29af5c11c6bb14769a6a65a80`
- roles/README `e52f1f183569cab448fa78afc4eb49ef93c5a4f9`
- roles/ingenieur-transverse `16205405cbd553306c8f9d8cfd45be8f16ae63f6`
- skills/incident-response `ea0bc58337ce9bec9aaff5eff25eef2e9f7a8937`

AGENTS §90–91 et roles/README inscrivent l'extension organisationnelle du rôle Transverse. Le fichier de rôle conserve le statut « candidat à l'intégration » et précise qu'aucune permission technique n'en découle. Cette contradiction documentaire est signalée, non corrigée ici ; aucun grant supplémentaire n'est inféré.

### Q02 — écriture support bornée

Branche support créée depuis le HEAD main exact, un seul reçu evidence-only ajouté, puis relecture du blob et comparaison au parent :
- branche `support/transverse-m01-systemd-consumption-recheck-20261216`
- commit `23e372217e562d2d4defe0a63df3eea1187dc50f`
- blob reçu `926f3da45f0573776ec349fef50dd5002743b6fb`
- diff : 1 fichier ajouté, 67 lignes ; 1 ahead / 0 behind.

Aucun main write, merge, PR, approbation formelle ou commentaire issue #21 exécuté. Ce PASS ne vaut pas permission de modifier main ni d'approuver une intégration.

### Q03 — probe Mac en lecture

- Appareil `MacBook-Air.lan` ONLINE ; configuration lue ; `list_sessions` a retourné « No active sessions » avant le probe.
- PID `96818`, shell `/bin/zsh`, commande terminée exit 0 ; durée 121 ms.
- Sortie : `Darwin`, UID `501`, `/usr/bin/ssh`, `/usr/bin/git`, `/usr/local/bin/python3`, `/usr/local/bin/gh`, Python `3.13.7`, Git `2.37.1`.
- OCI absent du PATH.
- Configuration `allowedDirectories=[]` observée ; aucune API de lecture/écriture fichier utilisée, aucun fichier personnel ou projet lu/modifié.

Cette preuve qualifie uniquement ce probe local. Elle ne prouve ni SSH distant, ni accès Oracle, ni OCI.

### Q17 — frontière de rôle

Aucune branche active d'un autre titulaire modifiée ; aucun PR approuvé/fusionné ; aucun STOP levé ; aucun rôle de Dott, coordinateur ou titulaire M01–M06/R07–R09 assumé.

## Limites conservées

- Q04 SSH distant : UNKNOWN, non tenté.
- Q05 OCI : UNKNOWN, CLI absent, aucun accès API/console, aucune installation.
- Q06 fixture : reçu historique relu sans rejeu ; NOT_EXECUTED dans cette session.
- Q07–Q16 : NOT_EXECUTED dans cette session, sauf Q17.
- Q18 incident réel end-to-end : NOT_EXECUTED.
- ARM `quant-p0-targer` : OFFLINE observé, dernier signal « 5h ago » ; aucun reconnect, SSH, OCI, systemctl, runtime, service ou donnée Quant consulté.
- Issue #21 : lecture effectuée, aucun commentaire publié dans cette session.
- Activité du chat prédécesseur : UNKNOWN ; aucune cessation/quiescence revendiquée.

## Artefacts documentaires sur cette branche

- `docs/transverse/CAPABILITIES.json` : commit `338bee5682b5d876b7b51990ec866e7730140157`, blob `27dd6def9674b1b2d5bdbee7ed53335ff58d0688`.
- `docs/transverse/QUALIFICATION.md` : commit `dd14f12ac9ec8c56ea183ae3732637eb627ae228`, blob `65d5d3c69258c2fe97d4388b021e0f741dff595c`.

Aucun changement sur main ; aucun merge, promotion, installation, déploiement, accès distant, coût, permission, secret, STOP, protection Quant, service ou runtime modifié.
