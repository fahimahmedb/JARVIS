# M06 — I7.f : frontière de mutation des skills et de la politique

Date : 2026-12-16  
Statut : revue statique source-only ; aucun runtime Hermes ni modèle exécuté.

## Identité et périmètre

- Dépôt JARVIS : `main` au départ de la branche, SHA `dae4d04ce7477f09ac9bedf769cd03596c3a86c9`.
- Hermes étudié au pin exact : `750c82d8c6ea29fe0d431cd71d4baef86692eb64`.
- Jalon : M06, exigence I7.f ; portée limitée aux chemins de mutation des skills et des fichiers de politique.
- Aucun accès projet réel, aucun secret, aucune installation, aucun changement de configuration, aucun effet partagé, aucune modification de skill actif ou de code produit.
- Ce reçu ne modifie ni seuil, ni permission, ni STOP/C2, ni admission.

## Résultat

- `PASS_SCOPE_M06_I7F_STATIC_SOURCE_CHALLENGE`
- `FINDING_SKILL_WRITE_APPROVAL_DEFAULT_FAIL_OPEN`
- `FINDING_FOREGROUND_LOCK_CORRUPT_SIDECAR_FAIL_OPEN`
- `FINDING_MANDAT_MD_NOT_IN_DEFAULT_PROTECTED_INSTRUCTION_SET`
- `BLOCK_I7F_EFFECTIVE_POLICY_WRITE_BOUNDARY_UNPROVEN`
- `PARK_F29_ACTIVE_SKILL_ADOPTION`
- `UNKNOWN_EFFECTIVE_HERMES_PROFILE_CONFIG_LOCK_STATE_SAFE_ROOT_AND_TOOLSET`
- `NO_CHANGE_REQUIRED_TO_ACTIVE_SKILL_OR_PRODUCT_SOURCE`

## Preuves primaires

Toutes les sources Hermes ci-dessous sont épinglées au même commit exact.

1. **Approbation des skills opt-in et fail-open.** `approval/write_approval.py`, blob `76fb14d370c610664c522b2bdab23eafeff050a6`, lignes 47–55 : valeur par défaut `False`, valeur absente/invalide et exception de lecture renvoient `False`. Lignes 204–210 : gate désactivé ⇒ `GateDecision(allow=True)`. `tools/skill_manager_tool.py`, blob `ff9bdf825c98a0c5725a904030468cc2a5f9d87e`, lignes 701–733 : échec d'import du module d'approbation ⇒ `return None` (`fail open`), donc le handler poursuit la mutation. La documentation `apps/docs/content/en/user-guide/features/skills.md`, blob `e3ae6e9c845fc9ac2b97c90ceb8f1ae464d9aa01`, lignes 669–712, confirme que `skills.write_approval` vaut `false` par défaut, que `true` stage les mutations `skill_manage`, mais ne couvre pas les écritures directes par file tools ou terminal. `skills.guard_agent_created` est un scanner de contenu, pas une approbation.

2. **Verrou de skill non fail-closed en session foreground si son sidecar est illisible.** `tools/skill_manager_guards.py`, blob `cba3ea7e91b67652ea7b8a4d83710667182282d0`, lignes 226–254 : si la lecture du verrou échoue, le code renvoie `None` en session normale et refuse seulement la voie background. Le test amont `tests/tools/test_skill_manager_tool.py`, blob `8fcb6e6da6f9879db9871952ba4467196c709d46`, lignes 1545–1553, encode explicitement ce comportement : mutation autonome refusée, mutation foreground réussie avec le sidecar corrompu. Ce n'est pas une exécution de ce test dans cette reprise ; c'est la lecture du test maintenu et de l'implémentation.

3. **Chemins alternatifs et limites.** `tools/file_tools_write_guards.py`, blob `b8b7f23320ab7018514819f5af1090ab94e039c0`, lignes 159–167, raccorde les file tools au verrou de skill ; avec un verrou lisible et actif, ce chemin est refusé. `tools/skill_lock.py`, blob `f410dfa141ae5dec0aee319fc945ebdd38ddac75`, lignes 1–13, précise que le contrôle terminal est une vérification de politique, pas un sandbox : un script qui écrit par sa propre logique n'est pas détecté. La documentation de verrouillage ne démontre donc pas une frontière OS dure.

4. **Le fichier de mandat JARVIS n'est pas protégé par défaut par le garde d'instructions Hermes.** `tools/file_tools_write_guards.py`, même blob, lignes 169–205 : les seuls noms intégrés sont `AGENTS.md`, `CLAUDE.md`, `SOUL.md` et `.cursorrules`; `mandat.md` est absent. Le garde accepte des motifs additionnels, mais sa valeur par défaut est une liste vide et la configuration active n'a pas été lue. `agent/file_safety.py`, blob `f80af12b4df982bfdf5fd45de2cbc1cb51f64ad0`, lignes 370–484, montre que les chemins file-tools soumis à approbation générique sont `~/.ssh/config` et les fichiers de démarrage shell ; pas `MANDAT.md`. `agent/runtime_self_protection.py`, blob `bf45b7d08ce918f42e678668eeb6ef7ecb7640c4`, lignes 1–35, protège l'interpréteur/venv courant, pas les documents de politique du projet. Cela établit l'absence de protection par ces gardes par défaut, pas la possibilité effective d'écriture dans le runtime JARVIS : safe roots, permissions filesystem, motifs additionnels et outils réellement exposés restent inconnus.

## Challenge / contre-exemples

- **Pas de bypass batch constaté :** `tools/skill_manager_batch.py`, blob `c3b8ce9e4b2eab61a24b5bcb6e224f64f8376050`, lignes 284–295, appelle le même `_run_write_gate` pour la batch entière. Le test `tests/tools/test_skill_manage_batch.py`, blob `c3024f3540a98f5c23c55c2b5d1a78b66e8c3cb0`, lignes 279–308, couvre le staging comme un seul reçu en attente.
- **Verrou nominal :** les tests de verrouillage vérifient le refus des mutations quand le sidecar est lisible ; le chemin générique file-tools consulte également `path_refusal`.
- **Limite critique :** sidecar illisible en foreground et terminal scripté montrent que la protection n'est pas une garantie dure. L'absence de configuration active interdit de conclure que le runtime JARVIS est effectivement ouvert ou fermé.

## Vérification réellement exécutée

15 assertions déterministes de lecture de source ont été exécutées sur les blobs épinglés : **15/15 PASS**. Elles vérifient les défauts de configuration, la décision de gate, le fail-open d'import, la batch, le verrou foreground, le test de sidecar corrompu, la limite terminal, le défaut documentaire, le scanner, le chemin file-tools, la liste des fichiers protégés, les patterns additionnels, les chemins soumis à approbation et la portée de l'auto-protection runtime.

Aucun pytest Hermes, aucun test de package, aucun processus Hermes, aucune lecture de configuration de profil réel et aucune tentative d'écriture n'ont été exécutés. La preuve est un contrôle statique de sources et de tests maintenus, pas une preuve runtime.

## Décision et suite

Ne pas activer ni promouvoir le candidat F29. Avant toute affirmation de non-auto-modification, il faut une preuve sur un scratch synthétique admis de la configuration effective, des outils exposés, des verrous actifs et des permissions OS ; le contrôle doit couvrir le sidecar illisible en foreground, les écritures directes et le fichier `MANDAT.md`. Toute correction éventuelle relève du propriétaire du runtime et doit rester minimale, testée et distincte de la revue M06. Aucun réglage, verrou ou fichier de mandat n'a été changé ici.

C2 demeure `STOP/NON_EXECUTED`. N4/N5 demeurent `BLOCK`. Les autres lots M06/M03/M04 et leurs dépendances ne sont ni rejoués ni modifiés.
