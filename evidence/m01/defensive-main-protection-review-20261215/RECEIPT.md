# M01 — Revue défensive du périmètre GitHub main

Date de l'observation : 2026-12-15  
Périmètre : lecture seule de la frontière du dépôt, sans effet sur Oracle, Quant, les services ou les droits.  
Base exacte : `21bea668bde75ae85fdb42f1de5b0aac32fff471` (branche `main` au moment de la lecture).

## Résultats observés

| Contrôle | Résultat observé | Portée |
|---|---|---|
| GET `/repos/fahimahmedb/JARVIS/branches/main` | `commit.sha=21bea668bde75ae85fdb42f1de5b0aac32fff471`, `protected=false` | Aucun indicateur de protection classique sur l'objet branche retourné. |
| GET `/repos/fahimahmedb/JARVIS/commits/main` | `verification.verified=false`, `reason=unsigned` | Le commit HEAD examiné n'est pas signé. |
| GET `/repos/fahimahmedb/JARVIS/contents/.github/workflows?ref=main` | HTTP 404 `Not Found` | Aucun répertoire de workflows n'est présent à ce chemin sur ce HEAD. |
| GET `/repos/fahimahmedb/JARVIS/actions/runs?per_page=20` | `total_count=0` | Aucun run Actions retourné par cette requête. |
| GET `/repos/fahimahmedb/JARVIS/branches/main/protection` | HTTP 403 `Resource not accessible by integration` | Détail des protections non lisible par cette connexion. |
| GET `/repos/fahimahmedb/JARVIS/rulesets?per_page=100` | HTTP 403 ; fonctionnalité indisponible sur le plan courant selon GitHub | Présence/absence et contenu des rulesets restent UNKNOWN. |

## Interprétation et contre-exemple

- Fait : l'API de branche retourne `protected=false` et le commit HEAD est non signé.
- Limite : `protected=false` ne suffit pas à exclure une règle de dépôt/ruleset ; l'endpoint de rulesets est inaccessible. Il serait incorrect de conclure qu'aucune règle de protection ne s'applique.
- Le 404 sur `.github/workflows` et le compteur Actions à zéro décrivent uniquement le dépôt/HEAD et l'instant de la lecture ; ils ne prouvent pas l'absence de mécanisme externe ou de runner hors GitHub.
- Aucun indice de compromission n'est établi par ces constats.

## Décision

`PASS_SCOPE_READ_ONLY_REPO_BOUNDARY` — observations bornées enregistrées.  
`PARK_POLICY_CHANGE` — aucune modification de protection, de droits, de signature, de workflow ou de configuration n'est autorisée par ce lot. Une décision OWNER distincte serait nécessaire avant tout changement de politique.

## Exécution et effets

- Tests logiciels : NON_EXECUTED (ce lot est une lecture de configuration distante, pas une validation de code).
- Actions réellement exécutées : lectures GET GitHub uniquement ; création de cette branche documentaire et de ce reçu sur la branche dédiée.
- Aucun fichier de `main` modifié ; aucun PR créé ; aucun service, processus, compte, permission, secret, quota, coût, ressource Oracle ou état Quant touché.
- Aucun effet du lot M01 bloqué `BLOCK_ONE_SHOT_CALLER_AND_RECEIPT_INTEGRITY / PARK_NO_REARM` repris ou modifié.
- Activité physique de l'ancien chat M01 : UNKNOWN ; ce reçu ne revendique ni son arrêt ni une exclusivité globale.

## Prochaine action

Conserver le constat comme evidence-only. Ne modifier la protection de `main` qu'après décision explicite OWNER et accès de lecture/écriture aux paramètres de protection effectivement applicables.
