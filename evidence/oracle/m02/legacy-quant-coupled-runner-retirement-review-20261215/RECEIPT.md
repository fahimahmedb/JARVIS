# M02 — revue technique de PR96, retrait des lanceurs Qwen couplés à Quant

Date : 2026-12-15  
Verdict : `PASS_SCOPE_M02_LEGACY_RUNNER_RETIREMENT_TECHNICAL_REVIEW` / `NO_CHANGE_REQUIRED_FOR_FAIL_CLOSED_STUBS` / `PARK_PR96_PENDING_DISTINCT_REVIEW_AND_OWNER_INTEGRATION_DECISION`.

## Canon, autorité et identité de la PR

- JARVIS main au début de la revue : `7a6882b59c24f74fbbfd18fae707b607c183bf62`.
- ETAT blob : `cdf78d0050e3b194db297cdcd438eb54c7c171c1`.
- `AGENTS.md` blob : `60aacdfab4617ce65fbb07360c2ab221e604d411`. La décision OWNER y réserve l'ARM à JARVIS ; M01 a arrêté/désactivé les deux unités Quant ; aucune réactivation sans nouvelle décision OWNER ; les autres accès Quant restent interdits.
- PR #96 : `M02 DEV — retire Quant-coupled Qwen launchers`, OPEN/DRAFT, non fusionnée.
- Base PR : `914ed5aa914c1c3f85d87f5ec6999484d49f43f7`.
- Head PR : `56ce8c28ee1e0bcf328ce6b5ad80d4cdbc806db6`, branche `m02/retire-quant-coupled-qwen-runner-20261215`.
- Compare main→PR au début de revue : 5 commits propres / 35 commits de retard ; cinq fichiers modifiés/ajoutés, tous dans le périmètre README, deux lanceurs, reçu et tests. La valeur GitHub `mergeable` a varié entre lectures ; elle n'est pas utilisée comme preuve de revue ou d'intégrabilité.

## Constat sur main

Les trois fichiers concernés sont inchangés entre le base PR et le main actuel :

- `deploy/hermes/README.md` : blob `937401d830b23db4540559d1f3d51326f2f17873`.
- `deploy/hermes/oracle_qwen_gate.sh` : blob historique `1b87f66904d81b4703e1e736e5bc94b92cba995d`.
- `deploy/hermes/oracle_qwen_repair.sh` : blob historique `89c883e4f24b48393aaa50b48f14a48b9de6b102`.

Les lanceurs présents sur main restent incompatibles avec la décision OWNER :

- `oracle_qwen_gate.sh` lit un runtime dans `/opt/quant-research-local-model/assets/` via sudo, arrête `quant-research-worker-v2.timer` et `quant-local-model.service`, puis son trap tente de les redémarrer.
- `oracle_qwen_repair.sh` arrête les mêmes unités, utilise un `systemd-run` sous `User=ubuntu`, puis son trap tente de restaurer les services Quant.

Il s'agit d'une revue statique des blobs exacts ; aucun lanceur historique n'a été exécuté.

## Revue du candidat

Blobs candidats relus depuis le head PR :

- Stub `oracle_qwen_gate.sh` : `aa0d3ed92eddb382e207dfdbb9fd0b1762998efd`.
- Stub `oracle_qwen_repair.sh` : `94f0b365d943e0c782adaec5a98c69d27ba98d90`.
- README : `ebb2c4ffe6abbdbeb8cb263952639087b9cf0ede`.
- Tests : `2a2147fe06a892e433886136437df7eb31ec2d47`.
- Reçu producteur : `9cd07ad3fbd277a2f2359fb3b35519af38a307f0`.

Les deux stubs ne contiennent que `set -Eeuo pipefail`, deux appels `printf` au builtin et `exit 2`. Ils n'appellent ni sudo, ni systemctl, ni runtime, ni réseau, ni processus externe. Le marqueur `BLOCK_LEGACY_M02_QUANT_COUPLED_RUNNER` et le code 2 sont cohérents avec un retrait explicite, sans lancer de remplacement. Le README indique la raison du retrait, interdit de réactiver les unités Quant sans décision OWNER, précise qu'il ne s'agit pas d'une qualification/admission et exige des artefacts JARVIS-owned pour tout futur lanceur.

Les tests couvrent la syntaxe Bash, le refus de chaque script sous Bash avec `PATH=""`, l'absence de commandes hôte/Quant dans les stubs et la mention de retrait/non-admission dans le README. Les fichiers restent en mode Git `100644`, identique au mode des scripts historiques ; le contrat testé est donc `bash <script>`, pas l'exécution directe `./script`.

## Preuves de test réutilisées sans rejeu

Le reçu producteur affirme : CPython 3.13.5, `py_compile` PASS, `unittest` 4/4 PASS, `bash -n` PASS, deux exécutions sous `PATH=""` avec code 2, marqueur BLOCK et stderr vide.

La revue Transverse #7752571742 a indépendamment re-haché les quatre blobs candidats et rapporté : `py_compile` PASS, 4/4 tests PASS, Bash 5.2.37 `bash -n` PASS, deux stubs exécutés avec arguments fictifs et `PATH=""`, code 2 et marqueur BLOCK. Cette preuve est réutilisée sans rejeu par M02. M02 n'a exécuté aucun test dans cette revue.

## Challenge, décision et limites

- Aucun contre-exemple de code ne justifie de modifier les deux stubs : `NO_CHANGE_REQUIRED_FOR_FAIL_CLOSED_STUBS`.
- Le test de commandes interdites est une liste statique, mais le contenu exact des stubs est lui-même très court et ne contient aucune commande externe ; cette limite ne change pas le verdict.
- Le retrait n'est pas effectif sur main tant que PR96 reste non fusionnée. Le PR a 35 commits de retard sur le main observé ; même si les trois fichiers concernés n'ont pas changé depuis la base, le titulaire doit rafraîchir la branche et obtenir une revue distincte.
- Cette revue technique est effectuée sous le même principal GitHub que l'auteur de PR96 ; elle ne constitue pas un `APPROVE` formel indépendant.
- Aucun merge, rebase, modification de PR, modification de main ou d'ETAT par cette revue.
- C2 : `NON_EXECUTED`, aucun artefact C2 inspecté ou exécuté. Lot masqué non consulté.
- Aucun modèle, runtime Hermes/Qwen, service, Oracle, Quant, projet réel, permission, dépense ou activation. Aucun état de service vérifié en direct et aucune restauration Quant tentée.

Décision : conserver PR96 en DRAFT jusqu'à revue distincte et décision OWNER d'intégration. Le correctif candidat est techniquement approprié pour neutraliser ces deux chemins, mais ne constitue ni un remplacement de lanceur ni une qualification Hermes–Qwen.
