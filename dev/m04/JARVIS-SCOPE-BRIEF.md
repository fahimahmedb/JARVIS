# Recette JARVIS : ce que prouvent cinq pièces, et ce qui manque encore

[Résultat de la relecture effectivement exécutée](evidence/jarvis-qualification-scope.json). Python 3.14.9, cinq fichiers exacts re-hachés, trois contrôles réussis. Une preuve absente ou remplacée donne zéro brief. Ajouter le nombre d’appels du test simulé dans la pièce Oracle ne produit aucun nouveau verdict.

**Ce qui sépare la validation texte de la livraison :** Oracle ARM a donné une vraie réponse texte de Qwen. Le vrai Hermes a choisi des preuves et le worker DEV les a traitées dans des essais distincts à fournisseur simulé. La remise hors ligne et l’affichage WebKit sont prouvés chacun dans leur environnement. On ne peut pas additionner ces résultats pour annoncer un unique parcours opérationnel. La preuve attendue reste le passage réel Qwen→outil→réponse, puis la livraison d’une demande admise par le service et consultable depuis l’iPhone.

Rejeu, avec ces cinq copies exactes dans un dossier privé :

- `oracle_text.json`: [source oracle_text](https://github.com/fahimahmedb/JARVIS/blob/6d2a08df3c0e3a35c9cb7cff09901c79462a8520/dev/hermes-user-kit/oracle-arm-text-canary-20261217.json)
- `local_worker.json`: [source local_worker](https://github.com/fahimahmedb/JARVIS/blob/8264763be994b872277dc2c41aec19c1fa63fe0d/dev/m01/document-store-identity-v2-dev-receipt.json)
- `offline_readback.json`: [source offline_readback](https://github.com/fahimahmedb/JARVIS/blob/606ea52773d55394c4e801acc1d47e247c278cdf/dev/m04/evidence/dossier-readback-publication-fixture.json)
- `desktop_view.json`: [source desktop_view](https://github.com/fahimahmedb/JARVIS/blob/71e223c79b2a7ec1a01b4c83f5c6fddbb3680f8a/dev/m05/qa/m03_m04_readback_publication_webkit_receipt.json)
- `editorial_tool.json`: [source editorial_tool](https://github.com/fahimahmedb/JARVIS/blob/bbe7b046213b962421da1623158a2824899a0e85/dev/m04/evidence/native-documentary-review-l06.json)

```sh
python3 -B -m dev.m04.jarvis_scope_brief --receipt-dir project-receipts
M04_SCOPE_RECEIPTS=project-receipts python3 -B -m unittest -v dev.m04.test_jarvis_scope_brief
```

Cette relecture n’exécute aucun appel Oracle, n’ouvre aucune source originale et n’observe pas le statut actuel du projet. Elle ne modifie ni la file ni la branche principale.
