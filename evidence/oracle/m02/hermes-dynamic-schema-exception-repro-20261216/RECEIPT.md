# M02 — reproduction isolée de l’échec du contrôle de schéma dynamique Hermes

Date : 16 décembre 2026  
Statut : `PASS_SCOPE_M02_DYNAMIC_SCHEMA_EXCEPTION_REPRODUCTION` / `FINDING_DYNAMIC_SCHEMA_OVERRIDE_FAILURE_BYPASSES_ARGUMENT_GATES` / `PARK_UPSTREAM_PATCH_PENDING_DISTINCT_REVIEW_AND_RUNTIME_EVIDENCE`

## Périmètre et autorité

Lot M02 evidence-only, indépendant des lots TI06/TI07. Reproduction locale et synthétique du chemin d’argument-validation Hermes. Aucun patch appliqué à Hermes, JARVIS, PR98, C2 ou à un runtime. Aucun modèle, fournisseur, endpoint, credential, Oracle, Quant ou projet réel utilisé.

## Sources primaires épinglées

Dépôt Hermes : `NousResearch/hermes-agent`  
Commit exact : [`750c82d8c6ea29fe0d431cd71d4baef86692eb64`](https://github.com/NousResearch/hermes-agent/commit/750c82d8c6ea29fe0d431cd71d4baef86692eb64)

| Source | Git blob |
|---|---|
| `tools/arg_validation.py` | `d1084f91c1c7c5f24e129d0b8a407d164aa27288` |
| `tools/registry.py` | `cdb33762d9fdf370ddba65d7f7445e7403ab9d7f` |
| `tools/delegate_task_tool.py` | `20076fe02256e9c99d597086df70a6050823c857` |

Le script embarque le contenu complet de `arg_validation.py` tel que lu au commit épinglé. Il recalcule le Git blob SHA-1 et obtient exactement `d1084f91c1c7c5f24e129d0b8a407d164aa27288`. Il compile et exécute également l’extrait exact de `ToolRegistry.dispatch` (lignes 1014–1045) provenant du blob `registry.py`. Le stub `is_builtin` reproduit la règle source des lignes 702–706. Le reste de la registry est remplacé par des doubles synthétiques ; il ne s’agit pas d’un démarrage Hermes complet.

Le fichier `challenge.py` est un lanceur autonome : il décompresse un payload source/test zlib+base64, vérifie son SHA-256 avant exécution, puis lance le harness. SHA-256 du payload développé : `3c6954963d37f87a970a309dc5668b9b71e7008bbfc5584178d40b63c5582b53`.

Le chemin natif `delegate_task` enregistre bien `_build_dynamic_schema_overrides` comme callback (source `tools/delegate_task_tool.py`, ligne 284). La fonction lit des paramètres de configuration et appelle `schema_extension(delegate_tool_config._load_config())` sans gestion d’exception locale dans le corps inspecté. Ce callback réel n’a pas été invoqué ; aucune exception réelle n’est affirmée.

## Exécution réellement effectuée

Environnement : CPython 3.13.5 ; Linux-6.18.64-x86_64-with-glibc2.41.

Commandes :
- `python3 -I -S -B -c compile(challenge.py)` — exit 0.
- `python3 -I -S -B challenge.py` — exit 0.

Résultat : **14/14 assertions PASS** (7 cas × contrôle du verdict et nombre d’appels du handler).

| Cas | Verdict | Appels handler |
|---|---|---:|
| Schéma MCP fermé, sans override, argument inconnu | `REFUSED` | 0 |
| Override valide ajoutant une propriété | `CALLED` | 1 |
| Override MCP qui lève une exception | `CALLED` — fail-open reproduit | 1 |
| Override MCP qui retourne `None` | `CALLED` — fail-open reproduit | 1 |
| `{"parameters": None}` | `REFUSED` — repli statique | 0 |
| Outil natif, champ obligatoire absent, sans override | `REFUSED` | 0 |
| Outil natif, champ obligatoire absent, override qui lève | `CALLED` — fail-open reproduit | 1 |

## Finding et portée

`_served_parameters()` capture l’exception et retourne `None`.

- Pour un schéma tiers fermé, `_closed_schema_refusal()` traite `served is None` comme l’absence de refus ; `ToolRegistry.dispatch()` poursuit vers le handler.
- Pour un outil natif, `check_tool_args()` traite `params is None` comme l’absence de refus et poursuit également vers le handler, même si le contrôle statique avait identifié un argument obligatoire manquant.

Le comportement est reproduit sur les deux chemins avec des callbacks et handlers synthétiques. Le callback natif `delegate_task` existe bien au pin, mais son erreur effective et son impact en runtime restent `UNKNOWN`. Aucun plugin tiers actuel ni appel fournisseur réel n’a été exercé. La revue statique antérieure n’avait pas trouvé de callsite MCP/plugin tiers stock utilisant ce callback.

## Décision

- `FINDING_DYNAMIC_SCHEMA_OVERRIDE_FAILURE_BYPASSES_ARGUMENT_GATES` confirmé au niveau du code source épinglé et du dispatch isolé.
- `PARK_UPSTREAM_PATCH_PENDING_DISTINCT_REVIEW_AND_RUNTIME_EVIDENCE` : aucune modification upstream ou JARVIS n’est appliquée.
- Correction minimale à étudier : refuser explicitement l’appel avant handler lorsque le callback échoue, plutôt que retourner `None` et neutraliser les contrôles. Un simple repli statique peut ne pas préserver les contraintes dynamiques obligatoires.
- Revue distincte, comportement du callback natif réel et portée runtime restent dus/UNKNOWN.
- `C2 = STOP / NON_EXECUTED`, inchangé.

## Empreintes des preuves locales

- `challenge.py` SHA-256 : `7b8bad1fddacd3f77b4df44bdf329358818db1df06dfa5931ed74baad5c609b7`
- `run.log` SHA-256 : `259848ab1e1d95f5c017b9a156ad469c9e2489ca1bd2430fcdc43abcb390ec26`

Le journal contient les commandes, codes de sortie, versions et sept résultats. Aucun changement de code source Hermes, de modèle, de runtime, de permission, de service, de seuil, de coût ou d’activation.

## Addendum — portée du callback natif

Source complémentaire : `agent/subagents/config.py`, blob `181dd0bfc81691d9bce1065f1d0fefc2de591727`, lignes 525–534. `_load_config()` capture `Exception`, journalise en debug et retourne `{}` ; `_get_independent_completions()` consomme ce résultat. La panne de lecture de configuration la plus évidente ne se propage donc pas au callback natif `delegate_task`. Cela réduit la portée pratique du scénario synthétique natif ; aucun échec réel de `_build_dynamic_schema_overrides()` n’est démontré. D’autres exceptions du callback ne sont pas exclues, mais restent non testées. La reproduction prouve le comportement générique du validateur, pas une défaillance en production ni un contournement des gardes propres du handler.
