# M06 — consommation des preuves M04 fixtures et libération du reader (16/12/2026)

Verdict: PASS_SCOPE_M04_FIXTURE_AND_REFERENCE_RELEASE_CONSUMER_REVIEW / NO_CHANGE_REQUIRED_TO_M06_F29_STATIC_CROSSWALK / BLOCK_FULL_CHECKOUT_REGRESSION / PARK_ACTUAL_M04_BRIDGE_EXECUTION

## Sujet et base canonique

Consommation M06 de deux nouveaux reçus M04, distincte du reçu M06 antérieur sur la garde de liaison projet. Aucun test producteur rejoué.

- Main courant avant création : `7259db95e247198bc4e6ce466a7ab4d6f4b9503a`; ETAT blob `e49f69f6700e36824c2325c8f4bee82e36e79f06`. Compare main↔SHA : identical, 0 ahead / 0 behind.
- M04 candidat de liaison : `m04/controller-m03-project-binding-20261216@5ae667f920f9b87b2d24045b61520e4eb854ec7d`.
- Source contrôleur exacte : `jarvis/m04_controller.py`, blob `77450c3f3bdbb204b610fe25c7c974a6814b2a56`.
- Dépendance reader : `jarvis/github_document.py`, blob `13b895e77c469aac565068a063cf4ee0d8c9cd27`.
- Source de grant : `jarvis/memory.py`, blob `74fe8113f3512d58450d3342d33ed8cdaebd8d56`.
- Reçu M06 antérieur de consommation du garde de liaison : blob `c710f5021d49e051713b063f3b14e9687b817ed6`.

## Lot A — réparation des fixtures maintenues M04

- Branche M04 : `m04/controller-fixture-binding-repair-20261216`.
- HEAD exact vérifié : `3e9c14c53eb8b27fc4a599ec949327da163837fd`; compare SHA↔branche : identical.
- Reçu M04 : blob `7a1ef58db24a594f1132e4aae2c0c0a28c77fee1`.
- Témoin : blob `1b721c998d3aa832be325d09679dbcf0e0dc222f`.
- Terminal : blob `2c04940df15ddcadc663655af489843aa4179d29`.
- Résultat producteur rapporté : CPython 3.13.5, 6/6 assertions de signature et littéraux ; trois incompatibilités identifiées puis corrigées dans les fixtures : argument `m03_scope` absent dans size-recovery et mission-budget, littéral de projet `fixture` différent de `synthetic-p`.
- Limite : le témoin utilise une signature à corps vide et les littéraux exacts ; il ne charge pas le contrôleur complet et ne teste pas le comportement réel des méthodes. Suite maintenue complète NON_EXECUTED. L'inventaire de 17 modules produit et 26 tests est un scan statique borné, pas une preuve d'absence de dispatch dynamique.

## Lot B — libération des références reader/transport après sortie

- Branche M04 : `m04/controller-reader-reference-release-20261216`.
- HEAD exact vérifié : `b93d74c940c35dbe1834bc0ad36e0431db6d4e6e`; compare SHA↔branche : identical.
- Reçu M04 : blob `8c332ff26a134e923c8926ccb06d966740255851`.
- Témoin : blob `760b1ff8c426583481b2a8b73fb85b3f1710fb14`.
- Terminal : blob `098d9c49e557d63faeca6532bd4bd842ae41324c`.
- Source contrôleur : blob `77450c3f3bdbb204b610fe25c7c974a6814b2a56`; dépendance reader : blob `13b895e77c469aac565068a063cf4ee0d8c9cd27`.
- Résultat producteur rapporté : 5/5 contrôles de fonction + mutation control PASS sous CPython 3.13.5, Linux x86_64. Le témoin compile le nœud AST exact du contrôleur avec stubs ; après sortie, la cellule de fermeture reader est vide, reader/transport deviennent collectables et le callback échappé refuse `DOCUMENT_REVOKED`. Le contrôle muté détecte l'absence de `reader = None`.

## Challenge M06 et portée

Les deux preuves sont complémentaires et cohérentes avec la garde candidate :
- la fixture de scope est maintenant alignée sur l'argument requis et le projet synthétique indépendant ;
- le callback échappé refuse après révocation et les références détenues par la fermeture sont libérées à la sortie du contrôleur.

Elles ne démontrent toutefois pas :
- l'exécution de la suite M04 maintenue ni l'import du package complet ;
- l'exécution du binder M04 à travers le registre Hermes natif ou le chemin `find_many` ;
- la provenance/fraîcheur du statut M03, STOP/quiescence réels ou admission de projet ;
- la sécurité mémoire par zeroization, ni la durée de vie d'un callback déjà en vol au moment de la fermeture ;
- un credential réel, une route réseau, une mission réelle ou une intégration.

Les branches M04 restent divergentes et non intégrées au main courant `7259db95e247198bc4e6ce466a7ab4d6f4b9503a` : compare fixture 18 ahead / 61 behind ; compare reader-release 19 ahead / 61 behind ; merge-base commun `8066db88b244ffcc6cfc25a9bd2bf96dd130f06a`. Le contrôleur main n'est donc pas modifié par ces candidats.

## Décision M06

- `PASS_SCOPE_M04_FIXTURE_AND_REFERENCE_RELEASE_CONSUMED`.
- `NO_CHANGE_REQUIRED_TO_M06_F29_STATIC_CROSSWALK`.
- `BLOCK_FULL_CHECKOUT_REGRESSION`.
- `PARK_ACTUAL_M04_BRIDGE_EXECUTION_AND_LIVE_ROUTE_ADOPTION`.

Ces preuves réduisent deux risques bornés mais ne ferment pas le bridge F29. Skill actif inchangé ; aucun gain F29, expertise transférée, mission ou N4/N5 revendiqué.

Prochaine étape utile : M04 exécute la suite maintenue sur un checkout exact et obtient la revue distincte requise ; M06 ne reconsomme que le nouveau reçu exact du binder/registre si l'exécution native DEV et le statut M03 de confiance sont effectivement démontrés, sous admission M02 applicable.

## Limites d'autorité

Relecture statique des reçus, blobs et terminaux existants. M06 n'a exécuté aucun test dans ce lot et n'a pas rejoué les témoins M04. Aucun code, branche M04, PR, main, ETAT, permission, credential, modèle, runtime, Hermes, Oracle, Quant, projet réel, coût, STOP, activation ou intégration modifié. Pas de revue QA indépendante revendiquée.

C2 demeure STOP/NON_EXECUTED ; N4/N5 restent BLOCK. Aucune modification de `ETAT.md` : consolidation réservée au coordinateur.
