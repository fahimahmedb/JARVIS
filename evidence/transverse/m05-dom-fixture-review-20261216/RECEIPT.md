# Reçu — challenge statique transverse du témoin DOM M05

Date : 2026-12-16
Statut : `PASS_SCOPE_STATIC_FIXTURE_CONSISTENCY` / `NO_CHANGE_REQUIRED_FOR_ONE_LINE_TEST_FIX` / `PARK_NATIVE_DOM_EXECUTION`.

## Identités exactes

- Main de base : `2899629177c218c760f2e353764dc4996dee3beb`.
- Branche M05 inspectée : `dev/m05-dom-disclosure-fixture-20261216`.
- Commit de correction du test : `4782ea7c232d8e1dd4ffb5edcc54654b8fe28f6a`.
- Commit de reçu M05 : `11dd6aa350ed88bdbb0da9036c455ca447c7fabb`.
- Reçu M05 : blob `46e0697bb45c477fb34a31ba3bf9a15bda3a75a9`.
- Test avant correction : blob `2ed5dc1eead543247a1faa609af71bd192466697`.
- Test après correction : blob `695dd7bd7ddb41c9d0736a730ef0abca48adbdd0`.
- Parser inchangé : blob `52728b0d74aa43760636970346a125f04741cfd2`.
- Vue inchangée : blob `79d24a044cc6791640375236f1c10d30be5fd625`.
- Core inchangé : blob `3199bb1029367c2a2d446aaf3c827e304f358c06`.
- Fixture : blob `979100eaf07db4b9183ea510e83e01c0e26cbf1e`.

## Challenge exécuté sur les blobs lus

La seule ligne modifiée du test est le remplacement de la chaîne invalide par :
`excerpt.replace(/^z/, 'y')`.

Le témoin exact a été lu et décodé :
- extrait initial : 70 caractères ;
- extrait muté : 70 caractères ;
- premier caractère : `z` → `y` ;
- offset de `BLOCK_LATE` avant/après : 60 ;
- `column` : 16402 ; `excerpt_start_column` : 16342 ; écart : 60 ;
- intervalle d'octets : 16352–16422, soit 70 octets pour cet extrait ASCII.

Contrôle statique contre le parser exact :
- le début d'extrait attendu reste `max(1, column - 60) = 16342` ;
- le littéral recherché reste au décalage `column - excerpt_start_column = 60` ;
- la mutation ASCII d'un caractère conserve le nombre de caractères et la longueur UTF-8 exigés par `validByteSpan` ;
- les autres métadonnées de pagination, de ligne et de source restent inchangées.

La vue calcule le fingerprint sur `JSON.stringify(document)`, puis SHA-256. `disclosureIdentity` inclut ce fingerprint et `receiveConsultation` efface la préférence si l'identité change. Le scénario du test — masquer le détail brut après changement, puis permettre une réouverture explicite — est donc cohérent avec les sources exactes inspectées.

## Limites et verdict

- `NO_CHANGE_REQUIRED_FOR_ONE_LINE_TEST_FIX` dans le périmètre statique.
- Aucun test React/Vitest ou parser TypeScript n'a été exécuté par Transverse ; aucun résultat M05 antérieur 6/6 n'est réattribué.
- Le fichier de test dans `evidence/` importe `m05-consultation-projection.fixture.json`, tandis que la fixture archivée est nommée `fixture.json`. Le reçu M05 décrit cette frontière de matérialisation : ne pas exécuter le dossier de preuves comme checkout natif ni renommer artificiellement la fixture.
- React/Vitest, WebKit/Safari, simulateur et iPhone physique restent NON_EXECUTED / UNKNOWN ; admission native/mobile BLOCK. Le correctif de fixture n'est pas un test DOM réussi.
- Même principal GitHub pour l'auteur M05 et le challenge ; pas de revue indépendante d'identité ni d'approbation formelle.
- Aucun changement de la branche M05, du parser, du core, de PR94, de main, ETAT, permission, endpoint, service, auth, Oracle, Quant, STOP, coût, runtime, déploiement ou activation.

Prochain geste : M05 conserve la propriété du handoff ; après admission et matérialisation exacte de la fixture sous le nom importé, exécuter la vraie suite React/Vitest. Aucun rejeu avant ces préconditions.
