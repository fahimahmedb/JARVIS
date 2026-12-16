# M01 — revue statique du chemin CLI de reprise STOP (DEV only)

Date : 16 décembre 2026

**Statut :** `FINDING_CODE_PATH_CAN_CLEAR_GLOBAL_STOP` / `UNKNOWN_EFFECTIVE_REACHABILITY` / `PARK_NO_STOP_CHANGE`

## Sujet exact et pins

- Dépôt : `fahimahmedb/JARVIS`
- `main` au début de la revue : `96195db35b1f5fdc9ee4fe76880913005af80ae5`
- Mandat : `MANDAT.md` blob `7e70cc8ad2c11bf31135ba49f27c8f24862b2224` ; il exige le respect des STOP globaux et par projet et interdit de contourner les refus.
- Entrée Oracle : `jarvis/oracle_wake.py` blob `35da234b86bf998ad9cf39df48ac7fcfb01b1dd7`.
- État durable : `jarvis/core.py` blob `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`.
- Unité systemd : `deploy/systemd/jarvis-oracle.service` blob `e51f3c0b0c79c14136cf5a3c15171c80fdeea22b`.
- Outils exposés au modèle : `jarvis/tools.py` blob `a70f72172a78d96e9d5f4e64d5d3599b2d87f2f7`.

## Faits observés dans les sources

1. `jarvis/oracle_wake.py` accepte les sous-commandes `init`, `wake`, `status`, `stop` et `resume`. Après `require_target()`, la branche `resume` atteint le même appel que `stop` avec `value=False` : `store.stop(value=args.command=="stop")`.
2. `require_target()` borne l'exécution à l'hôte `quant-p0-targer`, architecture `aarch64`, UID non-root nommé `jarvis`, release exacte root-owned non inscriptible et répertoire `/var/lib/jarvis` possédé par cet UID avec permissions privées. Cette fonction ne vérifie pas une approbation OWNER distincte pour `resume`.
3. Dans `jarvis/core.py`, `Store.stop(project=None, value=True)` écrit `control.stopped=int(value)` et émet l'événement `RESUME` quand `value=False`. Aucun contrôle d'identité OWNER n'est effectué dans cette méthode.
4. L'unité systemd fixe `ExecStart` à la sous-commande `wake`, pas `resume`. Elle utilise `User=jarvis`, `StateDirectoryMode=0700`, `NoNewPrivileges=yes`, `CapabilityBoundingSet=` et les restrictions de sandbox présentes dans le fichier.
5. Le `ToolBroker` ne publie que des outils de lecture/vérification ; `stop` et `resume` ne figurent pas dans `TOOL_NAMES` ni `SUPPORTED_TOOLS`.

## Challenge et contre-indices

- Le timer et l'unité systemd actuellement versionnés ne déclenchent pas eux-mêmes `resume` : leur `ExecStart` est épinglé à `wake`.
- Le modèle ne dispose pas d'un outil `resume` via le `ToolBroker`.
- Le chemin CLI reste néanmoins présent. Son invocation exige le contexte d'exécution `jarvis` décrit plus haut. L'accès effectif à ce compte (shell/login, SSH, sudo ou autre appelant local) n'a pas été inspecté ; aucun accès non-OWNER n'est démontré.
- Aucune conclusion n'est faite sur l'état live de l'hôte ou sur l'existence d'un processus capable d'appeler cette sous-commande.

## Conclusion bornée

Un chemin de code peut effacer le STOP global si `oracle_wake resume` est exécuté sous l'identité `jarvis`. La séparation d'autorité OWNER n'est pas implémentée dans ce chemin applicatif. En revanche, la voie systemd configurée et le ToolBroker n'exposent pas cette commande. La possibilité qu'un acteur non-OWNER puisse l'invoquer reste donc **UNKNOWN** : ce lot ne démontre pas un contournement effectif.

## Décision et effets

- `PARK_NO_STOP_CHANGE` : conserver tous les STOP. Ne pas invoquer `resume`, ne pas modifier la valeur du STOP et ne pas tester la commande sur l'hôte.
- Revue statique uniquement. Aucun test automatisé exécuté ; aucun PASS de test revendiqué.
- Aucun `systemctl`, Oracle, Quant, service, processus, shell distant, compte, droit, permission, token, secret, configuration ou ressource touché.
- Aucun changement de code ni de mandat. Cette preuve ne modifie pas PR #101 et ne requalifie pas l'inventaire Quant déjà publié.

**Prochaine action :** aucune action live dans ce lot. L'accessibilité effective du compte `jarvis` et l'autorité d'une éventuelle invocation restent UNKNOWN ; ne pas élargir les accès pour les vérifier. Toute évolution du chemin CLI doit préserver le STOP et faire l'objet d'une décision distincte dans le mandat effectif.
