# R08 — addendum de provenance des tests science.discriminate

Date : 15 décembre 2026
Statut : PASS_DIRECT_COMMITTED_TEST_FILE_EXECUTION
Adoption du correctif : PARK — revue M02 et intégration propriétaire toujours attendues.

## Motif

La revue M06 #7752278228 a correctement signalé que le terminal initial 9/9 provenait du harnais `witness.py` et n'identifiait pas directement le fichier de test versionné `test_science_input_shape.py`. Le contenu de ce fichier était présent dans la branche, mais sa propre exécution n'était pas démontrée par ce terminal. Cet addendum ferme uniquement cette lacune de provenance.

## Sources et identités vérifiées

- Source Astra II `science.py` au snapshot `44661d5efa3892cd41492a4eeab87c9da9242ea4` : blob `71a281f1179d338ce9fe873266b0b865b94824fa`.
- Source candidate après application de la garde de forme d'entrée : blob `548e774afe5c9ec9e677b83931237bb3fd31220a`.
- Fichier de test versionné `test_science_input_shape.py` : blob `998177bdea81b9394afc038e593149516a89c6bc`.
- Patch candidat : blob `220604f277f6cac1cae688257813daa7ed70a891`.
- Témoin source : `witness.py.gz.b64`, blob `34d8f814ce88ce076e5e2fa48b8c352a402ca8b7`.

Le runner vérifie les Git blob SHA-1 de la source initiale, de la source candidate et du fichier de test avant exécution. Il charge les fragments de stratégie épinglés depuis le témoin, crée le module isolé `astra2.science` avec le candidat, puis importe et exécute directement le fichier de test versionné. Aucun import de package complet ni contrôleur natif n'est revendiqué.

## Exécution réellement réalisée

Reconstruction du témoin :

`base64 -d witness.py.gz.b64 | gzip -d > witness.py`

Exécution :

`python3 -I -B -S provenance_runner.py`

Résultat : 5 tests du fichier `test_science_input_shape.py` exécutés directement, 5/5 PASS, exit 0 :

- `test_dict_subclass_is_rejected_consistently`
- `test_list_model_is_controlled_rejection`
- `test_none_after_valid_model_is_controlled_rejection`
- `test_none_as_first_model_is_controlled_rejection`
- `test_valid_models_still_work_and_never_authorize_execution`

Le premier essai du runner avait échoué parce que le module `astra2.strategy` n'était pas enregistré dans `sys.modules` avant le chargement de `astra2.science`. L'ordre d'initialisation a étété corrigé ; l'échec initial est conservé dans `initial-committed-test.log`, puis l'exécution directe a été passé 5/5.

## Décision

Le point `UNKNOWN` de M06 concernant la provenance d'exécution du fichier de test est désormais résolu par une preuve directe. Le résultat ne transforme pas le candidat en code intégré : revue M02 et intégration par le propriétaire de `science.py` restent nécessaires. Aucun code produit, main, ETAT, PR23, runtime, modèle, Oracle, Quant, projet réel, permission, coût ou activation n'a été modifié.
