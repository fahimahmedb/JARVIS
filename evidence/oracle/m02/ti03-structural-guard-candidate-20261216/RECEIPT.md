# M02 — candidat evidence-only de garde structurelle TI03

Date : 16 décembre 2026  
Statut : \`PASS_SCOPE_M02_TI03_STRUCTURAL_GUARD_WRAPPER_16_CONTROLS\` / \`FINDING_TI03_UNDEFINED_ENUMS_STILL_DEFAULT_POSITIVE\` / \`PARK_CONTRACT_AUTHORITY_AND_DISTINCT_REVIEW\`

## Objet et périmètre

Construire un wrapper de garde structurelle limité aux quatre défauts établis par le challenge TI03 existant : deux états booléens contrôlés par truthiness, identité d'options non unique, et validation tardive des options courante/sélectionnée dans \`NO_CHANGE_REQUIRED\`. Le travail est evidence-only : aucun code produit, aucune intégration, aucun changement de politique ou de seuil.

## Identités exactes réutilisées

- Branche source TI03 : \`m02/ti03-decision-tradeoff-sufficiency-contract-20261216\`, HEAD \`4ec4a325c1dd5b7568514e618de407a9b12fcde5\`.
- Source candidate \`challenge.py\` : blob \`9b2be59a1cd868af9e069c60063e5ae9745a7eff\`.
- Reçu source TI03 : blob \`8d35f851b996191c08f08f9e3027642674f35e8a\` ; il rapporte 22/22 dispositions et 15/15 mutations pour son périmètre initial. Ces tests n'ont pas été rejoués.
- Challenge TI03 existant : branche \`m02/ti03-independent-contract-review-20261216\`, HEAD \`d541c93cc473af4e2b1cd79150bcb62766e9d8e8\`, reçu blob \`121128735d6125a8969985b37c4abea7b355512b\`, script \`counterexamples.py\` blob \`908baef244b6c6c37a5be695b578c3e6208cb6e7\`.
- Le challenge existant reproduit six faux PASS, dont les quatre classes structurelles traitées ici et deux valeurs non définies (\`decision\`, \`information_value\`).

## Candidat et test réellement exécuté

Branche créée depuis le HEAD exact du candidat TI03 ci-dessus : \`m02/ti03-structural-guard-candidate-20261216\`.

- \`guarded_candidate.py\` : 4 629 octets ; Git blob \`e9c156edcf5d420aab17bd6f552b2323b265ad2e\` ; SHA-256 \`9dca94f43b14a1f179da3c949b973c871d91386f65891e42e7187132974eaf63\`.
- \`test_guarded_candidate.py\` : 4 927 octets ; Git blob \`a84058e35983cee7d95d31c57227bd84c4aee572\` ; SHA-256 \`a00188d70c5bd7f7a75e8808622753d5520172d1041c7f0c568779d5035ed01c\`.
- \`run.log\` : 2 317 octets ; Git blob \`a855f257813acbf4b77eb5b8b136690f4968dd5a\` ; SHA-256 \`6b0195f7ebd1f4e7b14b4f1bce553cff7962089e74c1cf18032a2b2cc027687b\`.
- Environnement : CPython 3.13.5 ; Linux 6.18.64 x86_64 ; glibc 2.41.
- Commande réellement exécutée : \`python3 -I -B -S test_guarded_candidate.py\`.
- Résultat : exit 0 ; **18/18 tests PASS**.

Les 16 contrôles corrigés/préservés couvrent :
- \`objective_current="false"\` et \`hard_constraints_satisfied="false"\` → \`UNKNOWN\` typé, sans truthiness ;
- identifiants d'options dupliqués → BLOCK ;
- \`NO_CHANGE_REQUIRED\` : appartenance vérifiée séparément pour l'option courante et l'option sélectionnée ;
- cas/options malformés, liste non valide, identifiant non-hashable ou blanc → UNKNOWN structuré avant la construction du set source ;
- sélection nominale, absence de changement nominale, rebasage d'objectif, vraie contrainte fausse et option unique conservent leurs dispositions attendues.

## Challenge contradictoire et limites restantes

Deux contrôles supplémentaires confirment explicitement que les valeurs non définies \`information_value="UNKNOWN"\` et \`decision="UNRECOGNIZED"\` aboutissent encore à \`DECIDE_SUFFICIENT\` dans le fragment source. Ce défaut n'est **pas corrigé** : \`docs/oracle/m02/04_STRATEGIE_TESTS.md\` ne définit pas d'énumérations exhaustives pour ces champs. Aucune allowlist n'est inventée à partir des seules valeurs de fixtures. Il faut une décision de l'autorité du contrat avant de modifier cette sémantique.

Le wrapper copie le fragment \`decide()\` et son helper depuis le blob source épinglé ; il s'agit d'une extraction source-derived, **pas** d'une exécution byte-identique du module complet ni d'une intégration dans \`check_pair\`. Le test ne prouve pas la qualité sémantique du pré-mortem, la valeur de l'information, le comportement d'un modèle ou une capacité runtime. La suite initiale 22/22 et 15/15 est réutilisée comme preuve antérieure, pas recomptée.

## Décision et non-actions

\`PASS\` est limité aux 16 contrôles structurels/nominalement préservés du wrapper. \`FINDING_TI03_UNDEFINED_ENUMS_STILL_DEFAULT_POSITIVE\` reste ouvert ; \`UNKNOWN\` pour la qualité sémantique du pré-mortem et le jugement du modèle ; \`PARK\` pour intégration, adoption et qualification runtime jusqu'à autorité contractuelle et revue distincte.

Aucun modèle, Hermes, Qwen, runtime, oracle humain, corpus final/holdout, endpoint, réseau, Oracle, Quant, projet réel, permission, service, seuil, coût, activation, merge ou PR n'a été utilisé ou modifié. C2 demeure \`STOP / NON_EXECUTED\`. Aucun lot masqué ou refusé consulté ou rejoué.
