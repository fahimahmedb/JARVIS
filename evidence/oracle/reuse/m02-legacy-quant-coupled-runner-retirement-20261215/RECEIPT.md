# M02 — retrait des lanceurs Qwen couplés à Quant

Date : 2026-12-15  
Statut : `PASS_SCOPE_M02_LEGACY_RUNNER_RETIREMENT_DEV`  
Branche : `m02/retire-quant-coupled-qwen-runner-20261215`  
Base main : `914ed5aa914c1c3f85d87f5ec6999484d49f43f7`.

## Autorité et preuve du conflit

Sources exactes relues au HEAD de base :
- `AGENTS.md`, blob `60aacdfab4617ce65fbb07360c2ab221e604d411` : décision OWNER du 13 décembre réservant l'ARM à JARVIS, confirmant l'arrêt/désactivation des unités Quant par M01 et interdisant leur réactivation sans nouvelle décision OWNER ; les autres accès Quant restent interdits.
- `MANDAT.md`, blob `7e70cc8ad2c11bf31135ba49f27c8f24862b2224` : Oracle-first, 0 EUR additionnel, séparation des projets, droits effectifs et DEV réversible.
- `ETAT.md`, blob `d95eaaa6bb68733e7bd8a007934db4de9cd822c8` : état M02 au checkpoint ; C2 NON_EXECUTED et voie Hermes–Qwen réelle non qualifiée.

## Défauts matériels des deux lanceurs historiques

- `deploy/hermes/oracle_qwen_gate.sh`, blob original `1b87f66904d81b4703e1e736e5bc94b92cba995d` :
  - lit un runtime depuis `/opt/quant-research-local-model/assets/` via sudo ;
  - exige les unités Quant actives, les arrête, puis son trap les redémarre ;
  - lance le modèle sous l'identité `ubuntu`, pas dans l'identité dédiée M02 qualifiée.
- `deploy/hermes/oracle_qwen_repair.sh`, blob original `89c883e4f24b48393aaa50b48f14a48b9de6b102` :
  - réutilise un runtime issu de l'ancien chemin Qwen couplé à Quant ;
  - arrête les unités Quant puis les redémarre dans son trap ;
  - lance également le modèle sous `ubuntu`.

Ces scripts ne sont pas compatibles avec les décisions OWNER actuellement actives. Les exécuter aujourd'hui risquerait une lecture d'artefact Quant et une réactivation interdite de services. Le constat est statique sur le contenu exact des scripts ; aucun de ces scripts n'a été exécuté pendant ce lot.

## Correction minimale

Les deux chemins historiques ont été remplacés par des stubs fail-closed :
- message `BLOCK_LEGACY_M02_QUANT_COUPLED_RUNNER` ;
- code de sortie 2 ;
- aucune commande externe, aucun accès disque hors interprétation du script, aucune requête réseau, aucun sudo, aucun état de service touché.

Le contenu historique reste disponible dans Git. Le README indique la raison du retrait et précise qu'il ne s'agit ni d'un nouveau lanceur, ni d'une qualification, ni d'une admission. Le parcours Qwen dédié 8K garde son reçu historique ; Hermes–Qwen réel reste non qualifié.

## Tests réellement exécutés

Scratch local : `/tmp/m02-retire-quant-coupled`. Aucun terminal Oracle/Mac utilisé.
- `python3 -m py_compile tests/test_legacy_m02_quant_runners.py` — PASS.
- `python3 -m unittest -v tests.test_legacy_m02_quant_runners` — 4/4 PASS.
- `bash -n deploy/hermes/oracle_qwen_gate.sh deploy/hermes/oracle_qwen_repair.sh` — PASS.
- Les deux scripts ont été lancés avec arguments fictifs et `PATH=""` : chacun retourne 2, émet le marqueur BLOCK et n'a ni stderr ni dépendance externe.
- Test statique : aucun `sudo`, `systemctl`, chemin `/opt/quant`, `curl`, `ss`, `git`, `python3` ou `kill` dans les stubs.
- Test documentaire : README explicite le retrait, le non-effet et la non-admission.

Identités des fichiers publiés :
- `oracle_qwen_gate.sh` : blob `aa0d3ed92eddb382e207dfdbb9fd0b1762998efd`, SHA-256 `d1eb5fd6047b61db037e65310b09a200ac077722c727205d751dbca0ad237e49`.
- `oracle_qwen_repair.sh` : blob `94f0b365d943e0c782adaec5a98c69d27ba98d90`, SHA-256 `daacbb07a6e836cee1d27bb32dcd8da5c17b9dfc5d965b75b2b6ebe3282b7d02`.
- `README.md` : blob `ebb2c4ffe6abbdbeb8cb263952639087b9cf0ede`, SHA-256 `ffca2794d7b2e255f520f1af15d3b81aa710deede57404abc57e72e577a9e56a`.
- `tests/test_legacy_m02_quant_runners.py` : blob `2a2147fe06a892e433886136437df7eb31ec2d47`, SHA-256 `0186a13479fd6cc380fb6a8ccc76ab5debc363093aed20792daf8f4d94fc2118`.

## Limites

Ce lot ne lance aucun modèle, ne vérifie pas l'état courant des unités sur Oracle et ne prouve pas l'absence de toute autre voie de lancement. Il ne remplace pas le lanceur nécessaire au futur essai Hermes–Qwen ; ce lanceur reste à concevoir/admettre à partir d'artefacts JARVIS-owned et d'une enveloppe dédiée. C2 reste NON_EXECUTED. Aucune modification de main, ETAT, permissions, service, données Quant ou ressource Oracle. Revue indépendante non effectuée ; PR à maintenir en DRAFT jusqu'à revue distincte.
