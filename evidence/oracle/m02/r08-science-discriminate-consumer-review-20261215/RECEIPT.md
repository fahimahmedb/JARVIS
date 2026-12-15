# M02 — revue du contrat consommateur R08 `science.discriminate`

Date : 2026-12-15  
Verdict : `PASS_SCOPE_M02_R08_CONSUMER_CONTRACT_REVIEW` / `NO_CHANGE_REQUIRED_FOR_INPUT_TYPE_CONTRACT` / `UNKNOWN_EXACT_RUNNER_EXECUTION_PROVENANCE` / `PARK_SOURCE_INTEGRATION_AND_ADOPTION`.

## Canon et sujet exact

- JARVIS main au début de la revue : `da8ee71bb17528155e2f21024c300ca080f60068`.
- ETAT blob au début de la revue : `4343f0edff68b5e7163870fe77bde6aa0056475a`.
- Branche R08 support : `support/r08-science-discriminate-input-shape-20261215`, HEAD vérifié `876b2775618ddc5e0adcb5092f1e960509d8e025`.
- Comparaison main→support : 3 commits propres à R08 / 14 commits de retard ; les 11 chemins du diff sont tous des artefacts sous `evidence/r08/science-discriminate-input-shape-20261215/`. Aucun fichier source Astra, main, ETAT ou consommateur n'est modifié par cette branche.

## Sources exactes examinées

- Astra III snapshot annoncé par R08 : `44661d5efa3892cd41492a4eeab87c9da9242ea4`.
- `science.py` baseline, Git blob `71a281f1179d338ce9fe873266b0b865b94824fa`.
- `strategy.py` helper, Git blob `37b5a6e3e5b631ede7cb9b7160a07f8571165e9e`.
- Tests source existants, blob `4c02a6fdab963d40f4192c361396cff6ae5bfdaa`.
- Patch candidat R08, blob `220604f277f6cac1cae688257813daa7ed70a891`.
- Nouveau test R08, blob `998177bdea81b9394afc038e593149516a89c6bc`.
- Addendum de provenance R08, blob `88e8b220d6aa16f659633594220d5e23b6d95008`.
- Runner R08 exact, blob `22980649713d4b1d764f0f729143838a13da236c`.
- Terminal R08 rapportant 5/5, blob `c171211148d97998fe88ad36353614cef7597900`.
- Manifeste SHA-256 R08, blob `9340d8c3af5775250495bb273237ffebc0b26b23`.
- Recheck M06 ultérieur : commit `9556107696b3fbcf23b9fc76d7462ccb85721bc9`, reçu blob `52e94a629575be99c11e847aba3d10d589560f01`, commentaire #7752660384.

## Revue du contrat — résultat M02

Dans le code source exact :

1. `predict(equations, intervention)` exige `type(equations) is dict`.
2. `discriminate(models, ...)` exige déjà que le conteneur externe `models` soit un `dict` exact.
3. Chaque valeur de `models` est ensuite transmise à `predict`, qui refuse déjà tout modèle qui n'est pas un `dict` exact.
4. Avant cet appel, la baseline lit `next(iter(models.values())).keys()`, puis appelle `.keys()` sur toutes les valeurs. Une valeur `None` ou un autre objet non-dictionnaire peut donc provoquer un `AttributeError` prématuré, avant le refus contrôlé de `predict`.

Le garde proposé par R08 :

```python
require(all(type(m) is dict for m in models.values()))
```

placé juste avant le premier accès `.keys()`, est cohérent avec le contrat effectif de `predict`. Il ne rejette aucune forme qui aurait été acceptée jusqu'au bout par la baseline : les sous-classes de `dict` et autres mappings étaient déjà refusés par `predict`. Il transforme seulement le plantage prématuré en `ValueError` contrôlé, via le helper `require`.

Le fichier de test versionné couvre : `None` en première position, `None` après un modèle valide, liste, sous-classe de `dict`, et entrée valide conservant `execution_authorized=False`. Le test source historique utilise également des modèles dictionnaires ordinaires. Aucun contre-exemple valide à l'exigence de type exacte n'a été identifié dans le contrat source examiné.

Décision M02 sur le contrat : `PASS_SCOPE_M02_R08_CONSUMER_CONTRACT_REVIEW` ; `NO_CHANGE_REQUIRED_FOR_INPUT_TYPE_CONTRACT`. Le garde minimal est justifié. Cette revue ne réalise pas l'intégration : R08 demeure propriétaire de sa source et de ses tests.

## Challenge de provenance — résultat distinct

Le terminal archivé rapporte 5 tests / 5 PASS et exit 0. Le fichier de test versionné et son blob sont identifiés. Cependant, le runner actuellement commité ne peut pas produire ce terminal dans son état exact :

- Le runner exact a été récupéré par GitHub et son Git blob SHA-1 recalculé en Python : `22980649713d4b1d764f0f729143838a13da236c`, correspondant au blob GitHub.
- SHA-256 recalculé en Python : `a542ceef7b280b67b425ca475f99ac10686a41813031c8baf6e13439cdd8d634`.
- Le manifeste `PROVENANCE_SHA256SUMS` attend à la place `ecaf38f3779ed31d8ed7867026cac91db36c72235a6d37fbfa300b744c739dde` pour ce runner.
- Test réellement exécuté par M02 : `ast.parse` sur les octets textuels du runner exact, après vérification de son Git blob SHA-1 et de son SHA-256.
- Résultat : `SyntaxError: unmatched ')'`, ligne 56, offset 58.

Le terminal 5/5 ne consigne pas le hash du runner. Il peut provenir d'une version antérieure valide, mais cette hypothèse n'est pas prouvée. Le résultat 5/5 reste rapporté ; son lien avec le runner actuellement commité est `UNKNOWN`. Cette anomalie n'invalide pas le contrat du garde.

L'exécution du runner R08 n'a pas été rejouée par M02. Le constat syntaxique est confirmé indépendamment et concorde avec le recheck M06 #7752660384. Le runner ne doit pas être utilisé en l'état. R08 doit corriger le runner et son manifeste, puis fournir un terminal lié aux octets exacts ou la version exacte du runner qui a produit le terminal existant.

## Limites, décisions et exclusions

- `PARK_SOURCE_INTEGRATION_AND_ADOPTION` : le patch reste un candidat ; aucun fichier source Astra n'a été modifié par M02.
- `UNKNOWN_EXACT_RUNNER_EXECUTION_PROVENANCE` : le 5/5 archivé n'est pas lié au runner exact actuellement commité.
- Le candidat R09 de réutilisation call-local ne devient pas adoptable par cette revue : l'intégration du garde dans la source propriétaire et la consommation effective par un parcours de mission admissible restent non démontrées.
- La restriction ETAT §R09 `PARK_END_TO_END_BENCHMARK` / `PARK_PERFORMANCE_MEASUREMENT` reste inchangée ; aucun nouveau benchmark, test, patch ou instrument R09 n'a été exécuté.
- C2 : statut existant `NON_EXECUTED`, aucun artefact, code, reçu ou exécution C2 inspecté. Lot masqué non consulté.
- Aucun modèle, runtime Hermes/Qwen, service, Oracle, Quant, projet réel, permission, dépense, activation ou effet partagé. Aucun accès ou droit ajouté.
- Aucun niveau N4/N5, gain F29, causalité réelle, performance mission ou qualification de production n'est revendiqué.

Prochaine action précise : R08 répare le runner/manifeste et intègre le garde ainsi que la régression dans sa branche source propriétaire ; M02 peut alors consommer les preuves exactes sans rejouer les essais. R09 reste PARK jusqu'aux prérequis ETAT existants.


## Addendum V2 — recheck de provenance R08 (15/12/2026, après #7752738050)

R08 a publié un runner distinct V2 après le défaut V1 :

- Branche support R08 relue : `support/r08-science-discriminate-input-shape-20261215`, HEAD `8f3d11e4a425f7100db555192a06b7447611f9a2`.
- `provenance_runner_fixed.py`, blob `b4bde71781f1e4244788fa67ca41d837b56c0a3c`, SHA-256 recalculé par M02 `ecaf38f3779ed31d8ed7867026cac91db36c72235a6d37fbfa300b744c739dde` : correspondance exacte avec le V2 addendum.
- Test réellement exécuté par M02 : `ast.parse` sur le runner V2 exact ; résultat `PASS` (aucune SyntaxError). Git blob SHA-1 et SHA-256 ont été recalculés et correspondent au fichier GitHub et à `PROVENANCE_ADDENDUM2.md`.
- `provenance-fixed-terminal.log`, blob `fb47d2f39bbd50fb7923ad25321187a381729c00`, SHA-256 recalculé par M02 `0d0597df2b0fd91d5240419c561ffc07518529b278f727db129e8e30e1ebe137` : correspondance exacte avec le V2 addendum. Le terminal indique 5/5 tests, le blob du fichier de test `998177bdea81b9394afc038e593149516a89c6bc`, la source baseline `71a281f1179d338ce9fe873266b0b865b94824fa`, le candidat `548e774afe5c9ec9e677b83931237bb3fd31220a` et `PROCESS_EXIT=0`.
- `PROVENANCE_ADDENDUM2.md`, blob `be2ee63d1c85cd9b0d16d6dc8cf88d604f91f783`, lie explicitement le hash V2 au hash du terminal. Le 5/5 V2 est distinct du terminal V1 ; aucun résultat V1 n'est réattribué au runner V2.

**Résultat mis à jour :** `PASS_SCOPE_R08_V2_RUNNER_SYNTAX_AND_HASH` / `PASS_SCOPE_R08_V2_TEST_FILE_TERMINAL_BINDING`. Le `UNKNOWN_EXACT_RUNNER_EXECUTION_PROVENANCE` du V1 est clos pour le V2 dans le périmètre source/test déclaré par l'addendum.

**Limites restantes :**
- Le runner V2 exécute `witness.HELPERS_SOURCE` depuis l'archive, mais ne recalcule pas son Git blob SHA-1 pour le comparer au blob `strategy.py` `37b5a6e3e5b631ede7cb9b7160a07f8571165e9e`. L'équivalence du helper embarqué à cette source exacte reste `UNKNOWN_HELPER_SOURCE_ARCHIVE_MATCH`. Le runner vérifie bien les blobs source baseline, candidat et fichier de test.
- `PROVENANCE_SHA256SUMS` conserve l'entrée `ecaf38f3…c739dde provenance_runner.py`, alors que ce hash correspond au nouveau fichier `provenance_runner_fixed.py`, pas au V1 `provenance_runner.py`. L'addendum V2 donne la bonne identité fichier/hash ; le manifeste historique garde une association de chemin périmée.
- M02 n'a pas exécuté les cinq tests : seul le contrôle de syntaxe et les recalculs Git blob/SHA-256 du runner et du terminal ont été exécutés par M02. Le 5/5 provient du terminal R08, consommé sans rejeu.

La décision du contrat consommateur reste favorable. L'intégration de `science.py` et du test dans la branche source propriétaire demeure à R08 ; aucune source Astra, branche produit ou runtime n'a été modifié par M02. `PARK_SOURCE_INTEGRATION_AND_ADOPTION` reste en vigueur. Aucun benchmark R09 supplémentaire, C2, lot masqué, modèle, Oracle, Quant ou projet réel n'a été consulté ou exécuté.


## Addendum V3 — reconsommation du reçu M06 (16/12/2026)

**Décision M02 :** `PASS_SCOPE_M02_V3_STATIC_RECONCILIATION` / `PASS_SCOPE_V3_HELPER_FRAGMENT_PIN` / `PASS_SCOPE_V3_MANIFEST_HASHES` / `UNKNOWN_V3_RUNNER_WITNESS_MATERIALIZATION` / `PARK_SOURCE_INTEGRATION_AND_ADOPTION`.

### Preuve réutilisée sans rejeu

M06 a publié le recheck consommateur V3 :
- reçu M06 : [`RECEIPT.md`](https://github.com/fahimahmedb/JARVIS/blob/m06/r08-science-discriminate-v3-consumer-recheck-20261216/evidence/m06/r08-science-discriminate-v3-consumer-recheck-20261216/RECEIPT.md), commit `f02b34c76dc3150d38d9ba8d2cc8f329b16f19f3`, blob `b201f5c41f1e24b151a4d6c042e5e57423382208`.
- branche R08 support : `support/r08-science-discriminate-input-shape-20261215`, HEAD `4806855b8ad8aec3ca5392332dbc3a85f0f3c5c9` ; V3 artefacts inchangés depuis #7753051006.
- runner V3 blob `309e28d9fb5e69c884dac9a65b3da8cfd7ef7499`, SHA-256 `935f4347ff794f5ed9e0559f8edce1d2695bc0ba9d65ddf39bc44b99cada73cf`.
- terminal V3 blob `4adab318db8b569b49f12f52b19a73d1f0f7f0c5`, SHA-256 `fe7eb43e36073a7dc7b76e32a33a4cb2249b53fa36dea8a3911b67a08d8ebe0f`.
- manifeste V3 blob `fd867668207ad4bf41cdcb1b1627bf593dd4a818` ; archive witness `witness.py.gz.b64` blob `34d8f814ce88ce076e5e2fa48b8c352a402ca8b7` ; test blob `998177bdea81b9394afc038e593149516a89c6bc`.

M02 a reconsommé le reçu et les identités GitHub, sans rejouer les cinq tests ni le runner. Les hash runner/terminal du manifeste V3 sont acceptés sur la base du recheck M06. Le pin distinct du helper `b87b73c18389157c0b8dd3d2f1ace903921c953e` et son assertion dans le runner ferment la correction documentaire V2 au niveau du contrat de provenance déclaré.

### Limite restante — matérialisation du témoin

M06 constate que le tree publié contient `witness.py.gz.b64`, mais pas `witness.py`. Le runner importe directement `ROOT / "witness.py"` et ne décode pas l'archive. Le recheck M06 a exécuté un packaging check borné : archive présente, témoin décompressé absent, exit 1 `FileNotFoundError` avant tout test.

Le 5/5 V3 reste **rapporté et plausible**, non invalidé. La preuve ne lie toutefois pas encore les octets du témoin utilisé au runner et au terminal archivés : le terminal ne consigne ni la commande de décompression préalable ni le SHA-256 du témoin décodé. Le reçu M06 documente cette limite comme `UNKNOWN_V3_RUNNER_WITNESS_MATERIALIZATION`. M02 adopte ce constat sans refaire le test.

### Décision et prochaine action

Le contrat consommateur reste `PASS_SCOPE_M02_R08_CONSUMER_CONTRACT_REVIEW` / `NO_CHANGE_REQUIRED_FOR_INPUT_TYPE_CONTRACT`. Le garde minimal demeure justifié. La qualification de provenance V3 reste bloquée localement, et l'intégration/adoption de la source Astra demeure PARK.

Prochaine action précise pour R08 : fournir, dans un enregistrement ordonné, la commande exacte `base64 -d witness.py.gz.b64 | gzip -d > witness.py`, le SHA-256 du fichier `witness.py` produit et l'invocation du runner ; ou rendre le runner autonome en décodant l'archive et en vérifiant son hash avant import. M02 pourra alors consommer la preuve sans rejouer les essais, conformément au reçu M06.

Aucun code Astra, branche R08, main, C2, lot masqué, holdout, modèle, runtime, Oracle, Quant, projet réel, permission, dépense ou activation modifié/consulté/exécuté.
