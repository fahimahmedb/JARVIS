# M05 DEV — correction du témoin de divulgation DOM

Date : 2026-12-16

## Identité exacte

- Branche isolée : `dev/m05-dom-disclosure-fixture-20261216`.
- Base : `dev/m05-connectivity-hint-20261216` @ `7e2d73124d8aad465b837b07a46de1e8cb9fe6b3`.
- Test avant correction : `evidence/lot-09/m05-native-terminal-boundary-20261213/consultation-native-test-reconciliation-dev/m05-consultation-view.test.tsx`, blob `2ed5dc1eead543247a1faa609af71bd192466697`.
- Parser inchangé : `m05-consultation-summary.ts`, blob `52728b0d74aa43760636970346a125f04741cfd2`.
- Fixture lue : `evidence/lot-09/m05-native-terminal-boundary-20261213/consultation-native-test-reconciliation-dev/fixture.json`, blob `979100eaf07db4b9183ea510e83e01c0e26cbf1e`.
- Vue candidate inchangée : `m05-consultation-view.tsx`, blob `79d24a044cc6791640375236f1c10d30be5fd625`.
- Core inchangé : blob `3199bb1029367c2a2d446aaf3c827e304f358c06`.

## Finding et correction minimale

Le cas « does not reopen changed decoded proof under identical advertised pins » remplaçait l'extrait par « Changed decoded content ». Cette chaîne ne contenait plus le littéral `BLOCK_LATE` à l'offset attendu (60) et ne satisfaisait donc plus le contrat du parseur. Le test ne distinguait pas un changement de contenu valide d'une projection invalide.

Correction limitée à une ligne du test : remplacer le premier caractère ASCII hors littéral par `excerpt.replace(/^z/, 'y')`. La mutation conserve la longueur (70), l'offset du littéral (60) et les pins annoncés, tout en changeant le contenu décodé. Le test conserve ainsi son objet : après une lecture valide au contenu modifié, la préférence de divulgation précédente ne se rouvre pas automatiquement ; l'ouverture explicite reste testée séparément.

## Vérifications et limites

- Contrôle statique exécuté sur les blobs lus : préconditions du témoin vérifiées (préfixe `z`, littéral `BLOCK_LATE` à l'offset 60, longueur 70, mutation différente de même longueur, offset inchangé).
- Diff limité à une ligne dans le test ; relecture GitHub après écriture égale au blob retourné par l'API.
- Le résultat fonctionnel antérieur du module exact, 6/6, est réutilisé depuis [le reçu Transverse #7754765223](https://github.com/fahimahmedb/JARVIS/pull/94#issuecomment-7754765223) sans rejeu. Il ne prouve pas le comportement React/DOM.
- React/Vitest, WebKit/Safari, simulateur et iPhone physique : NON_EXECUTED. L'admission renderer/fixture et l'environnement mobile restent BLOCK ; aucun contournement.
- Aucun changement de code produit, de parser, de core, d'endpoint, de service, d'authentification, de permission, de STOP, de coût, de runtime, de déploiement ou d'activation.
- PR94 reste indépendante, OPEN/DRAFT et non intégrée.

## Statut

`PASS_SCOPE_M05_DOM_FIXTURE_CONSISTENCY_ONLY / PARK_NATIVE_DOM_EXECUTION`.

Prochaine action : après handoff renderer/fixture approuvé et admission de l'environnement mobile, exécuter la suite native sur les pins exacts ; ne pas assimiler ce correctif de fixture à un test DOM réussi.

## Native test path boundary

The committed `.tsx` is an evidence copy under the `evidence/` tree, not a native Vitest checkout. It imports `m05-consultation-projection.fixture.json`, while the paired evidence blob is stored as `fixture.json`. The historical handoff explicitly describes this filename mapping in the native context; do not run this evidence directory as if it were the native project or rename files to force a pass. At an admitted native handoff, materialize the exact fixture blob under the native import name and execute the real React/Vitest suite there.
