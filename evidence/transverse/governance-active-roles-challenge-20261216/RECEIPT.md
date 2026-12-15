# Reçu — challenge fenced Markdown du governance checker

Date : 2026-12-16  
Statut : `FAIL_SCOPE_GOVERNANCE_CHECKER_FENCED_MARKDOWN_FALSE_PASS` / `PASS_SCOPE_MINIMAL_PATCH_SCRATCH_15_OF_15` / `PARK_PR97_SHARED_BRANCH_UPDATE`.

## Canon réconcilié

Dépôt : `fahimahmedb/JARVIS`  
`main` exact : `cc8e7cb1b2cc51aa5a34253c17ab91251b92a173`  
`ETAT.md` blob : `3dc4f54505fdcbdebf4ed3acd37aa1d97c71f822`  
`MANDAT.md` blob : `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`  
`AGENTS.md` blob : `60aacdfab4617ce65fbb07360c2ab221e604d411`  
`roles/README.md` blob : `49f7fc0bedcaae8897dc6a59f411e9ae8a0521a0`.

Le dernier commit `cc8e7cb1b2cc51aa5a34253c17ab91251b92a173` ne modifie que `ETAT.md` ; MANDAT, AGENTS et le registre des rôles conservent leurs blobs. Le travail de challenge reste sans chevauchement avec ce delta.

## Candidat existant

PR [#97](https://github.com/fahimahmedb/JARVIS/pull/97), `OPEN/DRAFT`, auteur `fahimahmedb`, sans reviewer demandé ni commentaire/revue enregistrés au dernier relevé.

- Branche : `support/transverse-governance-active-roles-20261215`
- HEAD : `48313e31d3106094b906ce34e31dd162abc8937e`
- Checker : blob `3ab51e8ded9477eda01cdd2c3e3f5527dfcbf4d1`
- Tests : blob `db4cafc904c6513f13d2a724c2356196787640ad`
- Reçu initial : blob `7054d313c9aa73c61dda3f25bc0bd957ffbbda29`
- SHA base PR exposé : `8e116f53d2c149acfb7e384b2e7a4f5afac99a83`
- Comparaison contre le `main` courant : `diverged`, 24 commits en avance / 55 en retard ; merge-base `ecb3bd1cc48744cbd4b854c50d21cdda0e9eeae8`. Diff de chemins : reçu, test et checker seulement.

Aucun rebase, merge, changement de PR ou écriture sur cette branche n'a été effectué.

## Contre-exemple

La fonction `validate_active_roles` du blob candidat `3ab51e8ded9477eda01cdd2c3e3f5527dfcbf4d1` recherche les lignes de rôle et `Rotation exacte` dans le texte Markdown brut, sans exclure les blocs de code clôturés.

Témoin synthétique :
1. le tableau réel des rôles est absent ;
2. les neuf lignes attendues sont placées dans un bloc de code Markdown clôturé, présenté comme exemple archivé ;
3. la rotation attendue est placée dans ce même bloc.

Résultat observé avec la logique exacte du candidat : registre réel valide = `[]`, mais faux registre clôturé = `[]` également. Le reproducer sort `FAIL_SCOPE_GOVERNANCE_CHECKER_FENCED_MARKDOWN_FALSE_PASS` avec exit 1, ce qui confirme le faux PASS. Aucun système réel, jeton, droit ou service n'est touché.

## Correction minimale proposée

`PROPOSED_FIX.patch` (Git blob `3ac6e42429104f9ea4128a1984b6c1606b5f31a0`, SHA-256 `555dc63f209f015cf6ee04129218a61bdc9f753c44131625c3b851b0b87f05ff`) :
- ignore les blocs Markdown clôturés par backticks ou tildes avant les deux recherches ;
- traite une clôture absente de façon conservatrice : le reste du document n'est pas consommé comme registre ;
- ajoute trois tests : faux registre entièrement clôturé refusé ; exemple de rotation clôturé sans effet sur le vrai registre ; clôture tilde ignorée.

Le patch ne change ni les identifiants attendus, ni les libellés, ni l'ordre de rotation, ni les règles de skills/liens/hashes.

## Vérification réellement exécutée

CPython `3.13.5`, scratch isolé contenant le checker candidat exact, le test existant, le `roles/README.md` exact et le patch :
- reproducer candidat : exit 1 avec le faux PASS attendu ;
- `git apply --check` : exit 0 ;
- `git apply` : exit 0 ;
- `python3 -m py_compile` : exit 0 ;
- `python3 -m unittest discover -s tests -v` : 15 tests, 0 échec, 0 erreur.

Les 12 tests existants sont conservés ; trois contre-tests sont ajoutés. Il s'agit d'une suite ciblée en scratch, pas d'un checkout complet. La suite intégrale du dépôt reste NON_EXECUTED. Les processus Python ont émis un traceback non fatal du warmup tableur de l'environnement sur stderr ; les codes de sortie ci-dessus sont les résultats observés.

Empreintes SHA-256 :
- patch : `555dc63f209f015cf6ee04129218a61bdc9f753c44131625c3b851b0b87f05ff`
- reproducer : `17b2284e0e6688aa857dd80732a4f123485b0ec34c39391cf7a8a24368222a22`
- checker corrigé en scratch : `3f207143bef3a1fa2c3571d46351497b79235db2e73973bd648cc870fc0a4c0e`
- tests corrigés en scratch : `294db54ca3429f5a3e2f3ea35256426e28b9799960ff07e42bae337fd165c51f`
- sortie de vérification : SHA-256 `797146a718970d6507d67ab0239c958a4263747533c8a728bb6ff5137fc0117e`.

## Décision et limites

`PARK_PR97_SHARED_BRANCH_UPDATE` : la branche PR97 reste éloignée du `main` courant et l'activité de l'ancien fil n'est pas observable. Le correctif est donc conservé sous forme de patch et de preuve dans une branche evidence-only séparée ; il n'est pas injecté dans la branche PR97 ni dans `main`.

Aucune permission, protection GitHub, règle de branche, STOP, service, runtime, ressource Oracle, donnée Quant-Trade, dépense ou activation modifiée. Ce challenge est un résultat technique du même principal GitHub, pas une revue indépendante ni une approbation formelle.

Prochain geste : réconcilier la base PR97, appliquer le patch au candidat après vérification de la branche, puis exécuter la suite complète sur checkout complet et obtenir une revue réellement distincte.
