# R08 — reconstruction exacte du témoin exécuté

Le témoin exécuté localement n'est pas conservé comme blob autonome dans cette branche. Son identité exacte est reconstructible à partir de deux artefacts byte-exacts :

1. `original_runner.py` — copie du runner historique, Git blob `a404cfec44a17f29ac5d61eeca6e2fcecdd86a5f`, SHA-256 `bdbe476d7c7df769db065dee6d8cdee552d1585e2cf1a417391e8703382de897`.
2. `DIFF.patch` — patch exact appliqué à cette copie, Git blob `943e2edd803668372a86dba803c30fd4cd675501`, SHA-256 `26d81708870549b495e877f123894282d3a41a05f85c8e96d2570aef1435b1fa`.

La reconstruction obtenue localement avant l'unique exécution avait 8 925 octets, Git blob `5bbf82f0caf1a414cd341e2c7bba5c69721eb872`, SHA-256 `8189daca708f1d85d06742a7f833406909a87494b435499dd8bd96d439158825`. C'est cette version locale qui a été exécutée par le wrapper `run_exact.py`. Le wrapper a vérifié l'égalité des hashes du témoin avant/après, puis a échoué à l'assertion stderr après le retour enfant `0` et les huit tests réussis.

Un premier fichier autonome publié sous `family_identity_challenge_n5_corrected.py` avait un blob différent (`bebd22ffa4b3c32c1cb48ab9f673296c14fc539f`) à cause d'une transcription de publication non byte-identique. Il a été supprimé par le commit `f778c94424ca17828e6cd30b452e356fbadc95f2`. Ne pas utiliser ce blob supprimé comme source exécutée. Le couple `original_runner.py` + `DIFF.patch` est la reconstruction de référence.

Aucune seconde exécution n'a été effectuée. L'horodatage exact de début/fin reste `UNKNOWN` ; le mtime du fichier résultat n'est pas présenté comme timestamp d'exécution. Cette note réconcilie la publication sans modifier le résultat ni les critères.
