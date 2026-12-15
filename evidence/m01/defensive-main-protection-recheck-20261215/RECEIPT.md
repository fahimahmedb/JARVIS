# M01 — Recontrôle défensif du périmètre GitHub main

Date : 15 décembre 2026  
Rôle : M01 — Infrastructure Oracle et transport  
Périmètre : lecture seule de l'état GitHub ; aucune modification de droits, protection, workflow ou runtime.

## Base exacte

- Dépôt : `fahimahmedb/JARVIS` (privé).
- `main` au contrôle : `914ed5aa914c1c3f85d87f5ec6999484d49f43f7`.
- `ETAT.md` blob : `d95eaaa6bb68733e7bd8a007934db4de9cd822c8`.
- Recontrôle effectué après le reçu précédent `m01/defensive-main-protection-review-20261215`, dont la base était `21bea668bde75ae85fdb42f1de5b0aac32fff471`.

## Observations GET réellement exécutées

| Endpoint | Résultat observé |
|---|---|
| `GET /repos/fahimahmedb/JARVIS/branches/main` | `commit.sha=914ed5aa914c1c3f85d87f5ec6999484d49f43f7`, `protected=false` |
| `GET /repos/fahimahmedb/JARVIS/commits/914ed5aa914c1c3f85d87f5ec6999484d49f43f7` | `verification.verified=false`, `reason=unsigned` |
| `GET /repos/fahimahmedb/JARVIS/contents/.github/workflows?ref=main` | HTTP 404 `Not Found` |
| `GET /repos/fahimahmedb/JARVIS/actions/runs?per_page=100` | `total_count=0` |
| `GET /repos/fahimahmedb/JARVIS/rulesets?per_page=100` | HTTP 403 ; GitHub indique que la fonction nécessite GitHub Pro ou un dépôt public |

## Interprétation et contre-exemple

- Fait : l'objet branche courant retourne `protected=false` ; le commit HEAD est non signé ; aucun répertoire `.github/workflows` ni run Actions n'est retourné.
- Limite : l'absence de protection classique sur l'objet branche ne permet pas d'exclure des règles de dépôt/rulesets. L'endpoint rulesets est inaccessible (403) ; présence et contenu restent `UNKNOWN`.
- Le 404 et `total_count=0` ne démontrent pas l'absence de contrôles externes ou de runners hors GitHub.
- Aucun indice de compromission n'est établi par ces observations.

## Verdict

- `PASS_SCOPE_READ_ONLY_MAIN_PROTECTION_RECHECK` — état observé au HEAD exact ci-dessus.
- `PARK_POLICY_CHANGE` — aucune modification de protection, de droits, de signature ou de workflow n'a été effectuée ni tentée.

## Exécution et effets

- Tests logiciels : `NON_APPLICABLE` ; il s'agit d'une lecture de configuration distante, pas d'un test de code.
- Tests exécutés : aucun.
- Lectures GET uniquement pour l'état du dépôt.
- Une branche evidence-only et ce reçu ont été créés ; `main`, `ETAT.md`, les permissions, les protections, les workflows, les services, Oracle et Quant n'ont pas été modifiés.
- Aucun accès hôte, secret, modèle, coût ou effet partagé utilisé.

## Reprise

Conserver le constat comme evidence-only. Ne changer aucune politique ou permission sans décision OWNER distincte et accès effectif aux paramètres concernés. Les règlesets restent `UNKNOWN` ; ne pas convertir ce résultat en affirmation d'absence de règles.
