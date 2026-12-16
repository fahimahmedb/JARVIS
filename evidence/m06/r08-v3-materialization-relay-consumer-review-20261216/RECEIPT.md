# M06 — revue consommatrice R08 : relais de matérialisation du témoin V3 (16 décembre 2026)

**Disposition :** `PASS_SCOPE_M06_NEW_V3_MATERIALIZATION_REPRODUCTION_CONSUMED` / `CLOSED_MISSING_DECODED_WITNESS_FOR_THIS_NEW_RUN` / `UNKNOWN_WRAPPER_EXECUTION_CUSTODY` / `UNKNOWN_TAMPER_TRIAL_REPRODUCIBILITY` / `PARK_SOURCE_INTEGRATION_AND_ADOPTION`.

## Identité et périmètre

- R08 evidence-only : branche `support/r08-v3-materialization-relay-20261216`, HEAD `e54defabb012063fb4d805842d1dab029bb70114`, parent `4806855b8ad8aec3ca5392332dbc3a85f0f3c5c9`. Commit de relais : `evidence(R08): reproduce V3 witness materialization in isolated relay scratch`.
- Reçu de matérialisation : blob `984295b8b0333996522c7d9124c6a14b4a81cfbe`.
- Wrapper : `materialize_and_run.py`, blob `63fc1e165e3e191dfcab76b3b1b5ec6c266cf6c2`.
- Terminal V4 : blob `94973d3d39d3c72f1903075abd63a39846cf2ebb`. Journal de falsification : `tamper.log`, blob `9d130de1dbbfc4557a7c63bbf0481ccc35736e2d`.
- Comparaison au main observé `3a151ae8f0a443856cd196977e95da43531126d8` : 11 commits ahead / 229 behind, merge-base `8066db88b244ffcc6cfc25a9bd2bf96dd130f06a`, 22 chemins divergents tous sous `evidence/r08/science-discriminate-input-shape-20261215/`. Branche divergente evidence-only ; aucun rebase, merge ou PR.
- Revue M06 antérieure : commentaire #7753704320, reçu `m06/r08-science-discriminate-v3-consumer-recheck-20261216` commit `f02b34c76dc3150d38d9ba8d2cc8f329b16f19f3`, blob `b201f5c41f1e24b151a4d6c042e5e57423382208`. Elle avait relevé que le runner V3 importe `ROOT/witness.py`, absent du tree publié, alors que seul `witness.py.gz.b64` était versionné.
- Cette revue consomme le nouveau relais ; elle ne rejoue pas le wrapper, les 5 tests, les 3 essais tamper, le benchmark, les 2 500 comparaisons ni l'expérience fixed-holdout.

## Revue statique du wrapper et du terminal

Le wrapper vérifie avant création du scratch et avant le lancement enfant :
1. SHA-256 de `witness.py.gz.b64` ;
2. décompression base64/gzip, puis SHA-256 du témoin décodé `witness.py` ;
3. SHA-256 du runner `provenance_runner_v3.py` ;
4. SHA-256 du test versionné `test_science_input_shape.py`.

Il matérialise ensuite les trois fichiers exécutables dans un nouveau `TemporaryDirectory`, puis appelle `sys.executable -I -B -S provenance_runner_v3.py`, avec `cwd` limité au scratch, `env={}`, timeout 30 s, sans shell. Le contexte temporaire nettoie le scratch à la sortie normale ou exception. Le runner vérifie à son tour le fragment helper et les blobs source/candidat/test épinglés.

Le terminal V4 consigne :
- archive : SHA-256 `049c07837803d0a1419c5fc234ee77344799d9f0748610dbc440e83f03fe738b`, 6 968 octets ;
- témoin décodé : `fe8ace013a9e05aefad4bc93a61f6b5de639e176d95e8be5274a64239fe82746`, 16 311 octets ;
- runner : `935f4347ff794f5ed9e0559f8edce1d2695bc0ba9d65ddf39bc44b99cada73cf`, 2 711 octets ;
- test : `18c1c2188419afa9c3e580d520131a2c757807f3a27b59448169074a1929e24e`, 1 576 octets ;
- CPython 3.13.5 ; 5/5 tests versionnés PASS ; `RESULT=PASS`, `PROCESS_EXIT=0`.
- Les tests couvrent None en première position et après un modèle valide, liste, sous-classe de dict, et cas valide sans autorisation d'exécution.

Le gap matériel du reçu M06 précédent est fermé **pour cette nouvelle reproduction seulement** : le témoin exact est maintenant décodé, hashé, matérialisé dans le scratch, puis importé par le runner. Aucun témoin décodé n'est conservé dans le dépôt.

## Challenge et limites de preuve

- Le terminal lie explicitement le hash du témoin décodé au nouveau run et les quatre pins du contenu exécuté. Il ne consigne cependant pas le hash du wrapper `materialize_and_run.py` qui l'a lancé ; le wrapper est ajouté dans le même commit que le terminal. La custody exacte des octets du wrapper exécuté et l'heure réelle du processus ne sont donc pas attestées indépendamment : `UNKNOWN_WRAPPER_EXECUTION_CUSTODY`.
- `tamper.log` rapporte trois copies altérées (archive, runner, test), chacune rejetée avec exit 2 avant exécution enfant. Le chemin de code confirme que les quatre vérifications sont faites avant `subprocess.run`, ce qui rend le comportement plausible. Mais aucun script/commande de tamper séparé n'est versionné ; les 3/3 restent producteur-déclarés et ne sont pas une reproduction M06 : `UNKNOWN_TAMPER_TRIAL_REPRODUCIBILITY`.
- La garde est un contrôle d'intégrité du contenu dans ce harness, pas une frontière de sécurité OS. Elle ne prouve ni résistance à un wrapper modifié, ni isolation hostile, ni intégration package.
- Le résultat 5/5 qualifie uniquement les cinq tests d'entrée sur le candidat DEV et le témoin V3 exact matérialisé. Il ne rétroprouve pas l'exécution V3 historique, ne qualifie pas le package Astra complet, le consommateur, le sélecteur, un modèle, le corpus F7, un holdout, l'oracle 2 500 scénarios ou le benchmark R09.
- La revue M06 est une consommation de rôle, pas une review GitHub par identité distincte ; le même principal connecté porte les artefacts. Aucune indépendance reviewer formelle n'est revendiquée.

## Décision

`PASS_SCOPE_M06_NEW_V3_MATERIALIZATION_REPRODUCTION_CONSUMED` : le nouveau relais ferme le défaut de matérialisation du témoin pour ce run de cinq tests. `UNKNOWN_WRAPPER_EXECUTION_CUSTODY` et `UNKNOWN_TAMPER_TRIAL_REPRODUCIBILITY` restent ouverts. Le run historique V3 demeure UNKNOWN.

`PARK_SOURCE_INTEGRATION_AND_ADOPTION` : M02 conserve la revue du contrat d'entrée et le titulaire de source conserve toute intégration éventuelle. Aucun patch Astra, source, seuil, corpus, test producteur, modèle, runtime, Oracle, Quant, service, projet réel, permission, coût, credential, PR, merge, main, ETAT ou activation modifié. C2 reste `STOP/NON_EXECUTED` ; N4/N5 restent `BLOCK`.
