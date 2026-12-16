# Transverse — revue de la dépendance systemd M01 PR #101

Date : 16 décembre 2026

**Verdict :** `PASS_SCOPE_DIRECT_UNIT_DEPENDENCY_SEMANTICS` / `NO_CHANGE_REQUIRED_DIRECT_DEPENDENCY` / `PARK_PR101_INTEGRATION_PENDING_MAIN_REFRESH_AND_RUNTIME_ADMISSION`.

## Identités exactes

- Base de revue evidence-only : `main@145d75fae0bf186dba8513878f3a77cf1e903da2`.
- PR #101 : branche `m01/systemd-requisite-guard-20261216`, HEAD `bc6d8b8f2929a4e708b822c7e447108290ced89e`, OPEN/DRAFT.
- Base historique PR : `8066db88b244ffcc6cfc25a9bd2bf96dd130f06a`.
- Compare au main courant : 8 commits ahead / 76 behind ; `mergeable=false`, `mergeable_state=dirty`.
- Service main : blob `e51f3c0b0c79c14136cf5a3c15171c80fdeea22b`.
- Service candidat : blob `b3f65fccc6a8e5fd0e68586d4ad6d53a6ac86187`.
- Timer main et candidat : blob identique `0e25a087894f8f706ddac059f0e830633ba0b5ed`.
- Reçu M01 : blob `ddba79b9593232f21d3a88d48d0a5e6a0a076a1c`, test `5724c552f43a2b84c587836482d40739348f7bbf`, sortie `51eb8b851c47b38752aa7f3255e3d0aab47110bc`.

## Challenge sémantique indépendant

Le seul changement de configuration est :

`Requires=quant-local-model.service` → `Requisite=quant-local-model.service`.

La ligne `After=quant-local-model.service` est conservée. Le timer n'est pas modifié. Les autres directives du service candidat sont byte-identiques à la baseline source consultée.

La documentation officielle systemd consultée, version affichée 262, confirme :
- `Requires=` active les unités listées lorsque l'unité configurante est activée.
- `Requisite=` ne démarre pas les unités listées ; si elles ne sont pas déjà démarrées, le démarrage de l'unité configurante échoue immédiatement.
- `Requisite=` ne crée pas d'ordre de démarrage ; il faut donc l'associer à `After=`.

Source primaire : https://www.freedesktop.org/software/systemd/man/latest/systemd.unit, lignes 187–199. La sémantique correspond au changement candidat. Le fait que `After=` soit conservé est important.

## Preuves et limites

Le reçu M01 rapporte un test scratch sur systemd `257.9-1~deb13u1` : politique candidat PASS, contre-exemple baseline Requires BLOCKED, `systemd-analyze verify` PASS sur candidat et baseline, hardening préservé. Le script publié ne fait que copier les unités, greper la politique et lancer `systemd-analyze verify`. Aucun `systemctl` ni transaction de démarrage n'est exécuté.

**Fait :** la sémantique systemd documentée justifie la correction du pull-in direct dans cette unité.  
**Limite :** le test n'est pas une transaction systemd sur Oracle et ne prouve pas l'absence d'autres chemins d'activation du modèle. `Requisite=` vérifie le prérequis au démarrage ; il ne garantit pas que le service requis reste actif pendant toute l'exécution du oneshot. Le reçu M01 expose correctement cette limite.

## Décision

`NO_CHANGE_REQUIRED_DIRECT_DEPENDENCY` : aucun défaut sémantique identifié dans le remplacement direct `Requires` → `Requisite` avec `After` conservé.

`PARK_PR101_INTEGRATION_PENDING_MAIN_REFRESH_AND_RUNTIME_ADMISSION` : la branche est 76 commits derrière et GitHub la signale dirty. Aucune rebase, installation, activation ou fusion par Transverse. Le titulaire M01 et le coordinateur doivent réconcilier la branche au main courant ; l'OWNER reste seul à décider d'une éventuelle transaction sur Oracle/Quant.

Aucun test rejoué, aucun fichier M01, PR101, main, ETAT, service, timer, processus, modèle, Oracle, Quant, permission, token, coût, STOP ou activation modifié.